"""miner.env: read what is there, change only the lines that must change, mode 600."""

from __future__ import annotations

import contextlib
import os
import re
import shlex
from collections.abc import Iterable, Mapping
from pathlib import Path

from ..config import ConfigError

_KEY = re.compile(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=")


def read(path: Path) -> dict[str, str]:
    """The settings, as `set -a; . miner.env` gives them for plain KEY='value' lines."""
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        m = _KEY.match(line)
        if not m:
            continue
        try:
            words = shlex.split(line, comments=True)
        except ValueError:
            raise ConfigError(f"{path} line {n} ({m.group(1)}) has an open quote") from None
        words = words[1:] if words and words[0] == "export" else words
        out[m.group(1)] = words[0].partition("=")[2] if words else ""
    return out


def check_value(key: str, value: str) -> str:
    """A value that bash and systemd both read back unchanged from single quotes."""
    if not value.isprintable() or "'" in value or "\\" in value:
        raise ConfigError(f"{key} holds a quote, a backslash or a control character")
    return value


def write(path: Path, changes: Mapping[str, str], remove: Iterable[str] = ()) -> bool:
    """Set `changes`, drop `remove`, keep every other line. Every setting of ours is left as a plain
    KEY='value' line: systemd takes `export` and a comment behind a value for a part of it, so a
    file that a shell reads well can start another miner there. The file is replaced in one move
    and is never readable by others, not even for a moment. False: nothing had to change."""
    now = read(path)
    gone = {k for k in remove if k in now and k not in changes}
    new = {k: v for k, v in now.items() if k.startswith("LEDGERLINE_") and k not in gone}
    new.update(changes)
    text = path.read_text(encoding="utf-8") if path.exists() else (
        "# Written by `ledgerline start`. It holds your model key: keep it private.\n")
    lines, left = [], {k: f"{k}='{check_value(k, v)}'" for k, v in new.items()}
    for line in text.splitlines():
        m = _KEY.match(line)
        key = m.group(1) if m else None
        if key in gone:
            continue
        if key in new:
            if key in left:
                lines.append(left.pop(key))
            continue  # a second line for the same key would win: drop it
        lines.append(line)
    lines += left.values()
    if path.exists() and lines == text.splitlines():
        with contextlib.suppress(OSError):
            path.chmod(0o600)
        return False
    tmp = path.with_name(path.name + ".new")
    tmp.unlink(missing_ok=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    tmp.replace(path)
    return True
