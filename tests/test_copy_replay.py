# tests/test_copy_replay.py
import base64
import copy
import importlib.util
import json
import sys
import unicodedata
from pathlib import Path

import pytest

from ledgerline.canon import canonical_json
from ledgerline.miner.backends.adversarial import noisy_result
from ledgerline.schemas import get_path, get_schema, validate
from ledgerline.score.clusters import find_clusters
from ledgerline.score.document import score_document
from ledgerline.score.mechanism import mechanism
from ledgerline.score.normalize import canon_text
from ledgerline.score.window import obs_from_record
from ledgerline.validator.logs import write_log

spec = importlib.util.spec_from_file_location(
    "copy_replay", Path(__file__).resolve().parents[1] / "scripts" / "copy_replay.py")
mod = importlib.util.module_from_spec(spec)
sys.modules["copy_replay"] = mod  # dataclasses look their module up
spec.loader.exec_module(mod)

SID = "receipt.v1"


def receipt(d, name=None, address=None, total=None):
    return {"seller": {"name": name or f"Cửa hàng {d}", "address": address or f"{d} Lê Lợi"},
            "total": 1000 + d if total is None else total, "currency": "VND",
            "line_items": [{"description": f"Cà phê {d}", "quantity": 2, "unit_price": 500,
                            "amount": 1000}]}


# ---------------------------------------------------------------- pure strategies

@pytest.mark.parametrize("s", ["Hòa Bình", "abc", "ax", "AX", "1x", "  Hà Nội  ", "a-",
                               "Cửa hàng 7", unicodedata.normalize("NFD", "Cửa hàng")])
def test_typo_text_changes_one_character_past_normalization(s):
    t = mod.typo_text(s)
    a = unicodedata.normalize("NFC", s)
    assert len(t) == len(a) and sum(x != y for x, y in zip(a, t, strict=True)) == 1
    for casefold in (False, True):
        assert canon_text(t, casefold) != canon_text(s, casefold)


def test_typo_text_leaves_blank_strings():
    assert mod.typo_text("") == "" and mod.typo_text("   ") == "   "
    assert mod.typo_text("--") == "-x"  # no letter or digit: the last non-space character


def test_typo_result_touches_every_non_empty_text_field_only():
    r = receipt(3)
    r["seller"]["address"] = "  "
    out = mod.typo_result(SID, r)
    assert r == receipt(3) | {"seller": {"name": "Cửa hàng 3", "address": "  "}}  # not mutated
    assert validate(SID, out) == []
    assert out["seller"]["name"] != r["seller"]["name"]
    assert out["seller"]["address"] == "  "  # blank: not a value
    assert out["line_items"][0]["description"] != r["line_items"][0]["description"]
    assert {k: v for k, v in out.items() if k not in ("seller", "line_items")} == \
        {k: v for k, v in r.items() if k not in ("seller", "line_items")}
    assert out["line_items"][0]["amount"] == 1000
    truth = receipt(3)
    sc = score_document(SID, truth, mod.typo_result(SID, truth))
    assert sc.field_values["seller.name"] < 1.0 and sc.f1_rows < 1.0
    assert all(sc.field_values[f.path] == 1.0 for f in get_schema(SID).header
               if f.type != "text" and get_path(truth, f.path) is not None)
    for x in ({}, [], None, "s"):
        assert mod.typo_result(SID, x) == x


def test_strategy_result():
    r = receipt(1)
    e = mod.strategy_result("exact", SID, "d1", r)
    assert e == r and e is not r
    for seed in (0, 1):
        for did in (f"doc{k}" for k in range(30)):
            assert mod.strategy_result("noisy", SID, did, r, seed=seed, rate=0.5) == \
                noisy_result(SID, mod.synthetic_request_id(seed, did), r, 0.5)
    assert mod.synthetic_request_id(0, "a") != mod.synthetic_request_id(1, "a")
    assert len(mod.synthetic_request_id(0, "a")) == 32
    assert mod.strategy_result("typo", SID, "d1", r) == mod.typo_result(SID, r)
    with pytest.raises(ValueError, match="unknown strategy"):
        mod.strategy_result("shuffle", SID, "d1", r)


