"""The site's /be-the-miner page scores a visitor's answer in the browser (site/lib/score.ts) and
shows documents and answers of published rounds (site/content/miner-desk.json). These tests fail
when the cases that pin the TypeScript, or the page's data, drift from the validator's code."""

from __future__ import annotations

import json

import pytest

from ledgerline.gen.round import truth_sha256
from ledgerline.schemas import validate
from ledgerline.score.document import score_document
from ledgerline.score.normalize import canon_id, canon_text
from scripts import site_miner_desk as desk

PAGE = json.loads(desk.CONTENT.read_text(encoding="utf-8"))
CASES = json.loads(desk.CASES.read_text(encoding="utf-8"))


def test_the_rules_are_the_validators():
    assert PAGE["rules"] == json.loads(json.dumps(desk.rules()))


def test_texts_are_normalized_as_the_fixture_says():
    for s, text, folded, id_ in CASES["texts"]:
        assert [canon_text(s), canon_text(s, casefold=True), canon_id(s)] == [text, folded, id_]


@pytest.mark.parametrize("doc", CASES["docs"], ids=lambda d: d["schema_id"])
def test_cases_score_as_the_fixture_says(doc):
    assert len(doc["cases"]) == desk.CASES_PER_DOC
    for case in doc["cases"]:
        answer = desk.build_answer(doc["truth"], case)
        assert validate(doc["schema_id"], answer) == []
        got = desk.expected(doc["schema_id"], doc["truth"], answer)
        assert got["values"].keys() == case["values"].keys()
        for k in ("doc_acc", "h", "f1_rows"):
            assert got[k] == pytest.approx(case[k], abs=1e-9)
        assert got["values"] == pytest.approx(case["values"], abs=1e-9)


def test_the_cases_cover_every_kind_of_result():
    cases = [c for d in CASES["docs"] for c in d["cases"]]
    values = {round(v) for c in cases for v in c["values"].values()}
    assert {-3, -1, 0} <= values
    assert any(c["f1_rows"] == 0 for c in cases) and any(0 < c["f1_rows"] < 1 for c in cases)
    assert any(c["h"] == 0 for c in cases)


@pytest.mark.parametrize("doc", PAGE["docs"], ids=lambda d: d["image"])
def test_the_pages_documents_are_the_published_ones(doc):
    assert truth_sha256(doc["truth"]) == doc["truth_sha256"]
    logged = next(s["score"] for s in doc["standings"] if s["uid"] == doc["draft_uid"])
    got = score_document(doc["schema_id"], doc["truth"], doc["draft"])
    assert got.valid and got.doc_acc == pytest.approx(logged, abs=1e-4)
    assert (desk.SITE / "public" / doc["image"].lstrip("/")).is_file()
