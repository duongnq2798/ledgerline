"""Keeping the miner running: a systemd service where there is systemd, else this terminal."""

from __future__ import annotations

import collections
import getpass
import logging
import logging.handlers
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

import httpx

NAME = "ledgerline-miner"
Run = Callable[..., subprocess.CompletedProcess]


def miner_argv() -> list[str]:
    return [sys.executable, "-m", "ledgerline.cli", "miner", "--backend", "vlm"]


def clean_env(env: Mapping[str, str]) -> dict[str, str]:
    """This process's environment without any setting of ours: miner.env alone decides."""
    return {k: v for k, v in env.items() if not k.startswith("LEDGERLINE_")}


def port_free(port: int, host: str = "0.0.0.0") -> bool:
    with socket.socket() as s:
        if os.name == "posix":  # a port in TIME_WAIT is free; on Windows this flag means more
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
        except OSError:
            return False
    return True


def any_free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def healthy(port: int) -> bool:
    """A miner of this kind answers on this machine."""
    try:
        r = httpx.get(f"http://127.0.0.1:{port}/health", timeout=3, trust_env=False)
        return r.status_code == 200 and r.json() == {"ok": True}
    except (httpx.HTTPError, ValueError):
        return False


@dataclass(frozen=True)
class Holder:
    """The process that listens on a port."""

    pid: int
    argv: tuple[str, ...]
    born: str  # its start time in clock ticks: with the pid it names one process, for good
    settings: Mapping[str, str]  # the ones in SHOWN that it was started with
    service: bool = False  # systemd runs it as `ledgerline-miner`, for this login or another

    @property
    def miner(self) -> bool:
        """It runs `ledgerline miner`, through the script, `uv run` or `python -m`."""
        return any(Path(a).name in ("ledgerline", "ledgerline.cli") and b == "miner"
                   for a, b in zip(self.argv, self.argv[1:], strict=False))

    @property
    def command(self) -> str:
        return " ".join(self.argv)


# What we read of another process's environment. Its model key is there too, and stays there.
SHOWN = ("LEDGERLINE_VLM_MODEL", "LEDGERLINE_WALLET_NAME", "LEDGERLINE_WALLET_HOTKEY",
         "LEDGERLINE_WALLET_PATH", "HOME")


def _process(pid: int, proc: Path) -> Holder | None:
    def parts(name: str) -> tuple[str, ...]:
        text = (proc / str(pid) / name).read_bytes().decode("utf-8", "replace")
        return tuple(text.rstrip("\0").split("\0"))

    try:
        # The name, in brackets, may hold spaces. The start time is field 22, the 20th after it.
        born = (proc / str(pid) / "stat").read_text(encoding="utf-8", errors="replace")
        settings = dict(s.split("=", 1) for s in parts("environ") if s.split("=", 1)[0] in SHOWN)
        return Holder(pid, parts("cmdline"), born.rpartition(")")[2].split()[19], settings,
                      f"/{NAME}.service" in "".join(parts("cgroup")))
    except (OSError, IndexError):
        return None


def holder(port: int, proc: Path = Path("/proc")) -> Holder | None:
    """Who listens on this port. None when that cannot be told: not Linux, another user's process,
    or more than one."""
    inodes = set()
    for table in ("tcp", "tcp6"):
        try:
            rows = (proc / "net" / table).read_text(encoding="ascii").splitlines()[1:]
        except OSError:
            continue
        for row in rows:
            f = row.split()
            if len(f) > 9 and f[3] == "0A" and int(f[1].rpartition(":")[2], 16) == port:
                inodes.add(f"socket:[{f[9]}]")
    found = []
    for d in proc.iterdir() if inodes else ():
        if d.name.isdigit():
            try:
                if any(os.readlink(fd) in inodes for fd in (d / "fd").iterdir()):
                    found.append(int(d.name))
            except OSError:  # it ended, or it is another user's
                continue
    return _process(found[0], proc) if len(found) == 1 else None