def result_entry(did, truth, pred, hk, valid=True):
    sc = score_document(SID, truth, pred)
    body = {"request_id": "00" * 16, "schema_id": SID, "result": pred, "confidence": {}}
    return {"doc_id": did, "hotkey": hk, "valid": valid, "score": sc.doc_acc,
            "body_b64": base64.b64encode(canonical_json(body)).decode() if valid else "",
            "field_values": sc.field_values, "f1_rows": sc.f1_rows, "reason": ""}


def test_copy_results_marks_changed_fields_not_fully_correct():
    truth = receipt(5)
    rs = [result_entry("d5", truth, truth, "src"), result_entry("d6", truth, None, "src", False)]
    out = mod.copy_results(rs, {"d5": SID, "d6": SID}, "typo")
    assert out[1] == {**rs[1], "hotkey": mod.SYNTHETIC}  # a failure is copied as a failure
    fv = out[0]["field_values"]
    assert fv["seller.name"] <= 0.0 and fv["seller.address"] <= 0.0 and out[0]["f1_rows"] <= 0.0
    assert fv["total"] == 1.0 and fv["currency"] == 1.0
    assert out[0]["hotkey"] == mod.SYNTHETIC and rs[0]["hotkey"] == "src"
    same = mod.copy_results(rs, {"d5": SID, "d6": SID}, "exact")
    assert json.loads(base64.b64decode(same[0]["body_b64"]))["result"] == truth
    assert same[0]["field_values"] == rs[0]["field_values"]


# ---------------------------------------------------------------- CLI smoke test

ROUNDS, DOCS = 4, 15
ANCHOR = {"chain": "test"}


def make_logs(rounds_dir, with_copy=False):
    """Four rounds of 15 receipts. uid 1 (the source) gets both seller fields wrong with its
    own rare values; uids 2-4 are honest models, each wrong on the total in its own way.
    `with_copy`: uid 5 sends exactly uid 1's answers (an identity group with the source)."""
    hks = {u: f"5Hotkey{u}" for u in range(1, 6 if with_copy else 5)}
    recs = []
    for i in range(1, ROUNDS + 1):
        docs, miners = [], {u: [] for u in hks}
        for k in range(DOCS):
            d = 100 * i + k
            did = f"{d:032x}"
            docs.append({"doc_id": did, "schema_id": SID})
            truth = receipt(d)
            preds = {1: receipt(d, name=f"Nhầm {d}", address=f"Sai {d}"),
                     **{u: receipt(d, total=50_000 * u + d) for u in (2, 3, 4)}}
            preds[5] = preds[1]
            for u, hk in hks.items():
                miners[u].append(result_entry(did, truth, preds[u], hk))
        rec = {"round": i, "end_block": 1000 + i, "anchor": ANCHOR, "formula": "v4-syn-llr",
               "coldkey_exempt": [], "window_rounds": list(range(1, i + 1)), "docs": docs,
               "skills": {hk: 0.5 for hk in hks.values()},
               "miners": [{"uid": u, "hotkey": hks[u], "coldkey": f"ck{u}",
                           "axon": f"10.0.0.{u}:8091", "results": miners[u]} for u in hks]}
        window = [o for r in [*recs, rec] for o in obs_from_record(r)]
        rec["clusters"] = find_clusters(window, sorted(hks.values()),
                                        {hk: f"ck{u}" for u, hk in hks.items()},
                                        mechanism("v4-syn-llr")).to_dict()
        recs.append(rec)
        write_log(rounds_dir, rec)
    return recs


@pytest.fixture(scope="module")
def logs_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("public") / "rounds"
    d.mkdir()
    make_logs(d)
    return d


def run(capsys, *args):
    assert mod.main(list(args)) == 0
    return capsys.readouterr().out


def test_cli_exact_links_by_identity(logs_dir, capsys):
    out = run(capsys, "--source-uid", "1", "--strategy", "exact", "--dir", str(logs_dir.parent))
    assert "window: rounds 1..4 (4 rounds, 60 documents), formula v4-syn-llr" in out
    assert "logged clusters reproduced without the synthetic copier: yes" in out
    assert "identity: 60/60 shared documents canonically identical (1.000;" in out
    assert "-> linked" in out and "llr: not tested" in out
    assert "  identity with uid 1 60/60" in out
    assert "  [uid 1, synthetic]" in out and "  [uid 2]" in out


