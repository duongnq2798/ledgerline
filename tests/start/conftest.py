"""A machine, a chain and a person for `ledgerline start`, all of them fake."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import httpx
import pytest

from ledgerline.start import flow, models, reach, service
from ledgerline.start.ui import Ui
from ledgerline.validator.chain import Neuron, Snapshot

ROOT = Path(__file__).resolve().parents[2]
COLD, HOT = "5" + "C" * 47, "5" + "H" * 47
KEY = "sk-or-v1-0123456789abcdef"
IP = "8.8.4.4"
OPEN = reach.Reach(True, IP)


def ok(argv, out="", code=0):
    return subprocess.CompletedProcess(argv, code, out, "")


def make_wallet(path: Path, name="ll-miner", hotkey="default", cold=COLD, hot=HOT, locked=False):
    d = path / name / "hotkeys"
    d.mkdir(parents=True, exist_ok=True)
    (path / name / "coldkeypub.txt").write_text(json.dumps({"ss58Address": cold}))
    (d / hotkey).write_text("$NACL..." if locked else '{"secretPhrase": "never read this"}')
    (d / f"{hotkey}pub.txt").write_text(json.dumps({"ss58Address": hot}))


class Person:
    """Answers questions in order. `heard` holds everything that was printed or asked."""

    def __init__(self, *answers: str) -> None:
        self.answers, self.heard = list(answers), []

    def reply(self, prompt: str) -> str:
        self.heard.append(prompt)
        assert self.answers, f"nobody expected this question: {prompt}"
        a = self.answers.pop(0)
        if a == "^C":
            raise KeyboardInterrupt
        return a

    @property
    def text(self) -> str:
        return "\n".join(self.heard)


class Chain:
    def __init__(self, balance=10_000_000, burn=500_000) -> None:
        self.balance, self.burn, self.rows, self.closed = balance, burn, {}, 0

    def snapshot(self):
        return Snapshot(1, 360, tuple(self.rows.values()))

    def balance_rao(self, address):
        assert address == COLD
        return self.balance

    def burn_rao(self):
        return self.burn

    def close(self):
        self.closed += 1

    def add(self, axon=None):
        self.rows[HOT] = Neuron(17, HOT, COLD, axon, False, 0.0)


class Machine:
    """Stands in for subprocess.run: btcli, systemctl, loginctl, sudo, playwright."""

    def __init__(self, tmp: Path, chain: Chain) -> None:
        self.wallets, self.chain = tmp / "home" / ".bittensor" / "wallets", chain
        self.ran: list[list[str]] = []
        self.active, self.linger, self.btcli_works = False, True, True
        self.old: service.Holder | None = None  # a miner that the command did not start
        self.stopped: list[int] = []

    def __call__(self, argv, **kw):
        argv = [Path(argv[0]).stem, *argv[1:]]
        self.ran.append(argv)
        if argv[0] == "btcli":
            assert not {"capture_output", "stdin", "stdout", "stderr", "input"} & set(kw), \
                "btcli must have the terminal to itself"
            if not self.btcli_works:
                return ok(argv, code=1)
            if "create" in argv:
                make_wallet(self.wallets)
            elif "register" in argv:
                self.chain.add()
                self.chain.balance -= self.chain.burn
            elif "serve-axon" in argv:
                at = lambda flag: argv[argv.index(flag) + 1]
                self.chain.add(f"{at('--ip')}:{at('--port')}")
        elif argv[0] == "systemctl":
            if "is-active" in argv:
                return ok(argv, "active\n" if self.active else "inactive\n")
            if "restart" in argv:
                self.active = True
            if "stop" in argv:
                self.active = False
        elif argv[0] == "loginctl" and "show-user" in argv:
            return ok(argv, f"Linger={'yes' if self.linger else 'no'}\n")
        return ok(argv)

    def count(self, *words: str) -> int:
        return sum(all(w in argv for w in words) for argv in self.ran)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """`world(*answers, **options)` builds a Start in a fresh clone. Runs share the machine."""
    clone = tmp_path / "ledgerline"
    clone.mkdir()
    shutil.copytree(ROOT / "site" / "public" / "specimen", clone / "site/public/specimen")
    for d in ("samples", "miner-desk"):
        shutil.copytree(ROOT / "site" / "public" / d, clone / "site/public" / d)
    chain = Chain()
    machine = Machine(tmp_path, chain)
    calls = {"model": [], "score": 0, "look": []}
    shelf = {"data": [
        {"id": m, "architecture": {"input_modalities": ["text", "image"],
                                   "output_modalities": ["text"]},
         "pricing": {"prompt": "0.0000001", "completion": "0.0000005"},
         "supported_parameters": ["response_format", "reasoning_effort"]}
        for m in (*models.SUGGESTED, "anthropic/claude-haiku-5.5")]}

    def web(request):
        if request.url == models.CATALOG_URL:
            assert "authorization" not in request.headers
            return httpx.Response(200, json=shelf)
        return httpx.Response(404)

    def call_model(env, page):
        calls["model"].append(dict(env))
        return models.Tried(True, 2.0, 0.95, status=200, tokens=(2000, 1000))

    def stop_holder(old, port):
        assert old == machine.old
        machine.stopped.append(old.pid)
        machine.old = None
        return True

    # the service, once systemd says it is active, answers on its port
    monkeypatch.setattr(service, "miner_argv", lambda: ["/x/bin/python", "-m", "ledgerline.cli"])
    monkeypatch.setattr(service, "healthy", lambda port: machine.active or bool(machine.old))
    monkeypatch.setattr(service, "port_free",
                        lambda port, host="": not (machine.active or machine.old))
    monkeypatch.setattr(service, "holder", lambda port: machine.old)
    monkeypatch.setattr(service, "stop_holder", stop_holder)
    monkeypatch.setattr(service.time, "sleep", lambda s: None)
    monkeypatch.setattr(reach, "is_wsl", lambda: False)
    monkeypatch.setattr(reach, "firewall_commands", lambda port, **kw: [])

    def make(*answers, environ=None, interactive=True, looks=(OPEN,), means=(0.9,),
             systemd=True, **options):
        person = Person(*answers)
        looks, means = list(looks), list(means)
        s = flow.Start(
            clone, Ui(interactive, person.reply, person.reply, person.heard.append),
            flow.Options(**options), environ or {}, tmp_path / "home",
            httpx.Client(transport=httpx.MockTransport(web)), machine,
            look=lambda port: calls["look"].append(port) or (
                looks.pop(0) if len(looks) > 1 else looks[0]),
            open_chain=lambda: chain, call_model=call_model, local_ports=(), sleep=lambda s: None,
            systemd=lambda: service.Systemd(True, tmp_path / "units", machine) if systemd else None)

        def score_once():
            calls["score"] += 1
            mean = means.pop(0) if len(means) > 1 else means[0]
            s.remember(env_stamp=s.env_stamp(), scored={"mean": mean, "pages": 8, "on": "today"})
            return mean

        s.score_once = score_once
        s.person, s.machine, s.chain, s.calls = person, machine, chain, calls
        return s

    make.machine, make.chain, make.calls, make.clone = machine, chain, calls, clone
    return make