def stop_holder(h: Holder, port: int, seconds: float = 20, proc: Path = Path("/proc")) -> bool:
    """Ask that process, and no other, to end, as Ctrl-C would. True once the port is free."""
    if _process(h.pid, proc) != h:  # the number belongs to another process by now
        return port_free(port)
    try:
        os.kill(h.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    except OSError:
        return False
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if port_free(port):
            return True
        time.sleep(0.5)
    return False


def wait_healthy(port: int, alive: Callable[[], bool], seconds: float = 90) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end and alive():
        if healthy(port):
            return True
        time.sleep(0.5)
    return False


class Child:
    """The miner as a child of this process. Its log goes to a file of at most 2 x 1 MB, and to
    the screen while `on_line` is set."""

    def __init__(self, settings: Mapping[str, str], log_file: Path, cwd: Path) -> None:
        self.port = int(settings["LEDGERLINE_PORT"])
        self.tail: collections.deque[str] = collections.deque(maxlen=40)
        self.on_line: Callable[[str], None] | None = None
        log_file.parent.mkdir(parents=True, exist_ok=True)
        self._log = logging.handlers.RotatingFileHandler(log_file, maxBytes=1_000_000,
                                                         backupCount=1, encoding="utf-8")
        self._p = subprocess.Popen(miner_argv(), env={**clean_env(os.environ), **settings},
                                   cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                   errors="replace")
        self._t = threading.Thread(target=self._pump, daemon=True)
        self._t.start()

    def _pump(self) -> None:
        for line in self._p.stdout:
            line = line.rstrip("\n")
            self.tail.append(line)
            self._log.emit(logging.makeLogRecord({"msg": "%s", "args": (line,)}))
            if self.on_line:
                self.on_line(line)

    @property
    def pid(self) -> int:
        return self._p.pid

    def alive(self) -> bool:
        return self._p.poll() is None

    def wait(self) -> int:
        return self._p.wait()

    def stop(self) -> None:
        if self.alive():
            self._p.terminate()
            try:
                self._p.wait(10)
            except subprocess.TimeoutExpired:
                self._p.kill()
                self._p.wait()
        self._t.join(5)
        self._log.close()


# --- systemd ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Systemd:
    user: bool  # a user service (no root); False: a system service, when we run as root
    dir: Path
    run: Run = subprocess.run

    @property
    def flag(self) -> list[str]:
        return ["--user"] if self.user else []

    @property
    def unit(self) -> Path:
        return self.dir / f"{NAME}.service"

    def ctl(self, *args: str) -> subprocess.CompletedProcess:
        return self.run(["systemctl", *self.flag, *args], capture_output=True, text=True,
                        check=False, timeout=60)

    def active(self) -> bool:
        return self.ctl("is-active", NAME).stdout.strip() == "active"

    def command(self, *args: str) -> str:
        return " ".join(["systemctl", *self.flag, *args])

    def journal(self, *args: str) -> str:
        return " ".join(["journalctl", *self.flag, "-u", NAME, *args])

    def log_lines(self, since: str = "-24h") -> list[str]:
        for select in ([*self.flag, "-u", NAME], ["--user-unit", NAME]):
            r = self.run(["journalctl", *select, "-o", "cat", "--no-pager", "-n", "5000",
                          f"--since={since}"], capture_output=True, text=True, check=False,
                         timeout=60)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.splitlines()
        return []


def has_systemd() -> bool:
    """systemd runs this machine, whether or not this login can use it."""
    return Path("/run/systemd/system").is_dir()


def find_systemd(*, run: Run = subprocess.run, home: Path | None = None,
                 root: bool | None = None, booted: Path = Path("/run/systemd/system"),
                 which: Callable[[str], str | None] = shutil.which) -> Systemd | None:
    """The systemd this user can add a service to, or None (macOS, containers, no user session)."""
    if not booted.is_dir() or not which("systemctl"):
        return None
    if root if root is not None else (hasattr(os, "geteuid") and os.geteuid() == 0):
        return Systemd(False, Path("/etc/systemd/system"), run)
    s = Systemd(True, (home or Path.home()) / ".config" / "systemd" / "user", run)
    try:
        return s if s.ctl("show-environment").returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def _quoted(path: str | Path) -> str:
    text = str(path)
    if '"' in text or "\\" in text or "\n" in text:
        raise ValueError(f"a path with a quote or a backslash cannot go into a service: {text}")
    return '"' + text.replace("%", "%%") + '"'


def unit_text(s: Systemd, root: Path, env_file: Path) -> str:
    argv = miner_argv()
    who = "" if s.user else "User=root\n"
    return f"""# Written by `ledgerline start`. Changes here are replaced on its next run.
[Unit]
Description=Ledgerline miner (testnet netuid 697)
StartLimitIntervalSec=0

[Service]
{who}WorkingDirectory={str(root).replace("%", "%%")}
EnvironmentFile={str(env_file).replace("%", "%%")}
ExecStart={" ".join([_quoted(argv[0]), *argv[1:]])}
Restart=always
RestartSec=10
RestartPreventExitStatus=2
NoNewPrivileges=yes

[Install]
WantedBy={"default.target" if s.user else "multi-user.target"}
"""


def folder_of(unit: Path) -> Path | None:
    """The clone that a service we wrote runs from."""
    try:
        m = re.search(r"^WorkingDirectory=(.+)$", unit.read_text(encoding="utf-8"), re.MULTILINE)
    except OSError:
        return None
    return Path(m[1].replace("%%", "%")) if m else None


def lingers(run: Run = subprocess.run) -> bool:
    """Whether this user's services go on after logout and start at boot."""
    r = run(["loginctl", "show-user", getpass.getuser(), "-p", "Linger"], capture_output=True,
            text=True, check=False, timeout=30)
    return r.stdout.strip() == "Linger=yes"


ANSWERED = re.compile(r" INFO answered ")
REFUSED = re.compile(r" WARNING (refused a request|no answer in time)| ERROR backend \S+ failed")


def last_answers(lines: list[str]) -> tuple[int, int, str]:
    """(answered, not answered, the newest such line) in a miner's log."""
    hits = [s for s in lines if ANSWERED.search(s) or REFUSED.search(s)]
    good = sum(bool(ANSWERED.search(s)) for s in hits)
    return good, len(hits) - good, hits[-1] if hits else ""
