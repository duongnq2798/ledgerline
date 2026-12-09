import gzip
import hashlib
import json

from ledgerline.canon import canonical_json
from ledgerline.validator.logs import (
    latest_published,
    leaderboard_rows,
    log_hash,
    log_name,
    publish_due,
    read_log,
    write_leaderboard,
    write_log,
)


def mk(i, end_block, hk="5Abc", reason=""):
    return {
        "version": "ll-round/1", "round": i, "end_block": end_block,
        "miners": [{"uid": 3, "hotkey": hk, "coldkey": "5Col", "results": [
            {"score": 0.9, "reason": reason, "latency_s": 2.0},
            {"score": 0.0, "reason": "timeout", "latency_s": 20.0}]}],
        "skills": {hk: 0.42},
        "weights": {"u16": {"3": 65535}, "status": "set"},
        "post_state": {"formula": "v1-syn", "baseline": {"n": {"syn": 1}, "ema": {"syn": 0.3},
                                                         "latencies": []},
                       "miners": {hk: {"n": {"syn": 2}, "ema": {"syn": 0.8},
                                       "latencies": [[2.0, 20.0]]}}},
    }


def test_write_read_hash_and_determinism(tmp_path):
    log = mk(4, 100)
    h = write_log(tmp_path, log)
    assert h == log_hash(log) == hashlib.sha256(canonical_json(log)).hexdigest()
    p = tmp_path / log_name(4)
    first = p.read_bytes()
    assert read_log(p) == log
    write_log(tmp_path, log)
    assert p.read_bytes() == first  # gzip mtime=0: byte-identical rewrite
    assert gzip.decompress(first) == canonical_json(log)
    idx = json.loads((tmp_path / "index.json").read_text())
    assert idx == {"4": {"end_block": 100, "sha256": h}}


def test_publish_respects_two_tempos(tmp_path):
    priv, pub = tmp_path / "rounds", tmp_path / "public"
    write_log(priv, mk(1, 100))
    write_log(priv, mk(2, 150))
    assert publish_due(priv, pub, current_block=819, tempo=360) == []
    assert publish_due(priv, pub, current_block=820, tempo=360) == [1]
    assert publish_due(priv, pub, current_block=820, tempo=360) == []  # idempotent
    assert publish_due(priv, pub, current_block=10_000, tempo=360) == [2]
    assert (pub / "rounds" / log_name(2)).read_bytes() == (priv / log_name(2)).read_bytes()
    assert latest_published(pub)["round"] == 2


def test_leaderboard_from_published_only_and_escaped(tmp_path):
    priv, pub = tmp_path / "rounds", tmp_path / "public"
    write_leaderboard(pub)  # nothing published yet: a placeholder page, no crash
    assert "No published rounds yet" in (pub / "index.html").read_text(encoding="utf-8")
    write_log(priv, mk(1, 100, hk="<script>alert(1)</script>", reason="schema: '<b>x</b>'"))
    publish_due(priv, pub, current_block=10_000, tempo=360)
    write_leaderboard(pub)
    html = (pub / "index.html").read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html
    assert "<b>x</b>" not in html
    rows = json.loads((pub / "leaderboard.json").read_text(encoding="utf-8"))
    assert rows["round"] == 1 and rows["rows"][0]["weight_u16"] == 65535


def test_leaderboard_rows():
    rows = leaderboard_rows(mk(9, 1))
    r = rows[0]
    assert (r["uid"], r["skill"], r["ema_syn"], r["rounds"]) == (3, 0.42, 0.8, 2)
    assert r["median_latency_s"] == 11.0 and r["valid_docs"] == 1 and r["docs"] == 2
    assert r["reasons"] == {"timeout": 1}


def test_publish_rejects_tampered_private_log(tmp_path):
    import gzip as gz

    import pytest

    priv, pub = tmp_path / "rounds", tmp_path / "public"
    write_log(priv, mk(1, 100))
    write_log(priv, mk(2, 100))
    (priv / log_name(2)).write_bytes(gz.compress(canonical_json(mk(2, 100, hk="evil")), mtime=0))
    with pytest.raises(ValueError, match="round 2"):
        publish_due(priv, pub, current_block=10_000, tempo=360)
    assert not (pub / "rounds" / "index.json").exists()
    assert not (pub / "rounds" / log_name(1)).exists()
    assert not (pub / "rounds" / log_name(2)).exists()


def test_publish_rejects_nonpositive_tempo(tmp_path):
    import pytest

    with pytest.raises(ValueError):
        publish_due(tmp_path, tmp_path / "p", current_block=10, tempo=0)


def test_leaderboard_rows_use_last_set_vector_when_not_due():
    log = mk(9, 1)
    log["weights"] = {"status": "not_due", "u16": {}, "last_set_u16": {"3": 1234}}
    assert leaderboard_rows(log)[0]["weight_u16"] == 1234
    log["weights"] = {"status": "skip:no_positive_skill", "u16": {}}
    assert leaderboard_rows(log)[0]["weight_u16"] == 0
