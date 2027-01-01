"""GitHub's own run of `ledgerline verify --chain`, as the home page's run card keeps it."""

import json
from pathlib import Path

from scripts.site_github_run import COMMAND, transcript

LOG = "\n".join(f"verify\tRun\t{t}" for t in (
    "\ufeff2026-12-31T19:49:00.1000000Z ##[group]Run uv run ledgerline verify --chain",
    "2026-12-31T19:49:58.2000000Z downloaded round 1052 from https://example.test",
    "2026-12-31T19:50:01.3000000Z ok   seed",
    "2026-12-31T19:50:02.4000000Z {verdict}",
    "2026-12-31T19:50:03.5000000Z Post job cleanup."))


def test_transcript_keeps_the_tools_words_and_drops_the_rest():
    round_, text = transcript(LOG.replace("{verdict}", "MATCH"), "0123456789abcdef")
    assert round_ == 1052
    assert text.splitlines() == [
        f"# command: {COMMAND}",
        "# captured: 2026-12-31T19:50:02Z (Linux, GitHub Actions, commit 0123456)",
        "# round: 1052", "downloaded round 1052 from https://example.test", "ok   seed", "MATCH",
        "# exit: 0"]


def test_a_mismatch_keeps_its_exit_code():
    assert transcript(LOG.replace("{verdict}", "MISMATCH"), "a" * 40)[1].endswith("# exit: 1\n")


def test_the_committed_run_is_a_green_one_of_ours():
    path = Path(__file__).parents[1] / "site" / "content" / "github-run.json"
    run = json.loads(path.read_text(encoding="utf-8"))
    assert run["url"].startswith("https://github.com/duongnq2798/ledgerline/actions/runs/")
    assert run["text"].endswith("MATCH\n# exit: 0\n")
