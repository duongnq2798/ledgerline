"""Write site/content/github-run.json: a real run of `ledgerline verify --chain` on GitHub's machines.

usage: uv run python scripts/site_github_run.py --run 53028253643

The workflow .github/workflows/verify-live.yml runs the check twice a day on the newest published
round. This keeps one run's own words, without GitHub's time stamps, for the home page's run card.
Needs the GitHub CLI, signed in.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

WORKFLOW = "verify live round"
STAMPED = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)\.\d+Z (.*)$")
COMMAND = "uv run ledgerline verify --chain"


def transcript(log: str, sha: str) -> tuple[int, str]:
    """The round and the run's text, in the layout of content/verify-transcript.json."""
    lines = []
    for raw in log.splitlines():
        m = STAMPED.match(raw.split("\t", 2)[-1].lstrip("\ufeff"))
        if m:
            lines.append((m[1], m[2]))
    start = next(i for i, (_, t) in enumerate(lines) if t.startswith("downloaded round "))
    end = next(i for i, (_, t) in enumerate(lines) if i > start and t in ("MATCH", "MISMATCH"))
    body = [t for _, t in lines[start:end + 1]]
    round_ = int(re.match(r"downloaded round (\d+)", body[0])[1])
    exit_ = 0 if body[-1] == "MATCH" else 1
    head = [f"# command: {COMMAND}",
            f"# captured: {lines[end][0]}Z (Linux, GitHub Actions, commit {sha[:7]})",
            f"# round: {round_}"]
    return round_, "\n".join([*head, *body, f"# exit: {exit_}"]) + "\n"


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True,
                          encoding="utf-8").stdout


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out-site", default="site")
    a = ap.parse_args()
    run = json.loads(gh("run", "view", a.run, "--json", "url,headSha,conclusion,workflowName"))
    if run["workflowName"] != WORKFLOW or run["conclusion"] != "success":
        print(f"not a green run of '{WORKFLOW}'", file=sys.stderr)
        return 1
    round_, text = transcript(gh("run", "view", a.run, "--log"), run["headSha"])
    out = Path(a.out_site) / "content" / "github-run.json"
    out.write_text(json.dumps({"url": run["url"], "round": round_, "text": text}, indent=1,
                              ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"round {round_}: {text.splitlines()[-2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
