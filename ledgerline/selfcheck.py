"""Self-check and round pages (spec §10 `/rounds/<i>`, G8).

`ledgerline selfcheck` runs beside the validator (supervisord program `selfcheck`; it is not
internet-facing). Every poll it:
1. runs the validator's own recompute of the newest published round that has no current result:
   `ledgerline recompute --chain --network N --netuid U --public <dir> --round i`, and stores
   the outcome in public/rounds/round-NNNNNN.check.json;
2. writes public/rounds/round-NNNNNN.html for each published round and public/rounds/index.html.
Port 8100 serves both, next to the logs; they move with public/rounds on a re-anchor.

A badge comes only from a check that actually ran on the current bytes of the round's log:
MATCH (exit 0, last line MATCH) or MISMATCH (exit 1, last line MISMATCH). Anything else (an
input error, inconclusive, a timeout, a crash) is "no verdict", retried RETRY_S later at most
MAX_ATTEMPTS times. A result for other log bytes is stale and shows as "not checked yet".
Checks that recompute marks skip are listed as skipped, never as passed.
"""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import logging
import re
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from . import __version__
from .canon import canonical_json
from .gateway.pages import esc as _esc  # the gateway's escaper: quotes and all
from .validator.logs import load_index, log_name
from .validator.state import atomic_write

log = logging.getLogger("ledgerline.selfcheck")

VERSION = "ll-selfcheck/1"
WINDOW = 50  # recompute reads the rounds in (i - 50, i] (mechanism window, spec §6.5)
BACKLOG = 48  # only the newest 48 published rounds (a day at 30-minute rounds) are checked
MAX_ATTEMPTS = 4
RETRY_S = 900.0
TIMEOUT_S = 600.0
MAX_OUTPUT_LINES = 400
_LINE = re.compile(r"^  (ok  |FAIL|skip) ([^:]+?)(?::|$)")




def stem(i: int) -> str:
    return log_name(i).removesuffix(".json.gz")


def check_path(public: Path, i: int) -> Path:
    return Path(public) / "rounds" / f"{stem(i)}.check.json"


def published(public: Path) -> list[int]:
    return sorted(int(k) for k in load_index(Path(public) / "rounds"))


def log_sha256(public: Path, i: int) -> str:
    return hashlib.sha256((Path(public) / "rounds" / log_name(i)).read_bytes()).hexdigest()


def read_check(public: Path, i: int) -> dict[str, Any] | None:
    try:
        c = json.loads(check_path(public, i).read_bytes())
    except (OSError, ValueError):
        return None
    return c if isinstance(c, dict) and c.get("version") == VERSION else None


def current_check(public: Path, i: int) -> dict[str, Any] | None:
    """The stored result if it is for the log's current bytes, else None."""
    c = read_check(public, i)
    try:
        return c if c is not None and c.get("log_sha256") == log_sha256(public, i) else None
    except OSError:
        return None


