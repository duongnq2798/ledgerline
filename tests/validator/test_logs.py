import gzip
import hashlib
import json

import pytest

from ledgerline.canon import canonical_json
from ledgerline.validator.logs import (
    chain_weights,
    latest_published,
    leaderboard_rows,
    log_hash,
    log_name,
    publish_due,
    read_log,
    weights_round,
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
        "weights": {"u16": {"3": 65535}, "status": "set",
                    "receipt": {"block_hash": "0xab", "extrinsic_id": "99-0001"}},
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
    assert rows["weights_status"] == "set"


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
    assert leaderboard_rows(log)[0]["weight_u16"] is None  # nothing was set: "not set", not 0


# Review I2 / m13(d): only weights that reached the chain are shown.
NOT_SET = [
    ({"status": "error", "error": "ChainRejected: RATE_LIMITED", "u16": {"3": 65535},
      "float": {"3": 1.0}}, "error"),
    ({"status": "skip:below_min_allowed_weights", "u16": {"3": 65535}, "float": {"3": 1.0}},
     "skip:below_min_allowed_weights"),
    ({"status": "skip:error", "error": "ValueError: x", "u16": {}}, "skip:error"),
    ({"status": "set", "u16": {"3": 65535}, "float": {"3": 1.0}, "resumed": True},
     "set:unconfirmed"),
    ({"status": "set", "u16": {"3": 65535}}, "set:no_receipt"),
    ({"status": "not_due", "u16": {}}, "not_due"),
    ({}, "unknown"),
]


@pytest.mark.parametrize(("weights", "status"), NOT_SET)
def test_unsubmitted_weights_are_not_shown(weights, status):
    log = mk(9, 1)
    log["weights"] = weights
    assert chain_weights(log) == (None, status)
    assert leaderboard_rows(log)[0]["weight_u16"] is None


def test_set_and_fallback_with_receipt_are_shown():
    for status in ("set", "fallback"):
        log = mk(9, 1)
        log["weights"] = {"status": status, "u16": {"3": 777}, "receipt": {"block_hash": "0x1"}}
        assert chain_weights(log) == ({"3": 777}, status)
        assert leaderboard_rows(log)[0]["weight_u16"] == 777


@pytest.mark.parametrize(("weights", "status"), NOT_SET[:2])
def test_leaderboard_files_mark_unset_weights(tmp_path, weights, status):
    priv, pub = tmp_path / "rounds", tmp_path / "public"
    log = mk(1, 100)
    log["weights"] = weights
    write_log(priv, log)
    publish_due(priv, pub, current_block=10_000, tempo=360)
    write_leaderboard(pub)
    board = json.loads((pub / "leaderboard.json").read_text(encoding="utf-8"))
    assert board["weights_status"] == status
    assert [r["weight_u16"] for r in board["rows"]] == [None]
    html = (pub / "index.html").read_text(encoding="utf-8")
    assert "65535" not in html and "not set" in html
    assert "Submitted weight (u16; revealed after commit-reveal)" in html


# -- review I-1: a published round is never skipped or overwritten silently ------------------


def test_publish_same_round_same_bytes_is_a_noop(tmp_path):
    priv, pub = tmp_path / "rounds", tmp_path / "public"
    write_log(priv, mk(1, 100))
    assert publish_due(priv, pub, current_block=10_000, tempo=360) == [1]
    before = (pub / "rounds" / "index.json").read_bytes()
    assert publish_due(priv, pub, current_block=10_000, tempo=360) == []
    assert (pub / "rounds" / "index.json").read_bytes() == before


def test_publish_refuses_a_published_round_with_other_bytes(tmp_path):
    """Review I-1: after a re-anchor, public/rounds still holding the old anchor's round 1 must
    stop publishing, not hide the new round 1 behind the old one."""
    from ledgerline.validator.logs import PublishConflict

    old_priv, priv, pub = tmp_path / "old", tmp_path / "rounds", tmp_path / "public"
    write_log(old_priv, mk(1, 100, hk="5Old"))
    publish_due(old_priv, pub, current_block=10_000, tempo=360)
    old_bytes = (pub / "rounds" / log_name(1)).read_bytes()
    write_log(priv, mk(1, 100, hk="5New"))  # the same index under a new anchor
    with pytest.raises(PublishConflict, match="round"):
        publish_due(priv, pub, current_block=10_000, tempo=360)
    assert (pub / "rounds" / log_name(1)).read_bytes() == old_bytes  # never overwritten


def test_publish_refuses_a_published_round_we_never_wrote(tmp_path):
    from ledgerline.validator.logs import PublishConflict, check_public

    old_priv, priv, pub = tmp_path / "old", tmp_path / "rounds", tmp_path / "public"
    for i in (1, 2, 3):
        write_log(old_priv, mk(i, 100))
    publish_due(old_priv, pub, current_block=10_000, tempo=360)
    write_log(priv, mk(1, 100))  # byte-identical round 1, but rounds 2-3 are foreign
    with pytest.raises(PublishConflict, match="2, 3"):
        check_public(priv, pub)
    with pytest.raises(PublishConflict):
        publish_due(priv, pub, current_block=10_000, tempo=360)
    check_public(old_priv, pub)  # the data dir that wrote them is fine


def test_leaderboard_cluster_column(tmp_path):
    """Spec §10: each row names its cluster; logs without clusters show none."""
    log = mk(9, 1)
    assert leaderboard_rows(log)[0]["cluster"] is None  # Plan 2 log
    log["clusters"] = {"clusters": [["5Hb", "5Ha"]], "links": []}
    log["payout"] = {"top": ["5Ha"], "weights": {}}
    from ledgerline.validator.logs import cluster_membership

    assert cluster_membership(log) == {
        "5Hb": {"cluster": 1, "cluster_size": 2, "winner_pool": False},
        "5Ha": {"cluster": 1, "cluster_size": 2, "winner_pool": True}}
    priv, pub = tmp_path / "rounds", tmp_path / "public"
    lg = mk(1, 100)
    hk = lg["miners"][0]["hotkey"]
    lg["formula"] = "v3-syn-hard"
    lg["clusters"] = {"clusters": [[hk, "other"]], "links": []}
    lg["payout"] = {"top": [hk, "other"], "weights": {hk: 0.5, "other": 0.5}}
    write_log(priv, lg)
    publish_due(priv, pub, current_block=10_000, tempo=360)
    write_leaderboard(pub)
    row = json.loads((pub / "leaderboard.json").read_text(encoding="utf-8"))["rows"][0]
    assert (row["cluster"], row["cluster_size"], row["winner_pool"]) == (1, 2, True)
    html = (pub / "index.html").read_text(encoding="utf-8")
    assert "<th>Cluster</th>" in html and "#1 (2 members, winner pool)" in html
    assert "Formula <b>v3-syn-hard</b>" in html


def test_not_due_round_hides_an_unconfirmed_last_set_vector(tmp_path):
    """Plan 2 parked M6: a not-due round carrying the vector of a set_weights call resumed
    after a restart (outcome unknown) shows "not set", not that vector."""
    log = mk(9, 1)
    log["weights"] = {"status": "not_due", "u16": {}, "last_set_u16": {"3": 1234},
                      "last_set_unconfirmed": True}
    assert chain_weights(log) == (None, "not_due:unconfirmed")
    assert leaderboard_rows(log)[0]["weight_u16"] is None
    priv, pub = tmp_path / "rounds", tmp_path / "public"
    lg = mk(1, 100)
    lg["weights"] = log["weights"]
    write_log(priv, lg)
    publish_due(priv, pub, current_block=10_000, tempo=360)
    write_leaderboard(pub)
    html = (pub / "index.html").read_text(encoding="utf-8")
    assert "<b>not_due:unconfirmed</b>" in html and "outcome is unknown" in html


def _wlog(i, weights):
    lg = mk(i, 100 + i)
    lg["weights"] = weights
    return lg


def _set(u16):
    return {"status": "set", "receipt": {"block_hash": "0xab"}, "u16": u16}


def _not_due(u16):
    return {"status": "not_due", "u16": {}, "last_set_u16": u16}


def _publish_all(tmp_path, logs):
    pub = tmp_path / "public"
    for lg in logs:
        write_log(pub / "rounds", lg)
    return pub


def test_weights_round_points_at_the_set_round_shown_by_a_not_due_round(tmp_path):
    logs = [_wlog(10, _set({"1": 65535})), _wlog(11, _not_due({"1": 65535}))]
    pub = _publish_all(tmp_path, logs)
    vector, _ = chain_weights(logs[1])
    assert weights_round(pub, logs[1], vector) == 10


def test_weights_round_is_the_newest_round_when_it_is_itself_set(tmp_path):
    logs = [_wlog(10, _set({"1": 65535})), _wlog(11, _set({"1": 65535}))]
    pub = _publish_all(tmp_path, logs)
    vector, _ = chain_weights(logs[1])
    assert weights_round(pub, logs[1], vector) == 11


def test_weights_round_is_none_for_an_unconfirmed_vector(tmp_path):
    nd = _not_due({"1": 65535})
    nd["last_set_unconfirmed"] = True
    logs = [_wlog(10, _set({"1": 65535})), _wlog(11, nd)]
    pub = _publish_all(tmp_path, logs)
    vector, _ = chain_weights(logs[1])
    assert vector is None and weights_round(pub, logs[1], vector) is None


def test_weights_round_is_none_beyond_max_back(tmp_path):
    logs = [_wlog(1, _set({"1": 65535}))] + [_wlog(i, _not_due({"1": 65535})) for i in range(2, 8)]
    pub = _publish_all(tmp_path, logs)
    vector, _ = chain_weights(logs[-1])
    assert weights_round(pub, logs[-1], vector, max_back=3) is None
    assert weights_round(pub, logs[-1], vector, max_back=64) == 1


def test_weights_round_skips_an_older_set_with_a_different_vector(tmp_path):
    logs = [_wlog(8, _set({"1": 65535})), _wlog(9, _set({"1": 1000, "2": 64535})),
            _wlog(10, _not_due({"1": 1000, "2": 64535})), _wlog(11, _not_due({"1": 1000, "2": 64535}))]
    pub = _publish_all(tmp_path, logs)
    vector, _ = chain_weights(logs[-1])
    assert weights_round(pub, logs[-1], vector) == 9


def test_leaderboard_json_carries_weights_round(tmp_path):
    priv, pub = tmp_path / "rounds", tmp_path / "public"
    write_log(priv, _wlog(10, _set({"3": 65535})))
    write_log(priv, _wlog(11, _not_due({"3": 65535})))
    publish_due(priv, pub, current_block=10_000, tempo=360)
    write_leaderboard(pub)
    data = json.loads((pub / "leaderboard.json").read_text(encoding="utf-8"))
    assert data["weights_round"] == 10
    assert data["round"] == 11 and data["weights_status"] == "not_due" and data["rows"]
    assert "Weights set at round 10." in (pub / "index.html").read_text(encoding="utf-8")


def _vec_logs():
    return [_wlog(8, _set({"1": 65535})), _wlog(9, _not_due({"1": 65535})),
            _wlog(10, _not_due({"1": 65535})), _wlog(11, _not_due({"1": 65535}))]


def test_weights_round_skips_a_missing_older_log(tmp_path):
    logs = _vec_logs()
    pub = _publish_all(tmp_path, logs)
    (pub / "rounds" / log_name(10)).unlink()
    vector, _ = chain_weights(logs[-1])
    assert weights_round(pub, logs[-1], vector) == 8


@pytest.mark.parametrize("kind", ["not_gzip", "gzip_of_non_json", "truncated_gzip",
                                  "gzip_of_json_array", "gzip_of_json_string"])
def test_weights_round_skips_a_corrupt_older_log(tmp_path, kind):
    logs = _vec_logs()
    pub = _publish_all(tmp_path, logs)
    path = pub / "rounds" / log_name(10)
    if kind == "not_gzip":
        path.write_bytes(b"not gzip")
    elif kind == "gzip_of_non_json":
        path.write_bytes(gzip.compress(b"not json"))
    elif kind == "gzip_of_json_array":  # valid JSON, not an object
        path.write_bytes(gzip.compress(b"[1, 2]"))
    elif kind == "gzip_of_json_string":
        path.write_bytes(gzip.compress(b'"round"'))
    else:
        whole = path.read_bytes()
        path.write_bytes(whole[: len(whole) // 2])
    vector, _ = chain_weights(logs[-1])
    assert weights_round(pub, logs[-1], vector) == 8


def test_write_leaderboard_survives_an_unreadable_older_log(tmp_path):
    logs = _vec_logs()
    pub = _publish_all(tmp_path, logs)
    (pub / "rounds" / log_name(10)).write_bytes(b"not gzip")
    (pub / "rounds" / log_name(9)).unlink()
    write_leaderboard(pub)
    data = json.loads((pub / "leaderboard.json").read_text(encoding="utf-8"))
    assert data["round"] == 11 and data["weights_round"] == 8
    assert (pub / "index.html").exists()