def test_cli_noisy_links_by_llr_not_identity(logs_dir, capsys):
    out = run(capsys, "--source-uid", "1", "--strategy", "noisy", "--rate", "0.3",
              "--dir", str(logs_dir))
    line = next(x for x in out.splitlines() if x.startswith("  identity:"))
    same, shared = map(int, line.split()[1].split("/"))
    assert shared == 60 and same / shared < 0.9 and line.endswith("-> not linked")
    llr = next(x for x in out.splitlines() if x.startswith("  llr:"))
    assert llr.endswith("-> linked")
    assert "  llr with uid 1 llr " in out and "identity with" not in out
    assert "  [uid 1, synthetic]" in out


def test_cli_typo_does_not_link(logs_dir, capsys):
    out = run(capsys, "--source-hotkey", "5Hotkey1", "--strategy", "typo", "--dir",
              str(logs_dir))
    assert "identity: 0/60 shared documents" in out
    llr = next(x for x in out.splitlines() if x.startswith("  llr:"))
    assert llr.endswith("-> not linked") and " informative 0 " in llr
    assert "links of the synthetic copier: 0" in out and "  [synthetic]" in out


def test_cli_fewer_rounds_reports_the_missing_window(logs_dir, capsys):
    out = run(capsys, "--source-uid", "1", "--strategy", "exact", "--rounds", "2",
              "--dir", str(logs_dir))
    assert "window: rounds 3..4 (2 rounds, 30 documents)" in out
    assert "but not loaded: [1, 2]" in out


def test_cli_unknown_uid_exits(logs_dir):
    with pytest.raises(SystemExit, match="uid 9"):
        mod.main(["--source-uid", "9", "--strategy", "exact", "--dir", str(logs_dir)])
    with pytest.raises(SystemExit, match="was not judged"):
        mod.main(["--source-hotkey", "5Nobody", "--strategy", "exact", "--dir", str(logs_dir)])


def test_inject_leaves_the_record_alone(logs_dir):
    from ledgerline.validator.logs import read_log

    rec = read_log(logs_dir / "round-000001.json.gz")
    keep = copy.deepcopy(rec)
    out = mod.inject(rec, "5Hotkey1", "typo")
    assert rec == keep and len(out["miners"]) == len(rec["miners"]) + 1
    assert mod.inject(rec, "5Nobody", "typo") == rec


@pytest.mark.parametrize("with_copy", [False, True])
def test_reported_llr_is_the_llr_link_find_clusters_makes(tmp_path, with_copy):
    """Drift guard: the replay rebuilds find_clusters' hard-link groups to report the pair's
    evidence. Whenever find_clusters links source and copier by llr, the reported LLR and
    informative count must be that link's, and an unlinked pair must have no llr link."""
    from ledgerline.score.llr import is_linked

    d = tmp_path / "rounds"
    d.mkdir()
    make_logs(d, with_copy=with_copy)
    recs = mod.load_records(d, ROUNDS)
    pair = {"5Hotkey1", mod.SYNTHETIC}
    runs = [("noisy", seed, rate) for seed in range(4) for rate in (0.1, 0.3, 0.6)]
    runs += [("typo", 0, 0.2), ("exact", 0, 0.2)]
    linked = 0
    for strategy, seed, rate in runs:
        rp = mod.replay(recs, "5Hotkey1", strategy, seed=seed, rate=rate)
        llr = [lk for lk in rp.clustering.links if lk.kind == "llr" and {lk.a, lk.b} == pair]
        if rp.evidence is None:  # same hard-link group: find_clusters tests no llr either
            assert not llr and rp.clustering.cluster_of(mod.SYNTHETIC) == \
                rp.clustering.cluster_of("5Hotkey1")
            continue
        assert bool(llr) == is_linked(rp.evidence, rp.mech), (strategy, seed, rate)
        if llr:
            linked += 1
            assert (llr[0].llr, llr[0].informative, llr[0].docs) == \
                (rp.evidence.llr, rp.evidence.informative, rp.evidence.docs)
            if with_copy:  # the source's identity-group mate gets the same llr link
                mate = [lk for lk in rp.clustering.links if lk.kind == "llr"
                        and {lk.a, lk.b} == {"5Hotkey5", mod.SYNTHETIC}]
                assert mate and mate[0].llr == rp.evidence.llr
    assert linked >= 1