def _age_s(c: dict[str, Any], now: dt.datetime) -> float:
    try:
        t = dt.datetime.strptime(c["checked_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.UTC)
    except (KeyError, TypeError, ValueError):
        return float("inf")
    return (now - t).total_seconds()


def due(public: Path, now: dt.datetime) -> list[int]:
    """Rounds to check, newest first: no current result, or no verdict yet with attempts left
    and the last attempt at least RETRY_S ago."""
    out = []
    for i in reversed(published(public)[-BACKLOG:]):
        c = current_check(public, i)
        if c is None or (c.get("verdict") is None and c.get("attempts", 0) < MAX_ATTEMPTS
                         and _age_s(c, now) >= RETRY_S):
            out.append(i)
    return out


def recompute_argv(public: Path, i: int, network: str, netuid: int) -> list[str]:
    return [sys.executable, "-m", "ledgerline.cli", "recompute", "--chain", "--network", network,
            "--netuid", str(netuid), "--public", str(public), "--round", str(i)]


def parse_output(code: int, out: str) -> dict[str, Any]:
    lines = out.splitlines()
    last = lines[-1].strip() if lines else ""
    verdict = ("MATCH" if code == 0 and last == "MATCH" else
               "MISMATCH" if code == 1 and last == "MISMATCH" else None)
    marks: dict[str, list[str]] = {"ok  ": [], "FAIL": [], "skip": []}
    for ln in lines:
        m = _LINE.match(ln)
        if m:
            marks[m.group(1)].append(m.group(2))
    return {"verdict": verdict, "counts": {"ok": len(marks["ok  "]), "fail": len(marks["FAIL"]),
                                           "skip": len(marks["skip"])},
            "failed": marks["FAIL"], "skipped": marks["skip"]}


Runner = Callable[..., subprocess.CompletedProcess]


def run_check(public: Path, i: int, argv: Sequence[str], *, code_sha: str,
              runner: Runner = subprocess.run, timeout_s: float = TIMEOUT_S,
              now: Callable[[], dt.datetime] = lambda: dt.datetime.now(dt.UTC)) -> dict[str, Any]:
    """Run one recompute and store its result. The log's sha256 is taken before the run; if the
    log changed during it, the result is stored for the old bytes and so shows as stale."""
    sha = log_sha256(public, i)
    prev = read_check(public, i)
    attempts = (prev.get("attempts", 0) if prev and prev.get("log_sha256") == sha else 0) + 1
    t0 = time.monotonic()
    error = None
    try:
        p = runner(list(argv), capture_output=True, text=True, timeout=timeout_s, check=False)
        code, out, err = p.returncode, p.stdout or "", p.stderr or ""
    except subprocess.TimeoutExpired:
        code, out, err, error = None, "", "", f"timed out after {timeout_s:g} s"
    except OSError as e:
        code, out, err, error = None, "", "", f"did not start: {type(e).__name__}"
    parsed = parse_output(code if code is not None else -1, out)
    if parsed["verdict"] is None and error is None:
        tail = (err.strip().splitlines() or ["(no output)"])[-1]
        error = f"exit {code}: {tail[:300]}"
    shown = ["ledgerline", *list(argv)[3:]]  # `python -m ledgerline.cli` -> `ledgerline`
    result = {"version": VERSION, "round": i, "log_sha256": sha, "verdict": parsed["verdict"],
              "exit_code": code, "checked_at": now().strftime("%Y-%m-%dT%H:%M:%SZ"),
              "duration_s": round(time.monotonic() - t0, 1),
              "tool": {"ledgerline": __version__, "code_sha": code_sha},
              "command": shown, "counts": parsed["counts"], "failed": parsed["failed"],
              "skipped": parsed["skipped"], "output": out.splitlines()[-MAX_OUTPUT_LINES:],
              "attempts": attempts, "error": error}
    atomic_write(check_path(public, i), canonical_json(result), 0o644)
    return result


# --- pages -------------------------------------------------------------------------------------

CSS = ("body{font:15px/1.5 system-ui,sans-serif;max-width:60rem;margin:1rem auto;padding:0 1rem}"
       "table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:.2rem .5rem}"
       "pre{background:#f6f6f6;padding:.6rem;overflow:auto}.MATCH{color:#060}"
       ".MISMATCH{color:#a00}.none{color:#666}")


def badge(c: dict[str, Any] | None) -> tuple[str, str]:
    """(css class, text) for a round's current check result."""
    if c is None:
        return "none", "not checked yet"
    if c.get("verdict") in ("MATCH", "MISMATCH"):
        n = c["counts"]
        return c["verdict"], (f"{c['verdict']} ({n['ok']} checks ok, {n['skip']} skipped, "
                              f"{n['fail']} failed; {c['checked_at']})")
    return "none", (f"no verdict yet (attempt {c.get('attempts')} of {MAX_ATTEMPTS}: "
                    f"{c.get('error')})")


def _download(public_url: str, i: int, rounds: Sequence[int], network: str, netuid: int) -> str:
    need = " ".join(str(j) for j in rounds if i - WINDOW < j <= i)
    return (f"U={public_url or 'http://HOST:8100'}\n"
            "mkdir -p public/rounds\n"
            'curl -fsS -o public/rounds/index.json "$U/rounds/index.json"\n'
            f"for n in {need}; do\n"
            '  f=$(printf "round-%06d.json.gz" "$n")\n'
            '  curl -fsS -o "public/rounds/$f" "$U/rounds/$f"\n'
            "done\n"
            f"ledgerline recompute --chain --network {network} --netuid {netuid} "
            f"--public public --round {i}")


def round_page(lg: dict[str, Any], i: int, c: dict[str, Any] | None, rounds: Sequence[int],
               public_url: str, network: str, netuid: int) -> str:
    cls, text = badge(c)
    uid = {m.get("hotkey"): m.get("uid") for m in lg.get("miners") or []}
    skills = sorted((lg.get("skills") or {}).items(), key=lambda kv: (-kv[1], kv[0]))
    rows = "".join(f"<tr><td>{_esc(uid.get(hk))}</td><td><code>{_esc(hk)}</code></td>"
                   f"<td>{_esc(f'{s:.4f}')}</td></tr>" for hk, s in skills)
    detail = ""
    if c is not None:
        skipped = ", ".join(c.get("skipped") or []) or "none"
        failed = ", ".join(c.get("failed") or []) or "none"
        detail = (f"<p>Command: <code>{_esc(' '.join(c['command']))}</code>, exit "
                  f"{_esc(c['exit_code'])}, {_esc(c['duration_s'])} s, ledgerline "
                  f"{_esc(c['tool']['ledgerline'])} at commit {_esc(c['tool']['code_sha'])}.</p>"
                  f"<p>Skipped (not counted as passed): {_esc(skipped)}. Failed: "
                  f"{_esc(failed)}.</p><pre>{_esc(chr(10).join(c.get('output') or []))}</pre>")
    v = lg.get("validator") or {}
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Round {i}'
            f"</title><style>{CSS}</style></head><body><h1>Round {i}</h1>"
            f"<p>End block {_esc(lg.get('end_block'))}, formula {_esc(lg.get('formula'))}, "
            f"validator <code>{_esc(v.get('hotkey'))}</code> (uid {_esc(v.get('uid'))}), "
            f"{len(lg.get('docs') or [])} documents, {len(lg.get('miners') or [])} miners, "
            f"weights {_esc((lg.get('weights') or {}).get('status'))}.</p>"
            f'<p><a href="{_esc(log_name(i))}">Raw round log</a> | '
            f'<a href="index.html">All rounds</a> | <a href="../">Leaderboard</a></p>'
            f'<h2>Validator self-check: <span class="{cls}">{_esc(text)}</span></h2>{detail}'
            "<h2>Check it yourself</h2><p>Download this round, the rounds it depends on and the "
            "index, then recompute against the chain (in a checkout of the Ledgerline "
            "repository with the <code>chain</code> extra, <code>uv sync --extra chain</code>, "
            "on Linux or macOS; without chain access, drop "
            "<code>--chain --network ... --netuid ...</code> and add "
            "<code>--skip-signatures</code>):</p>"
            f"<pre>{_esc(_download(public_url, i, rounds, network, netuid))}</pre>"
            "<h2>Skills</h2><table><tr><th>uid</th><th>Hotkey</th><th>Skill</th></tr>"
            f"{rows}</table></body></html>")


def index_page(entries: Sequence[tuple[int, dict[str, Any] | None]]) -> str:
    rows = ""
    for i, c in entries:
        cls, text = badge(c)
        rows += (f'<tr><td><a href="{stem(i)}.html">{i}</a></td><td class="{cls}">'
                 f'{_esc(text)}</td><td><a href="{log_name(i)}">log</a></td></tr>')
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Rounds</title>'
            f"<style>{CSS}</style></head><body><h1>Published rounds</h1>"
            '<p><a href="../">Leaderboard</a></p><table><tr><th>Round</th>'
            f"<th>Validator self-check</th><th>Raw</th></tr>{rows}</table></body></html>")


