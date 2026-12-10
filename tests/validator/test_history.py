# tests/validator/test_history.py
import gzip
import json
import logging

import pytest

from ledgerline.canon import canonical_json, sha256_hex
from ledgerline.validator.history import History, load_round_obs
from ledgerline.validator.logs import log_name, write_log

A = {"s0": "11" * 32, "r_start": 5, "delta": 600, "n": 10000, "version": 1}
B = {**A, "s0": "22" * 32}


def rec(i, anchor=A):
    return {"round": i, "end_block": 100 + i, "anchor": anchor,
            "docs": [{"doc_id": f"d{i}", "schema_id": "receipt.v1"}],
            "miners": [{"hotkey": "a", "results": [
                {"doc_id": f"d{i}", "score": 0.5, "valid": False, "body_b64": None}]}]}


def test_window_bounds_and_pruning(tmp_path):
    for i in range(1, 61):
        write_log(tmp_path, rec(i))
    h = History.load(tmp_path, A, last_round=60)
    used, obs = h.window(61)
    assert used == list(range(12, 61)) and len(obs) == 49  # 61 - 50 < j < 61
    assert [o.round for o in obs] == used
    h.add(61, [])
    assert h.window(62)[0] == list(range(13, 62))
    assert 11 not in h._rounds and 12 in h._rounds


def test_window_skips_unreadable_and_foreign_logs(tmp_path, caplog):
    """Review Focus 4: a bad log in the window is left out (and named), never fatal."""
    for i in range(1, 6):
        write_log(tmp_path, rec(i, B if i == 3 else A))
    (tmp_path / log_name(2)).write_bytes(b"not gzip")
    index = json.loads((tmp_path / "index.json").read_text())
    del index["4"]
    (tmp_path / "index.json").write_text(json.dumps(index))
    (tmp_path / log_name(5)).write_bytes(gzip.compress(canonical_json(rec(5) | {"x": 1})))
    obs, problems = load_round_obs(tmp_path, A, range(1, 6))
    assert sorted(obs) == [1]
    assert problems[3] == "different anchor" and problems[4] == "not in index.json"
    assert problems[5] == "sha256 differs from index.json" and problems[2].startswith("Bad")
    with caplog.at_level(logging.ERROR):
        h = History.load(tmp_path, A, last_round=5)
    assert h.window(6)[0] == [1]
    assert "round 2 left out of the cluster window" in caplog.text


def test_empty_dir_is_an_empty_window(tmp_path):
    assert History.load(tmp_path / "none", A, last_round=0).window(1) == ([], [])


def test_corrupt_index_raises_from_history_load(tmp_path):
    """Fix round 1: a corrupt index.json is fail-closed (as load_index is), not an empty window."""
    write_log(tmp_path, rec(1))
    (tmp_path / "index.json").write_bytes(b"{not json")
    with pytest.raises(ValueError):
        History.load(tmp_path, A, last_round=1)
    (tmp_path / "index.json").write_text("[]")
    with pytest.raises(ValueError):
        History.load(tmp_path, A, last_round=1)


def test_valid_json_non_object_log_is_left_out_and_named(tmp_path, caplog):
    for i in range(1, 4):
        write_log(tmp_path, rec(i))
    data = canonical_json([1, 2])
    (tmp_path / log_name(2)).write_bytes(gzip.compress(data, mtime=0))
    index = json.loads((tmp_path / "index.json").read_text())
    index["2"]["sha256"] = sha256_hex(data)
    (tmp_path / "index.json").write_text(json.dumps(index))
    obs, problems = load_round_obs(tmp_path, A, range(1, 4))
    assert sorted(obs) == [1, 3] and 2 in problems and problems[2]
    with caplog.at_level(logging.ERROR):
        h = History.load(tmp_path, A, last_round=3)
    assert h.window(4)[0] == [1, 3]
    assert "round 2 left out of the cluster window" in caplog.text
