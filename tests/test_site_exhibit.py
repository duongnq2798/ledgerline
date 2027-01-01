"""The home page's exhibit: the figures the script works out, and the committed file."""

import base64
import json
from pathlib import Path

import pytest
from PIL import Image

from scripts.site_exhibit import BOXES, misread, paid, printed, readers, why_linked

SITE = Path(__file__).parents[1] / "site"
TRUTH = {"invoice_number": "A-1", "note": None, "arithmetic_consistent": False,
         "line_items": [{"quantity": 2}, {"quantity": 1515}]}


def _result(answer: dict | None, score: float) -> dict:
    body = None if answer is None else base64.b64encode(json.dumps({"result": answer}).encode())
    return {"valid": answer is not None, "body_b64": body and body.decode(), "score": score,
            "latency_s": 1.26, "field_values": {"invoice_number": score}}


def _log() -> dict:
    wrong = {**TRUTH, "line_items": [{"quantity": 2}, {"quantity": 1915}]}
    answers = {"A": (1, TRUTH, 1.0), "B": (2, wrong, 0.4), "C": (3, wrong, 0.4), "D": (4, None, 0.0)}
    return {
        "round": 9,
        "miners": [{"hotkey": h, "uid": u, "results": [_result(x, s)]}
                   for h, (u, x, s) in answers.items()],
        "clusters": {"clusters": [["A"], ["B", "C"], ["D"]], "links": [
            {"a": "B", "b": "C", "kind": "identity", "docs": 40, "same": 39},
            {"a": "A", "b": "D", "kind": "identity", "docs": 20, "same": 20},
            {"a": "C", "b": "B", "kind": "llr", "llr": 9.5, "informative": 12}]},
        "payout": {"weights": {"A": 3, "B": 1}},
        "weights": {"status": "set", "u16": {"1": 300, "2": 60, "3": 40}},
    }


def test_printed_values_leave_out_what_is_not_on_the_page():
    assert printed(TRUTH) == {"invoice_number": "A-1", "line_items.1.quantity": 2,
                              "line_items.2.quantity": 1515}


def test_misread_names_the_row_as_it_is_counted_on_the_page():
    answer = {"invoice_number": "A-1", "line_items": [{"quantity": 2}, {"quantity": 1915}]}
    assert misread(answer, TRUTH) == ["line_items.2.quantity"]
    assert misread({}, TRUTH) == list(printed(TRUTH))


def test_readers_are_best_first_and_a_lost_answer_is_not_a_wrong_one():
    got = readers(_log(), 0, TRUTH, {"B": "honest VLM"})
    assert [r["uid"] for r in got] == [1, 2, 3, 4]
    assert [r["role"] for r in got[:2]] == [None, "honest VLM"]
    assert (got[0]["wrong"], got[0]["share"], got[0]["latency_s"]) == ([], 0.75, 1.3)
    assert got[1]["wrong"] == ["line_items.2.quantity"]
    assert got[3]["wrong"] is None and got[3]["read"] is None


def test_links_count_only_those_between_the_copies():
    got = why_linked(_log(), [2, 3])
    assert got == {"identity": {"uids": [2, 3], "docs": 40, "same": 39},
                   "llr": {"uids": [3], "llr": 9.5, "mistakes": 12}}


def test_pay_is_the_weights_set_on_chain_and_nothing_else():
    groups = {"best": [1], "copies": [2, 3]}
    assert paid(_log(), groups) == {"round": 9, "best": 0.75, "copies": 0.25}
    with pytest.raises(SystemExit):
        paid({**_log(), "weights": {"status": "skipped", "u16": {}}}, groups)


def test_the_committed_exhibit_is_whole():
    x = json.loads((SITE / "content" / "exhibit.json").read_text(encoding="utf-8"))
    with Image.open(SITE / "public" / x["image"].lstrip("/")) as im:
        assert im.size == (x["image_width"], x["image_height"])
    assert {m["field"]: tuple(m["box"]) for m in x["marks"]} == BOXES[(x["round"], x["doc_index"])]
    for r in x["readers"]:  # a marked value is called wrong exactly when it is not the truth
        if r["read"] is not None:
            assert {m["field"] for m in x["marks"] if r["read"][m["field"]] != m["truth"]} \
                == set(r["wrong"]) & {m["field"] for m in x["marks"]}
