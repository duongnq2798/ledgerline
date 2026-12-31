"""The one-line install, end to end, on a machine that has nothing: real curl, uv, packages,
btcli and Chromium, a real terminal (pty), and a fake model server. CI runs it
(.github/workflows/install.yml); it needs Linux or macOS and only Python's standard library.

    python3 tests/start/install_e2e.py

It installs the branch that is checked out here into a temporary HOME. Nothing is registered: no
run gets a yes or --register. The wallet it makes is thrown away and holds nothing.
"""

from __future__ import annotations

import functools
import hashlib
import http.server
import json
import os
import pty
import re
import secrets
import select
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

import fake_model

ROOT = Path(__file__).resolve().parents[2]
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
PASSWORD = secrets.token_urlsafe(24)
MINUTE = 60


class Talk:
    """One command in a terminal of its own. The part that shows the wallet's secret words is not
    copied to the log."""

    def __init__(self, command: str, env: dict[str, str]) -> None:
        print(f"\n$ {command}", flush=True)
        self.seen, self.at, self.printed = "", 0, 0
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execvpe("bash", ["bash", "-c", command], env)

    def _more(self, end: float) -> bool:
        if time.monotonic() > end:
            os.kill(self.pid, 9)
            raise AssertionError(f"no answer in time; waiting after: {self.seen[self.at:][-300:]!r}")
        if not select.select([self.fd], [], [], 1)[0]:
            return True
        try:
            data = os.read(self.fd, 65536)
        except OSError:  # Linux says so when the other side has closed
            data = b""
        self.seen += ANSI.sub("", data.decode("utf-8", "replace")).replace("\r", "")
        self._print(final=not data)
        return bool(data)

    def _print(self, final: bool) -> None:
        text = self.seen if final else self.seen[:self.seen.rfind("\n") + 1]
        hide = text.find("== 2. The wallet")
        if hide >= 0:
            show = text.find("== 3.", hide)
            text = text[:hide] + "== 2. (not shown here)\n" + (text[show:] if show >= 0 else "")
        print(text[self.printed:], end="", flush=True)
        self.printed = max(self.printed, len(text))

    def answer(self, prompt: str, text: str, minutes: float = 1, skip: str = "") -> None:
        """Answer this prompt. Enter goes to a `skip` prompt, if that one comes first."""
        end = time.monotonic() + minutes * MINUTE
        while (i := self.seen.find(prompt, self.at)) < 0:
            if skip and (j := self.seen.find(skip, self.at)) >= 0:
                self.at = j + len(skip)
                os.write(self.fd, b"\n")
                continue
            assert self._more(end), f"it ended before it asked: {prompt}"
        self.at = i + len(prompt)
        time.sleep(0.5)  # a hidden question first switches the echo off
        os.write(self.fd, text.encode() + b"\n")

    def end(self, minutes: float) -> int:
        end = time.monotonic() + minutes * MINUTE
        while self._more(end):
            pass
        code = os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])
        os.close(self.fd)
        for secret in (fake_model.KEY, PASSWORD):
            assert secret not in self.seen, "a secret was printed"
        return code


