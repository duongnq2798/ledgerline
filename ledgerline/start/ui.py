"""Questions and answers. Nothing here prints a secret it was told about."""

from __future__ import annotations

import getpass
import sys
from collections.abc import Callable
from dataclasses import dataclass, field

DONE, FAILED, WAITING, INTERRUPTED = 0, 1, 4, 130  # exit codes; 2 is a config error


class Stop(Exception):
    """End this run with a sentence for the user. `code` WAITING: the user has something to do
    first, and the same command then goes on from here."""

    def __init__(self, message: str, code: int = WAITING) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class Ui:
    interactive: bool = True
    read: Callable[[str], str] = input
    read_hidden: Callable[[str], str] = getpass.getpass
    write: Callable[[str], None] = field(default=lambda s: print(s, flush=True))
    _secrets: set[str] = field(default_factory=set, repr=False)

    def hide(self, secret: str) -> None:
        """Never print this text from now on (a backstop: no message should hold it)."""
        if len(secret) >= 6:
            self._secrets.add(secret)

    def clean(self, text: str) -> str:
        for s in self._secrets:
            text = text.replace(s, "***")
        return text

    def say(self, text: str = "") -> None:
        self.write(self.clean(text))

    def step(self, title: str) -> None:
        self.say(f"\n== {title}")

    def ask(self, question: str, default: str = "", *, otherwise: str = "",
            code: int = FAILED) -> str:
        """A line from the user. Without a terminal the default stands; when there is none, stop
        and say `otherwise`: how to give the answer without a terminal."""
        if not self.interactive:
            if default:
                return default
            raise Stop(otherwise or f"this needs an answer: {question}", code)
        hint = f" [{default}]" if default else ""
        return self.read(f"   {question}{hint}: ").strip() or default

    def ask_hidden(self, question: str, *, otherwise: str) -> str:
        if not self.interactive:
            raise Stop(otherwise, FAILED)
        value = self.read_hidden(f"   {question}: ").strip()
        self.hide(value)
        return value

    def yes(self, question: str, default: bool = True) -> bool:
        """y or n. Enter, or no terminal, gives the default."""
        if not self.interactive:
            return default
        while True:
            a = self.read(f"   {question} [{'Y/n' if default else 'y/N'}]: ").strip().lower()
            if a in ("", "y", "yes", "n", "no"):
                return default if a == "" else a[0] == "y"


def has_terminal() -> bool:
    return sys.stdin is not None and sys.stdin.isatty()
