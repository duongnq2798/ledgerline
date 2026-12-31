"""The wallet and the two transactions. Keys are made, unlocked and used by btcli, which has the
terminal to itself: no mnemonic and no password passes through this program."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..config import SS58, ConfigError

NETWORK, NETUID = "test", 697
Run = Callable[..., subprocess.CompletedProcess]
_NAME = re.compile(r"[A-Za-z0-9_.-]{1,64}")


@dataclass(frozen=True)
class WalletFiles:
    """One wallet on disk. Only the public files are read here."""

    path: Path
    name: str
    hotkey: str

    def __post_init__(self) -> None:
        for v in (self.name, self.hotkey):
            if not _NAME.fullmatch(v) or v.startswith(("-", ".")):
                raise ConfigError(f"not a wallet name: {v!r}")

    @property
    def dir(self) -> Path:
        return self.path / self.name

    @property
    def hotkey_file(self) -> Path:
        return self.dir / "hotkeys" / self.hotkey

    def has_coldkey(self) -> bool:
        return (self.dir / "coldkeypub.txt").is_file()

    def has_hotkey(self) -> bool:
        return self.hotkey_file.is_file()

    def coldkey_ss58(self) -> str:
        return _public_ss58(self.dir / "coldkeypub.txt")

    def hotkey_ss58(self) -> str:
        pub = self.hotkey_file.with_name(f"{self.hotkey}pub.txt")
        if pub.is_file():
            return _public_ss58(pub)
        import bittensor as bt  # a wallet from an older btcli has no public hotkey file

        return bt.Wallet(self.name, self.hotkey, path=str(self.path)).hotkey.ss58_address

    def hotkey_locked(self) -> bool:
        """A hotkey with a password cannot start on its own (one byte is read, not the key)."""
        with self.hotkey_file.open("rb") as f:
            return f.read(1) != b"{"


def _public_ss58(path: Path) -> str:
    try:
        v = json.loads(path.read_text(encoding="utf-8"))["ss58Address"]
    except (OSError, ValueError, KeyError, TypeError):
        v = ""
    if not isinstance(v, str) or not SS58.match(v):
        raise ConfigError(f"{path} does not hold a public address")
    return v


def find_wallets(path: Path) -> list[WalletFiles]:
    """Every coldkey and hotkey pair under a wallet folder."""
    out = []
    for cold in sorted(path.glob("*/coldkeypub.txt")):
        for hot in sorted((cold.parent / "hotkeys").glob("*")):
            if hot.is_file() and not hot.name.endswith(("pub.txt", ".lock")):  # as the SDK does
                try:
                    out.append(WalletFiles(path, cold.parent.name, hot.name))
                except ConfigError:
                    continue
    return out


def btcli() -> str:
    return str(Path(sys.executable).with_name("btcli"))


def _who(w: WalletFiles) -> list[str]:
    return ["-w", w.name, "-H", w.hotkey, "--wallet-path", str(w.path)]


def create_argv(w: WalletFiles) -> list[str]:
    what = "new-hotkey" if w.has_coldkey() else "create"
    return [btcli(), "wallet", what, *_who(w)]


def register_argv(w: WalletFiles) -> list[str]:
    return [btcli(), "-n", NETWORK, "subnets", "register", "--netuid", str(NETUID), *_who(w), "-y"]


def serve_argv(w: WalletFiles, ip: str, port: int) -> list[str]:
    return [btcli(), "-n", NETWORK, "tx", "serve-axon", "--netuid", str(NETUID), "--ip", ip,
            "--port", str(port), *_who(w), "-y"]


def shown(argv: list[str]) -> str:
    """A btcli command as a person would type it, without this machine's paths."""
    out = ["btcli", *argv[1:]]
    if "--wallet-path" in out:
        i = out.index("--wallet-path")
        out = out[:i] + out[i + 2:]
    return " ".join(a for a in out if a != "-y")


def hand_over(argv: list[str], run: Run = subprocess.run) -> bool:
    """Give btcli the terminal. Its input and output are not piped, so nothing is seen here."""
    try:
        return run(argv, check=False).returncode == 0
    except OSError as e:
        raise ConfigError(f"btcli did not start ({type(e).__name__}): run the install command "
                          "again") from None


def open_chain():
    """Read-only testnet client: no wallet goes in, so it cannot sign anything."""
    from ..validator.chain import BittensorChain

    return BittensorChain(NETWORK, NETUID, None)
