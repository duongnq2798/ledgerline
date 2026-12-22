"""The public site (site/) restates the self-check's command, download recipe and check.json
format. These tests fail when the site's copies (site/test/fixtures) drift from the Python code
(Plan 6 D18)."""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import re
import subprocess
from pathlib import Path

import pytest

from ledgerline import selfcheck as sc
from ledgerline.validator.logs import publish_due, write_log

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
FIX = SITE / "test" / "fixtures"
NOW = dt.datetime(2026, 12, 12, 12, 0, tzinfo=dt.UTC)


def test_judge_command_and_recipe_match_selfcheck():
    cases = json.loads((FIX / "judge-golden.json").read_text(encoding="utf-8"))["cases"]
    assert [c["round"] for c in cases] == [72, 71]  # the newest round, and one with i + 1 published
    for g in cases:
        argv = sc.judge_argv(Path("public"), g["round"], "test", 697)
        assert " ".join(sc.display_command(argv)) == g["command"]
        assert sc._download(g["publicUrl"], g["round"], g["rounds"], "test", 697) == g["recipe"]
    assert sc.WINDOW == 50  # site/lib/judge.ts WINDOW
    # round 71's recipe fetches round 72 (selfcheck.needed), round 72's has no round 73
    assert " 70 71 72; do" in cases[1]["recipe"] and " 71 72; do" in cases[0]["recipe"]


def _published_round_one(tmp_path: Path) -> Path:
    lg = {"version": "ll-round/3", "round": 1, "end_block": 100, "formula": "v4-syn-llr",
          "validator": {"hotkey": "vali", "uid": 0}, "registered": [], "docs": [],
          "miners": [], "skills": {}, "post_state": {"miners": {}}}
    write_log(tmp_path / "rounds", lg)
    publish_due(tmp_path / "rounds", tmp_path / "public", current_block=10**9, tempo=10)
    return tmp_path / "public"


RUNS = {
    "match": (0, ("round 1 formula v4-syn-llr\n  ok   rescore\n"
                  "  skip chain_log_hash: older round\nMATCH\n"), ""),
    "mismatch": (1, "round 1 formula v4-syn-llr\n  FAIL u16: differs\nMISMATCH\n", ""),
    "no-verdict": (3, "", "error: inconclusive: not on chain yet\n"),
}


def test_published_fixtures_are_what_the_validator_writes(tmp_path):
    pub = _published_round_one(tmp_path)
    fix = FIX / "selfcheck"
    assert (pub / "rounds" / "index.json").read_bytes() == (fix / "index.json").read_bytes()
    # gzip bytes depend on the zlib build, so compare what they hold
    gz = "round-000001.json.gz"
    assert gzip.decompress((pub / "rounds" / gz).read_bytes()) == gzip.decompress(
        (fix / gz).read_bytes())


@pytest.mark.parametrize("name", sorted(RUNS))
def test_check_fixtures_are_what_run_check_writes(tmp_path, name):
    pub = _published_round_one(tmp_path)
    code, out, err = RUNS[name]

    def runner(argv, **kw):
        return subprocess.CompletedProcess(argv, code, out, err)

    got = sc.run_check(pub, 1, sc.recompute_argv(pub, 1, "test", 697), code_sha=lambda: "f53fc05",
                       runner=runner, now=lambda: NOW)
    fix = FIX / "selfcheck"
    want = json.loads((fix / f"{name}.check.json").read_text(encoding="utf-8"))
    got["tool"]["ledgerline"] = want["tool"]["ledgerline"]  # the package version moves on
    skip = ("duration_s", "log_sha256")
    assert {k: v for k, v in got.items() if k not in skip} == {
        k: v for k, v in want.items() if k not in skip}
    assert got["log_sha256"] == sc.log_sha256(pub, 1)  # the gzip file's own sha256 ...
    gz = (fix / "round-000001.json.gz").read_bytes()
    assert want["log_sha256"] == hashlib.sha256(gz).hexdigest()  # ... in the fixture too
    assert want["version"] == sc.VERSION and sc.MAX_ATTEMPTS == 4  # site/lib/parse.ts, verdict.ts


def test_site_backlog_is_the_selfchecks():
    # the site says the self-check covers only the newest BACKLOG published rounds, and that an
    # older round has no result (site/lib/verdict.ts); /rounds shows exactly that many
    ts = (SITE / "lib" / "verdict.ts").read_text(encoding="utf-8")
    m = re.search(r"^export const BACKLOG = (\d+);", ts, flags=re.MULTILINE)
    assert m is not None and int(m[1]) == sc.BACKLOG == 48