def write_pages(public: Path, public_url: str, network: str, netuid: int) -> int:
    """Rewrite every round page whose content changed, and the index. Returns pages written."""
    public, rounds = Path(public), published(public)
    written, entries = 0, []
    for i in rounds:
        try:
            lg = json.loads(gzip.decompress((public / "rounds" / log_name(i)).read_bytes()))
        except (OSError, ValueError, EOFError) as e:
            log.warning("selfcheck: round %d unreadable: %s", i, type(e).__name__)
            continue
        c = current_check(public, i)
        entries.append((i, c))
        text = round_page(lg, i, c, rounds, public_url, network, netuid).encode()
        path = public / "rounds" / f"{stem(i)}.html"
        if not path.exists() or path.read_bytes() != text:
            atomic_write(path, text, 0o644)
            written += 1
    atomic_write(public / "rounds" / "index.html", index_page(entries[::-1]).encode(), 0o644)
    return written


def run_forever(public: Path, *, public_url: str, network: str, netuid: int, code_sha: str,
                poll_s: float = 60.0) -> None:
    while True:
        todo: list[int] = []
        try:
            todo = due(public, dt.datetime.now(dt.UTC))
            if todo:
                i = todo[0]
                r = run_check(public, i, recompute_argv(public, i, network, netuid),
                              code_sha=code_sha)
                log.info("selfcheck round %d: %s (exit %s, %.1f s)", i, r["verdict"] or
                         "no verdict", r["exit_code"], r["duration_s"])
            write_pages(public, public_url, network, netuid)
        except (OSError, ValueError) as e:  # a half-published round: try again next poll
            log.warning("selfcheck: %s: %s", type(e).__name__, e)
        time.sleep(poll_s if not todo else 1.0)