def tree(folder: Path) -> dict[str, str]:
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def main() -> None:
    root = os.geteuid() == 0
    home = Path(tempfile.mkdtemp(prefix="ledgerline-install-")).resolve()
    clone = home / "ledgerline"
    branch = subprocess.run(["git", "-c", f"safe.directory={ROOT}", "-C", str(ROOT), "branch",
                             "--show-current"], check=True, capture_output=True,
                            text=True).stdout.strip()
    assert branch, "check out a branch first: a clone needs one"
    # CI checks the code out as another user than root: git asks to be told that this is fine.
    (home / ".gitconfig").write_text(f"[safe]\n\tdirectory = {ROOT}\n\tdirectory = {ROOT}/.git\n")

    model = fake_model.serve(0)
    files = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "site" / "public")))
    for s in (model, files):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    api = f"http://127.0.0.1:{model.server_port}"

    # Without a user session here: a user's systemd reads the real HOME, not this one. So the miner
    # runs in the terminal for a user, and as a service for root.
    keep = ("PATH", "LANG", "USER", "LOGNAME", "SHELL", "TMPDIR")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env |= {"HOME": str(home), "TERM": "dumb", "LEDGERLINE_REPO_URL": ROOT.as_uri(),
            "LEDGERLINE_REF": branch}

    def install(*options: str) -> Talk:
        url = f"http://127.0.0.1:{files.server_port}/miner.sh"
        return Talk(f"curl -fsSL {url} | bash" + (f" -s -- {' '.join(options)}" if options else ""),
                    env)

    def calls() -> int:
        with urllib.request.urlopen(f"{api}/calls") as r:
            return json.load(r)["calls"]

    # A dry run on a clean machine leaves nothing behind.
    before = tree(home)
    t = install("--dry-run")
    assert t.end(1) == 0 and tree(home) == before

    # A person at a terminal, from nothing to a scored local check.
    t = install("--check-only")
    t.answer("API key (hidden", fake_model.KEY, 15)
    t.answer("Number", "5")
    t.answer("Its base URL", f"{api}/v1")
    t.answer("Model id", fake_model.MODEL)
    t.answer("Enter password", PASSWORD, 3)
    t.answer("Retype password", PASSWORD)
    t.answer("Enter: go on with it", "", 5)  # the fake model knows three of the six pages
    assert t.end(1) == 0
    assert "over 6 documents (6 valid answers)" in t.seen and "Download it?" not in t.seen
    assert "no service, nothing registered" in t.seen
    env_file, wallet = clone / "miner.env", home / ".bittensor" / "wallets" / "ll-miner"
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    assert (wallet / "hotkeys" / "default").is_file()
    state = (clone / ".start" / "state.json").read_text()
    log = (clone / ".start" / "test.log").read_text()
    assert fake_model.KEY not in state + log and calls() == 7

    # The same command again: nobody answers, nothing changes, no model call is paid for.
    def snapshot() -> tuple:
        head = subprocess.run(["git", "-C", str(clone), "rev-parse", "HEAD"], check=True, env=env,
                              capture_output=True, text=True).stdout
        return head, env_file.read_bytes(), env_file.stat().st_mtime_ns, tree(wallet), state, calls()

    first = snapshot()
    t = install("--check-only")
    assert t.end(5) == 0
    assert "is up to date" in t.seen and "tested before" in t.seen and "Scored before" in t.seen
    state = (clone / ".start" / "state.json").read_text()
    assert snapshot() == first, "the second run changed something"

    # New pages, on request: this is where the browser comes in.
    t = install("--check-only", "--check")
    t.answer("Download it?", "y", 2)
    t.answer("Enter: go on with it", "", 8)
    assert t.end(1) == 0 and "over 8 documents (8 valid answers)" in t.seen

    # The sample pages: the fake model knows three of them exactly.
    t = install("--check-only", "--yes", "--check", "--sample-pages")
    assert t.end(5) == 0
    assert "over 6 documents (6 valid answers)" in t.seen and t.seen.count("  1.000  ") == 3

    # A miner that was started by hand holds the port. Without a person it is left alone; after a yes
    # the service takes its place.
    if root:
        by_hand = ("set -a; . ./miner.env; LEDGERLINE_VLM_MODEL=old/model; "
                   "exec .venv/bin/ledgerline miner --backend vlm")
        old = subprocess.Popen(["bash", "-c", by_hand], cwd=clone, env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(120):
                try:
                    urllib.request.urlopen("http://127.0.0.1:8091/health", timeout=3).close()
                    break
                except OSError:
                    assert old.poll() is None, "the miner started by hand ended"
                    time.sleep(0.5)
            t = install("--status")
            t.end(3)
            assert f"(process {old.pid})" in t.seen and "running (systemd)" not in t.seen
            t = install("--yes")
            assert t.end(5) == 4 and "It was left alone" in t.seen and old.poll() is None
            t = install()
            t.answer("Stop it, and run the miner from here instead, as a service?", "", 5)
            t.answer("Enter: look again, q: stop", "q", 3, skip="Your public IPv4 address")
            assert t.end(1) == 4 and "Its model is old/model" in t.seen
            assert old.wait(10) is not None and "Starting it as a systemd service" in t.seen
        finally:
            old.kill()
            old.wait()
            subprocess.run(["systemctl", "disable", "--now", "ledgerline-miner"], check=False)

    # The whole command without a yes: it starts the miner and stops at the port, which is closed
    # on this machine. Nothing is registered.
    t = install("--yes")
    try:
        assert t.end(5) == 4, "a closed port must stop the run with exit code 4"
        assert "== 6. Can the validator reach it?" in t.seen and "== 7." not in t.seen
        assert "othing was registered" in t.seen
        if root:
            assert "Starting it as a systemd service" in t.seen
            t = install("--yes")
            assert t.end(5) == 4 and "Nothing to change" in t.seen
            t = install("--status")
            t.end(3)
            assert "running (systemd) on port 8091" in t.seen
    finally:
        if root:
            subprocess.run(["systemctl", "disable", "--now", "ledgerline-miner"], check=False)
    print("\nThe one-line install works on this machine.")


if __name__ == "__main__":
    sys.exit(main())
