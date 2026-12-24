import gzip
import hashlib
import json

import pytest

from scripts.site_record import JUDGING, OUT, build_record, judging_text


def _world(last=6, first=2):
    index, logs, checks = {}, {}, {}
    for n in range(first, last + 1):
        body = f"round {n}".encode()
        logs[n] = gzip.compress(body, mtime=0)
        index[str(n)] = {"sha256": hashlib.sha256(body).hexdigest()}
        checks[n] = {"verdict": "MATCH", "log_sha256": hashlib.sha256(logs[n]).hexdigest()}
    return index, logs, checks


def _build(world):
    return build_record(*world, "2026-12-24T12:00:00Z", checked_from=4)


def test_record_ends_at_the_newest_checked_round():
    index, logs, checks = _world()
    del checks[6]  # published, not checked yet
    assert _build((index, logs, checks)) == {
        "read_at": "2026-12-24T12:00:00Z", "first_round": 2, "checked_from": 4, "round": 5}


def test_a_gap_a_missing_check_and_a_mismatch_are_errors():
    index, logs, checks = _world()
    del index["3"]
    with pytest.raises(ValueError, match="gap"):
        _build((index, logs, checks))
    index, logs, checks = _world()
    del checks[5]
    with pytest.raises(ValueError, match="missing"):
        _build((index, logs, checks))
    index, logs, checks = _world()
    checks[5]["verdict"] = "MISMATCH"
    with pytest.raises(ValueError, match="round 5: the self-check says MISMATCH"):
        _build((index, logs, checks))


def test_a_check_of_other_bytes_or_a_swapped_log_is_an_error():
    index, logs, checks = _world()
    checks[5]["log_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="other log bytes"):
        _build((index, logs, checks))
    index, logs, checks = _world()
    index["5"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="not the one in the index"):
        _build((index, logs, checks))


def test_the_judges_page_carries_the_recorded_numbers():
    page = JUDGING.read_text(encoding="utf-8")
    assert judging_text(page, json.loads(OUT.read_text(encoding="utf-8"))) == page
