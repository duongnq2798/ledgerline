"""The steps of `ledgerline start`, in order. Each looks first at what is already done.

1 model -> 2 wallet -> 3 miner.env -> 4 local score -> 5 keep it running -> 6 port -> 7 register.
Steps 1 to 6 change only this machine. Step 7 is the only one that spends test TAO, asks for a
yes of its own, and is never reached while the port is closed.
"""

from __future__ import annotations

import datetime as dt
import getpass
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from .. import minercheck
from ..config import ConfigError, miner_settings, vlm_config, wallet_settings
from ..config import _url as checked_url
from ..validator.chain import ChainFailure
from . import envfile, models, pages, reach, rounds, service, wallets
from .ui import DONE, FAILED, WAITING, Stop, Ui

VALIDATOR = "5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV"
SITE = reach.SITE
FAUCET = "https://taoswap.org/testnet-faucet"
DOWNLOAD = f"curl -fsSL {SITE}/miner.sh"
ONE_LINE = f"{DOWNLOAD} | bash"
FEES_RAO = 2_000_000  # 0.002 test TAO kept for the fees of the two transactions
LOW_SCORE = 0.6  # under this, ask before going on: our two honest miners average 0.86 and 0.91
BASELINE = 0.28  # the OCR baseline's average at round 933, when the site cannot be read
BACK_AGAIN_S = 12  # how long we watch whether something starts a stopped miner again
VLM = "LEDGERLINE_VLM_"
BASE_URL = VLM + "BASE_URL"
KEY_CHARS = re.compile(r"[!-&(-\[\]-~]+")  # printable ASCII, without a space, a quote or a backslash
# Settings that belong to one model and must not outlive it.
MODEL_KEYS = tuple(VLM + k for k in ("PROVIDER", "BASE_URL", "MODEL", "API_KEY", "JSON_MODE",
                                     "REASONING_EFFORT", "EFFORT", "WORKSPACE_ID", "MAX_TOKENS"))
# What a person who scripts this may set in the environment instead of answering.
FROM_ENVIRONMENT = (*MODEL_KEYS, VLM + "UPRIGHT", VLM + "PROMPT_VARIANT", "LEDGERLINE_PORT",
                    "LEDGERLINE_WALLET_NAME", "LEDGERLINE_WALLET_HOTKEY",
                    "LEDGERLINE_WALLET_PATH", "LEDGERLINE_MAX_CONCURRENCY")
NO_KEY = ("no model is set: put LEDGERLINE_VLM_API_KEY in the environment (and for a provider "
          "whose key prefix is not known, LEDGERLINE_VLM_BASE_URL and LEDGERLINE_VLM_MODEL)")


@dataclass(frozen=True)
class Options:
    yes: bool = False
    register: bool = False
    check: bool = False  # score again
    check_only: bool = False  # stop after the local score
    new_model: bool = False
    sample_pages: bool = False


def tao(rao: int) -> str:
    return f"{rao / 1e9:.4f}"


@dataclass
class Start:
    root: Path  # the clone
    ui: Ui
    opts: Options = Options()
    environ: Mapping[str, str] = field(default_factory=lambda: os.environ)
    home: Path = field(default_factory=Path.home)
    http: httpx.Client = field(default_factory=lambda: httpx.Client(
        timeout=httpx.Timeout(20, connect=8), trust_env=False))
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run
    look: Callable[[int], reach.Reach] = reach.look
    open_chain: Callable[[], Any] = wallets.open_chain
    systemd: Callable[[], service.Systemd | None] = service.find_systemd
    call_model: Callable[..., models.Tried] = models.try_model
    local_ports: tuple[tuple[int, str], ...] = models.LOCAL_PORTS
    sleep: Callable[[float], None] = time.sleep

    def __post_init__(self) -> None:
        self.env_file = self.root / "miner.env"
        self.work = self.root / ".start"  # state and logs; git-ignored
        self.child: service.Child | None = None
        self.sd: service.Systemd | None = None
        self._shelf: dict[str, models.Listed] | None = None
        self.serving = False  # this run left the service running
        self.hand_made = False  # an older miner, not started by this command, keeps the port
        self.wallet: wallets.WalletFiles | None = None
        self.given = {k: v.strip() for k in FROM_ENVIRONMENT if (v := self.environ.get(k))}
        self.ui.hide(self.given.get(VLM + "API_KEY", ""))

    # --- files ---------------------------------------------------------------------------------

    def env(self) -> dict[str, str]:
        env = envfile.read(self.env_file)
        self.ui.hide(env.get(VLM + "API_KEY", ""))
        return env

    def state(self) -> dict[str, Any]:
        try:
            v = json.loads((self.work / "state.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return v if isinstance(v, dict) else {}

    def remember(self, **what: Any) -> None:
        self.work.mkdir(mode=0o700, exist_ok=True)
        tmp = self.work / "state.json.new"
        tmp.write_text(json.dumps({**self.state(), **what}, indent=1) + "\n", encoding="utf-8")
        tmp.replace(self.work / "state.json")

    def env_stamp(self) -> int:
        return self.env_file.stat().st_mtime_ns if self.env_file.exists() else 0

    def save_env(self, changes: Mapping[str, str], remove: tuple[str, ...] = ()) -> bool:
        """Write miner.env. What was tested stays tested unless a line of the model changed."""
        same_model = self.state().get("env_stamp") == self.env_stamp() and not any(
            k.startswith(VLM) for k in (*changes, *remove))
        changed = envfile.write(self.env_file, changes, remove)
        if changed:
            keep = {} if same_model else {"tested": None, "scored": None}
            self.remember(env_stamp=self.env_stamp(), **keep)
        return changed

    def knows(self, what: str) -> Any:
        """A result from an earlier run, unless miner.env was edited by hand since."""
        s = self.state()
        return s.get(what) if s.get("env_stamp") == self.env_stamp() else None

    def code(self) -> str:
        from ..cli import code_sha

        return code_sha(None)

    def shelf(self) -> dict[str, models.Listed]:
        """The public list of models, read once a run."""
        if self._shelf is None:
            self._shelf = models.catalog(self.http)
        return self._shelf

    # --- 1: the model --------------------------------------------------------------------------

    def step_model(self) -> None:
        self.ui.step("1. The model that reads the pages")
        env = self.env()
        given = {k: v for k, v in self.given.items() if k.startswith(VLM)}
        if not KEY_CHARS.fullmatch(given.get(VLM + "API_KEY", "x")):
            raise ConfigError(f"{VLM}API_KEY holds a space or another character that keys do not have")
        if any(env.get(k) != v for k, v in given.items()):
            env = models.merge({k: v for k, v in env.items() if k.startswith(VLM)}, given)
        elif env.get(VLM + "MODEL") and env.get(VLM + "API_KEY") and not self.opts.new_model:
            if self.knows("tested"):
                self.ui.say(f"   {env[VLM + 'MODEL']}, tested before.")
                return
        else:
            env = given
        block = {k: env[k] for k in env if k.startswith(VLM)}
        while True:
            if not (block.get(VLM + "MODEL") and block.get(VLM + "API_KEY") and (
                    block.get(VLM + "BASE_URL") or block.get(VLM + "PROVIDER") == "anthropic")):
                block = self.pick_model(block)
            got = self.test_model(block)
            if got.ok:
                return
            gone = got.status == 404  # asking for the same model again cannot help
            a = self.ui.ask("Enter: choose another model, k: another key, q: stop" if gone else
                            "Enter: try again, m: another model, k: another key, q: stop",
                            otherwise="the model test failed. Nothing was changed.").lower()
            if gone and a not in ("k", "q"):
                a = "m"
            if a == "q":
                raise Stop("Stopped at the model. Run the same command to go on.")
            if a == "m":
                block = {k: v for k, v in block.items()
                         if k in (VLM + "PROVIDER", VLM + "BASE_URL", VLM + "API_KEY")}
            elif a == "k":
                block = {}

    def pick_model(self, have: dict[str, str]) -> dict[str, str]:
        ui = self.ui
        key, base = have.get(VLM + "API_KEY", ""), have.get(VLM + "BASE_URL", "")
        if not key and not base and (local := self.pick_local()):
            return local
        if not key:
            ui.say("   Paste the API key of a vision model. It stays hidden, is kept only in "
                   "miner.env on")
            ui.say("   this machine and is sent only to its provider. No key yet? "
                   "https://openrouter.ai/keys")
            ui.say("   gives one key for many models.")
            while not key:
                key = ui.ask_hidden("API key (hidden while you paste)", otherwise=NO_KEY)
                if key and (len(key) < 8 or not KEY_CHARS.fullmatch(key)):
                    ui.say("   That is not a key: it is too short, or holds a space or another "
                           "character that keys do not have.")
                    key = ""
        envfile.check_value(VLM + "API_KEY", key)
        known = next((p for p in models.PROVIDERS if p.base_url and p.base_url == base), None)
        p = known or (models.provider_of(key) if not base else None) or self.pick_provider(
            base, have.get(VLM + "PROVIDER", ""))
        ui.say(f"   Provider: {p.name}. Reading its list of models ...")
        if p.base_url:
            checked_url({BASE_URL: p.base_url}, BASE_URL, https_only=True)  # before the key goes there
        shelf = self.shelf()
        try:
            offer = models.choices(self.http, p, key, shelf)
        except models.KeyRefused as e:
            if not ui.interactive:
                raise Stop(f"{e}. Nothing was changed.", FAILED) from None
            ui.say(f"   {e}. Paste it again.")
            return self.pick_model({})
        model = have.get(VLM + "MODEL") or self.pick_id(offer)
        if models.runs_like_ours(model):
            ui.say(f"   {models.WHY_NOT_OURS}")
            if ui.interactive and not ui.yes(f"Use {model} all the same?", default=False):
                return self.pick_model({VLM + "API_KEY": key, VLM + "PROVIDER": p.kind,
                                        **({VLM + "BASE_URL": p.base_url} if p.base_url else {})})
        extra = {k: v for k, v in have.items() if k not in MODEL_KEYS[:4]}
        return {VLM + "PROVIDER": p.kind, VLM + "MODEL": model, VLM + "API_KEY": key, **extra,
                **({VLM + "BASE_URL": p.base_url} if p.base_url else {})}

    def pick_local(self) -> dict[str, str] | None:
        for s in models.local_servers(self.http, self.local_ports):
            self.ui.say(f"   {s.name} runs on this machine ({s.base_url}): {', '.join(s.models[:5])}")
            if not self.ui.interactive or not self.ui.yes("Use it? It costs only your hardware."):
                continue
            model = s.models[0] if len(s.models) == 1 else self.ui.ask("Model", s.models[0])
            return {VLM + "PROVIDER": "openai", VLM + "BASE_URL": s.base_url,
                    VLM + "MODEL": model, VLM + "API_KEY": "local"}
        return None

    def pick_provider(self, base: str, kind: str) -> models.Provider:
        """For a key whose prefix many providers use: ask, never guess."""
        if base or kind == "anthropic":
            return models.Provider("other", base or "Anthropic (Claude)", kind or "openai", base)
        ps = models.PROVIDERS
        self.ui.say("   Many providers use keys that look like this one. Whose is it?")
        for i, p in enumerate(ps, 1):
            self.ui.say(f"     {i}  {p.name}")
        self.ui.say(f"     {len(ps) + 1}  another one with an OpenAI-compatible API "
                    "(DeepSeek, Together, Groq, ...)")
        while True:
            a = self.ui.ask("Number", otherwise=NO_KEY)
            if a.isascii() and a.isdigit() and 1 <= int(a) <= len(ps):
                return ps[int(a) - 1]
            if a == str(len(ps) + 1):
                base = self.ui.ask("Its base URL, such as https://api.example.com/v1").rstrip("/")
                try:
                    checked_url({BASE_URL: base}, BASE_URL, https_only=True)
                except ConfigError:
                    self.ui.say("   The key would go there, so it must start with https:// (http:// only "
                                "on this machine).")
                    continue
                return models.Provider("other", base, "openai", base)

    def pick_id(self, offer: list[models.Choice]) -> str:
        ui = self.ui
        if offer:
            ui.say("   Models that take images, from the provider's list just now:")
            for c in offer:
                cost = models.per_day(c.listed.page_cost()) if c.listed else "price not known"
                ui.say(f"     {c.model:<36} {cost}")
            ui.say("   The cost is an estimate for the 384 pages a day that rounds send.")
        else:
            ui.say("   We cannot tell which of its models take images: type the id of one that does.")
        ui.say("   Take a model that our own miners do not run. " + models.WHY_NOT_OURS)
        while True:
            m = ui.ask("Model (Enter for the first, or type an id)" if offer else "Model id",
                       offer[0].model if offer else "",
                       otherwise="no model could be offered: set LEDGERLINE_VLM_MODEL")
            if m:
                return envfile.check_value(VLM + "MODEL", m)

    def test_model(self, block: dict[str, str]) -> models.Tried:
        ui = self.ui
        vlm_config(block)  # a wrong setting is a sentence, not a failed call
        ui.say(f"   Testing {block[VLM + 'MODEL']} on one page ...")
        shelf = self.shelf() if "openrouter.ai" in block.get(VLM + "BASE_URL", "") \
            else {}
        listed = shelf.get(block[VLM + "MODEL"])
        block, got = models.settle(
            block, pages.sample_pages(self.root)[0], call=self.call_model,
            effort=bool(listed and "reasoning_effort" in listed.params),
            say=lambda s: ui.say("   " + s))
        if not got.ok:
            ui.say(f"   It did not work: {got.problem}")
            return got
        ui.say(f"   It read the page in {got.seconds:.1f} s and got {got.score:.0%} of it right.")
        if got.slow:
            ui.say("   That is slow: a round allows 20 seconds for each page.")
        cost = got.cost if got.cost else (
            listed.page_cost(got.tokens) if listed and got.tokens else None)
        if cost:
            ui.say(f"   That page cost ${cost:.5f}: {models.per_day(cost)} for 384 pages.")
        elif got.tokens and block.get(VLM + "API_KEY") != "local":
            ui.say(f"   It used {got.tokens[0]} tokens in and {got.tokens[1]} out. Rounds send 384 "
                   "pages a day: multiply by your provider's prices.")
        self.save_env(block, tuple(k for k in MODEL_KEYS if k not in block))
        self.remember(env_stamp=self.env_stamp(), tested=block[VLM + "MODEL"], scored=None)
        return got

    # --- 2: the wallet -------------------------------------------------------------------------

    def choose_wallet(self, ask: bool = True) -> wallets.WalletFiles:
        env = {**self.env(), **self.given}
        path = Path(env.get("LEDGERLINE_WALLET_PATH") or self.home / ".bittensor" / "wallets")
        path = Path(os.path.abspath(path.expanduser()))
        name, hotkey = env.get("LEDGERLINE_WALLET_NAME"), env.get("LEDGERLINE_WALLET_HOTKEY")
        if name or hotkey:
            return wallets.WalletFiles(path, name or "ll-miner", hotkey or "default")
        ours = wallets.WalletFiles(path, "ll-miner", "default")
        found = wallets.find_wallets(path)
        if ours.has_hotkey() or not found or not ask:
            return ours
        self.ui.say("   Wallets on this machine:")
        for i, w in enumerate(found, 1):
            self.ui.say(f"     {i}  {w.name} / {w.hotkey}")
        self.ui.say(f"     {len(found) + 1}  make a new one for this miner (ll-miner)")
        while True:
            a = self.ui.ask("Number", otherwise="more than one wallet could be meant: set "
                            "LEDGERLINE_WALLET_NAME and LEDGERLINE_WALLET_HOTKEY")
            if a.isascii() and a.isdigit() and 1 <= int(a) <= len(found) + 1:
                return [*found, ours][int(a) - 1]

    def step_wallet(self) -> None:
        self.ui.step("2. The wallet")
        w = self.choose_wallet()
        if not w.has_hotkey():
            argv = wallets.create_argv(w)
            if not self.ui.interactive:
                raise Stop(f"there is no wallet {w.name} / {w.hotkey} in {w.path}. Making one needs "
                           f"a terminal: {' '.join(argv)}")
            self.ui.say(f"   No wallet {w.name} / {w.hotkey} yet. Bittensor's own tool, btcli, now "
                        "makes it here in this")
            self.ui.say("   terminal. It has two keys: the coldkey holds your test TAO, the hotkey "
                        "signs your miner's")
            self.ui.say("   answers. " + ("btcli" if w.has_coldkey() else "Choose a password for the "
                        "coldkey: you need it again to register. btcli")
                        + " also shows secret")
            self.ui.say("   words: write them down on paper. Nobody from Ledgerline will ever ask for "
                        "them. This program")
            self.ui.say("   does not see them.")
            self.ui.say(f"   {wallets.shown(argv)}\n")
            if not wallets.hand_over(argv, self.run) or not w.has_hotkey():
                raise Stop("btcli did not make the wallet. Run the same command to try again.")
            self.ui.say("")
        if w.hotkey_locked():
            raise Stop(f"the hotkey {w.name} / {w.hotkey} has a password, so the miner cannot start "
                       "by itself. Use a hotkey without one (the coldkey keeps its password).")
        self.wallet = w
        self.ui.say(f"   {w.name} / {w.hotkey}, hotkey {w.hotkey_ss58()}")

    # --- 3: miner.env --------------------------------------------------------------------------

    def step_env(self) -> None:
        self.ui.step("3. The settings")
        env, w = self.env(), self.wallet
        port = self.given.get("LEDGERLINE_PORT") or env.get("LEDGERLINE_PORT")
        if not port:
            port = next((str(p) for p in range(8091, 8111) if service.port_free(p)), "8091")
        if not (port.isascii() and port.isdigit() and 1024 <= int(port) <= 65535):
            raise ConfigError("LEDGERLINE_PORT must be in 1024..65535")
        if env.get("LEDGERLINE_ALLOWLIST", VALIDATOR) != VALIDATOR:
            self.ui.say("   The allowlist held more than the validator. Only the validator stays.")
        rest = {k: v for k, v in self.given.items() if not k.startswith(VLM)}
        changed = self.save_env({
            **rest, "LEDGERLINE_WALLET_NAME": w.name, "LEDGERLINE_WALLET_HOTKEY": w.hotkey,
            "LEDGERLINE_WALLET_PATH": w.path.as_posix(), "LEDGERLINE_PORT": port,
            "LEDGERLINE_ALLOWLIST": VALIDATOR})
        env = self.env()
        miner_settings(env, "vlm"), vlm_config(env)  # what the miner reads when it starts
        self.port = int(port)
        self.ui.say(f"   {self.env_file} {'written' if changed else 'is up to date'}: port {port}, "
                    "only the validator is let in.")

    # --- 4: the local score --------------------------------------------------------------------

    def step_score(self) -> None:
        self.ui.step("4. A test round on this machine")
        old = self.knows("scored")
        if old and not self.opts.check:
            self.ui.say(f"   Scored before: {old['mean']:.3f} over {old['pages']} pages on "
                        f"{old['on']}. To score again:")
            self.ui.say(f"   {Path(sys.executable).with_name('ledgerline')} start --check")
            if self.ui.interactive:
                return
        while True:
            mean = old["mean"] if old and not self.opts.check else self.score_once()
            if mean > LOW_SCORE:
                return
            worthless = mean <= BASELINE + 0.02
            self.ui.say("   A round would pay nothing for that." if worthless else
                        "   That is low: another model may read better.")
            if not self.ui.interactive:
                if worthless and not self.opts.check_only:
                    raise Stop("nothing was registered: a miner at or under the baseline earns "
                               "nothing. Try another model.")
                return
            a = self.ui.ask("Enter: go on with it, m: another model, r: run it again, q: stop").lower()
            if a == "q":
                raise Stop("Stopped after the test. Run the same command to go on.")
            if a == "m":
                self.opts = Options(**{**self.opts.__dict__, "new_model": True})
                self.given = {k: v for k, v in self.given.items() if k not in MODEL_KEYS}
                self.step_model()
                self.opts = Options(**{**self.opts.__dict__, "new_model": False})
            elif a != "r":
                return

    def draw_pages(self, seed: bytes) -> list[Any]:
        ui = self.ui
        if self.opts.sample_pages:
            return pages.sample_pages(self.root)
        for attempt in (1, 2):
            try:
                ui.say("   Getting the test pages ready. This can take a minute ...")
                return pages.fresh_pages(seed)
            except pages.NoBrowser as e:
                if e.missing and not self.opts.check:
                    break  # a first score needs no download and no question
                if e.missing and attempt == 1:
                    ui.say("   New pages are drawn with Chromium: a download of about 100 MB into "
                           "your user cache.")
                    if ui.yes("Download it? (n: use the sample pages in the repository instead)"):
                        pages.get_chromium(self.run)
                        continue
                else:
                    ui.say(f"   {e}, so this uses sample pages instead.")
                    if not e.missing and sys.platform == "linux":
                        ui.say("   To draw new pages, install them as root: "
                               f"sudo {sys.executable} -m playwright install-deps chromium")
                break
        got = pages.sample_pages(self.root)
        ui.say(f"   {len(got)} sample pages from old rounds. Rounds now also send receipts with a "
               "service charge.")
        if not self.opts.check:
            ui.say("   To draw new pages later: "
                   f"{Path(sys.executable).with_name('ledgerline')} start --check")
        return got

    def score_once(self) -> float:
        from ..cli import _wallet
        from ..config import wallet_settings
        from ..protocol.auth import BtRequestSigner

        ui, env, seed = self.ui, self.env(), minercheck.new_seed()
        docs = self.draw_pages(seed)
        hotkey = self.wallet.hotkey_ss58()
        # A second miner, on a free port that only this machine reaches. It lets this wallet's
        # hotkey in, so miner.env never has to, and a running miner is not disturbed.
        port = service.any_free_port()
        trial = service.Child({**env, "LEDGERLINE_HOST": "127.0.0.1", "LEDGERLINE_PORT": str(port),
                               "LEDGERLINE_ALLOWLIST": f"{VALIDATOR},{hotkey}"},
                              self.work / "test.log", self.root)
        try:
            ui.say("   Starting the miner for the test ...")
            if not service.wait_healthy(port, trial.alive):
                self.show_tail(list(trial.tail))
                raise Stop("the miner did not start: the lines above say why.", FAILED)
            ui.say(f"   Asking it to read {len(docs)} pages, signed and timed as in a round: at most "
                   f"{len(docs) * 10} seconds ...")
            signer = BtRequestSigner(_wallet(wallet_settings(env)))
            js = minercheck.check_miner(f"http://127.0.0.1:{port}", hotkey, docs, seed, signer)
        finally:
            trial.stop()
        ui.say("")
        for line in minercheck.report(docs, js, seed).splitlines()[2:]:  # without the seed
            ui.say("   " + line)
        if any(j.reason for j in js):
            self.show_tail([s for s in trial.tail if " ERROR " in s or " WARNING " in s
                            or "Error: " in s][-4:])
        mean = minercheck.mean_score(js)
        if not any(j.valid for j in js):
            if not ui.interactive:
                raise Stop("no page got a valid answer: the lines above say why.", FAILED)
            return 0.0
        ui.say("")
        ui.say(f"   Your mean is {mean:.3f}. A round pays for what is above our OCR baseline, which "
               f"averages {self.baseline():.2f}.")
        ui.say("   Pages differ from round to round, and so will the score.")
        self.remember(env_stamp=self.env_stamp(), scored={
            "mean": round(mean, 4), "pages": len(js), "on": dt.date.today().isoformat()})
        return mean

    def baseline(self) -> float:
        try:
            return rounds.baseline_skill(self.newest()) or BASELINE
        except rounds.FetchError:
            return BASELINE

    def newest(self) -> dict[str, Any]:
        return rounds.fetch_log(self.http)

    def show_tail(self, lines: list[str]) -> None:
        for line in lines:
            self.ui.say(f"   | {line[:300]}")

    # --- 5: keep it running --------------------------------------------------------------------

    def step_service(self) -> None:
        self.ui.step("5. Keep it running")
        self.sd = self.systemd()
        if self.sd is None:
            return self.run_here()
        sd, ui = self.sd, self.ui
        text = service.unit_text(sd, self.root, self.env_file)
        other = service.folder_of(sd.unit)
        if other and other != self.root and other.is_dir():
            raise Stop(f"the service {service.NAME} runs the miner in {other}, and one machine has one such "
                       "service. Nothing was changed there. Set that miner up again from its own folder, "
                       f"or first remove its service: {sd.command('disable', '--now', service.NAME)}; "
                       f"rm {shlex.quote(str(sd.unit))}")
        active = sd.active()
        if service.healthy(self.port) and not self.is_service(sd, self.port):
            if not self.replace_old():
                return
            active = False
        if not active and service.healthy(self.port):
            raise self.other_login()
        if not active and not service.port_free(self.port):
            raise self.port_taken()
        now = {"code": self.code(), "env": self.env_stamp()}
        same = sd.unit.exists() and sd.unit.read_text(encoding="utf-8") == text
        started = not (active and same and self.state().get("service") == now)
        if not started:
            ui.say("   The service is running this code and these settings. Nothing to change.")
        else:
            ui.say(f"   {'Restarting' if active else 'Starting'} it as a systemd service: {sd.unit}")
            sd.unit.parent.mkdir(parents=True, exist_ok=True)
            sd.unit.write_text(text, encoding="utf-8")
            for args in (("daemon-reload",), ("enable", service.NAME), ("restart", service.NAME)):
                r = sd.ctl(*args)
                if r.returncode != 0:
                    raise Stop(f"{sd.command(*args)} failed: {(r.stderr or '').strip()[:300]}",
                               FAILED)
            if not service.wait_healthy(self.port, sd.active):
                self.show_tail(sd.log_lines("-5min")[-8:])
                raise Stop("the service did not start: the lines above say why.", FAILED)
            if (now_on := service.holder(self.port)) and not now_on.service:
                raise self.back_again()
            self.remember(service=now)
        self.serving = True
        stays = not sd.user or service.lingers(self.run) or self.linger()
        if started:
            ui.say("   It runs, and starts again after a crash or a reboot." if stays else
                   "   It runs, and starts again after a crash.")
        if reach.is_wsl():
            ui.say("   WSL2 stops when Windows shuts it down, and the miner stops with it.")

    def linger(self) -> bool:
        """Let this user's services run without a login. True when they do."""
        user = getpass.getuser()
        self.run(["loginctl", "--no-ask-password", "enable-linger", user], capture_output=True,
                 check=False)
        if service.lingers(self.run):
            return True
        argv = ["sudo", "loginctl", "enable-linger", user]
        self.ui.say("   Your system runs your services only while you are logged in. One command, as "
                    f"root, changes that for you: {' '.join(argv)}")
        if self.ui.yes("Run it now? (sudo may ask for your password)", default=False):
            self.run(argv, check=False)
        if service.lingers(self.run):
            return True
        self.ui.say("   Until you run it, the miner stops when you log out.")
        return False

    def is_service(self, sd: service.Systemd | None, port: int) -> bool:
        """What answers on this port is the service, of this login or another. Active is not enough:
        a service that cannot have its port is active for some seconds of every try."""
        h = service.holder(port)
        return h.service if h else bool(sd and sd.active())

    def replace_old(self) -> bool:
        """A miner that this command did not start answers on our port. True once it is stopped,
        after a yes from a person: without a terminal nothing is stopped. False: it stays, and the
        run may go on with it. Stops the run when its answers would not be this miner's."""
        ui, port, old = self.ui, self.port, service.holder(self.port)
        ui.say(f"   An older miner already answers on port {port}. This command did not start it. It "
               "keeps the code and")
        ui.say("   settings that it was started with, so what you set up above does not reach it.")
        if old and old.miner:
            wallet, model = self.show_old(old)
            how = "as a service" if self.sd else "in this terminal"
            if ui.interactive and ui.yes(f"Stop it, and run the miner from here instead, {how}?",
                                         default=wallet and self.sd is not None):
                self.stop_old(old)
                return True
            ui.say("   It was left alone. To replace it: stop it with  "
                   f"kill {old.pid}  and run the same command again.")
            if not (wallet and model):
                raise Stop(f"the validator would get that miner's answers from port {port}, not the ones "
                           "of the miner that you set up here. Nothing was registered or published.")
        else:
            ui.say("   It was left alone. To replace it: stop it where you started it, and run the "
                   "same command again.")
        self.hand_made = True
        return False

    def like_ours(self, old: service.Holder) -> tuple[bool, bool]:
        """Whether it was started with the wallet and with the model that miner.env names now."""
        env, then = self.env(), old.settings

        def place(settings: Mapping[str, str], home: str) -> tuple[str, str, str]:
            w = wallet_settings(settings)
            path = home + w.path[1:] if w.path.startswith("~/") else w.path
            return w.name, w.hotkey, os.path.normpath(path)

        try:
            wallet = place(then, then.get("HOME", "~")) == place(env, str(self.home))
        except ConfigError:  # it does not say which hotkey it has
            wallet = False
        return wallet, then.get(VLM + "MODEL") == env.get(VLM + "MODEL")

    def show_old(self, old: service.Holder) -> tuple[bool, bool]:
        ui, then = self.ui, old.settings
        wallet, model = self.like_ours(old)
        ui.say(f"   Process {old.pid}: {old.command[:200]}")
        if not model:
            ui.say(f"   Its model is {then.get(VLM + 'MODEL', 'not known')}. You chose "
                   f"{self.env().get(VLM + 'MODEL')}.")
        if not wallet:
            named = [then[k] for k in ("LEDGERLINE_WALLET_NAME", "LEDGERLINE_WALLET_HOTKEY",
                                       "LEDGERLINE_WALLET_PATH") if then.get(k)]
            ui.say(f"   It may answer for another wallet: {' / '.join(named) or 'not known'}. If you "
                   "want to keep both miners,")
            ui.say(f"   say no here, and give this one its own port: LEDGERLINE_PORT in {self.env_file}.")
        return wallet, model

    def other_login(self) -> Stop:
        return Stop(f"the service {service.NAME} already runs a miner on port {self.port}, and this login "
                    "does not manage that service. Log in with ssh as the user who set it up (after su or "
                    "sudo it is not the same), and run the same command there.")

    def back_again(self) -> Stop:
        return Stop(f"the old miner is back on port {self.port}: something on this machine starts it "
                    "again, such as a service, a loop in a script or tmux. Stop that, then run the "
                    "same command.")

    def stop_old(self, old: service.Holder) -> None:
        ui, port = self.ui, self.port
        ui.say("   Stopping it ...")
        if self.sd:  # ours may be trying for the same port
            self.sd.ctl("stop", service.NAME)
        if not service.stop_holder(old, port):
            raise Stop(f"process {old.pid} still holds port {port}. Stop it yourself, then run the "
                       "same command.")
        for _ in range(BACK_AGAIN_S):  # a service or a loop of the user's may start it again
            if not service.port_free(port):
                raise self.back_again()
            self.sleep(1)
        ui.say("   It is stopped. If a script or a crontab line of yours starts it at boot, remove "
               "that line.")

    def port_taken(self) -> Stop:
        return Stop(f"another program uses port {self.port}. Stop it, or choose a port: put "
                    f"LEDGERLINE_PORT='8095' in {self.env_file}, and run the same command.")

    def run_here(self) -> None:
        if service.healthy(self.port):
            if self.is_service(None, self.port):
                raise self.other_login()
            if not self.replace_old():
                return
        if not service.port_free(self.port):
            raise self.port_taken()
        self.ui.say("   Starting the miner ...")
        self.child = service.Child(self.env(), self.work / "miner.log", self.root)
        if not service.wait_healthy(self.port, self.child.alive):
            self.show_tail(list(self.child.tail)[-8:])
            raise Stop("the miner did not start: the lines above say why.", FAILED)
        if (now_on := service.holder(self.port)) and now_on.pid != self.child.pid:
            raise self.back_again()
        self.ui.say("   There is no systemd here, so the miner runs inside this terminal. It stops "
                    "when you close it" if not service.has_systemd() else
                    "   This login cannot use systemd (after su or sudo -u it cannot), so the miner "
                    "runs inside this terminal.")
        if service.has_systemd():
            self.ui.say("   To get a service, stop here with Ctrl-C, log in as this user with ssh and "
                        "run the same command.")
            self.ui.say("   Until then it stops when you close the terminal")
        self.ui.say("   or press Ctrl-C. To keep it, run this inside tmux, and keep the machine "
                    "awake.")

    # --- 6: the port ---------------------------------------------------------------------------

    def step_reach(self) -> str:
        """The public address at which the miner answers. Stops while the port is closed."""
        ui, port = self.ui, self.port
        ui.step("6. Can the validator reach it?")
        while True:
            ui.say(f"   Asking our site to look at port {port} from outside ...")
            got = self.look(port)
            if got.ok:
                ui.say(f"   Yes: our site reached your miner at {got.ip}:{port}.")
                return got.ip
            if got.reason == "unknown":
                if ip := self.reach_by_hand():
                    return ip
            else:
                ui.say({"refused": f"   No: nothing accepts a connection at {got.ip}:{port}.",
                        "timeout": f"   No: {got.ip}:{port} does not answer. A firewall or a router "
                                   "drops the connection.",
                        "not_a_miner": f"   No: something else answers at {got.ip}:{port}.",
                        }.get(got.reason, "   No."))
                self.open_firewall()
                for line in reach.advice(got, port):
                    ui.say(f"   - {line}")
            if ui.ask("Enter: look again, q: stop", code=WAITING, otherwise=f"TCP port "
                      f"{port} is not reachable from outside. Nothing was registered.").lower() == "q":
                raise Stop("Stopped while the port is closed. Nothing was registered. Open it, then "
                           "run the same command.")

    def open_firewall(self) -> None:
        commands = reach.firewall_commands(self.port, run=self.run)
        if not commands:
            return
        root = hasattr(os, "geteuid") and os.geteuid() == 0
        commands = [c if root else ["sudo", *c] for c in commands]
        self.ui.say("   - This machine's own firewall is on. This opens the port in it: "
                    + " && ".join(" ".join(c) for c in commands))
        if self.ui.yes("Run that now?", default=False):
            for c in commands:
                self.run(c, check=False)

    def reach_by_hand(self) -> str | None:
        ui = self.ui
        ui.say("   Our site could not look just now, so please look yourself, from another network: "
               "on a phone")
        ui.say(f"   with Wi-Fi off, open http://<your public IP>:{self.port}/health. It must show "
               '{"ok":true}.')
        if not ui.interactive:
            raise Stop("nobody could check the port from outside. Nothing was registered.")
        ip = ui.ask("Your public IPv4 address, if it did (else Enter)")
        if not ip:
            return None
        if not (good := reach.public_ipv4(ip)):
            ui.say("   That is not a public IPv4 address.")
            return None
        ok = ui.yes(f'http://{good}:{self.port}/health showed {{"ok":true}} from another network?',
                    default=False)
        return good if ok else None

    # --- 7: register and publish ---------------------------------------------------------------

    def me(self, chain: Any) -> Any:
        return chain.snapshot().by_hotkey().get(self.wallet.hotkey_ss58())

    def send(self, chain: Any, argv: list[str], good: Callable[[Any], bool]) -> Any:
        """Let btcli send one transaction, then wait for the chain itself to show the result. The
        hotkey's row, or None. When btcli says it failed, two looks are enough."""
        self.ui.say(f"   {wallets.shown(argv)}\n")
        ok = wallets.hand_over(argv, self.run)
        self.ui.say("\n   Waiting for the chain to show it: up to two minutes ...")
        for i in range(10 if ok else 2):
            if i:
                self.sleep(12)
            row = self.me(chain)
            if row is not None and good(row):
                return row
        return None

    def step_register(self, ip: str) -> bool:
        """True when the hotkey is on the subnet with this address."""
        ui, w = self.ui, self.wallet
        ui.step("7. Register on testnet netuid 697")
        want = f"{ip}:{self.port}"
        ui.say("   Reading the subnet from the testnet ...")
        try:
            chain = self.open_chain()
        except Exception as e:  # noqa: BLE001 - the SDK's connection errors vary
            raise Stop(f"the testnet could not be reached ({type(e).__name__}). Nothing was sent. "
                       "Run the same command in a minute.") from None
        try:
            row, agreed = self.me(chain), False
            if row is None:
                if not self.afford(chain):
                    return False
                agreed = True
                row = self.send(chain, wallets.register_argv(w), lambda r: True)
                if row is None:
                    raise Stop("the hotkey is not on the subnet yet: btcli's lines above say why. "
                               "Run the same command to go on.")
            ui.say(f"   Registered: uid {row.uid}.")
            if row.axon == want:
                ui.say(f"   The chain already says that you listen at {want}.")
                return True
            if row.axon:
                ui.say(f"   The chain says {row.axon}, but you listen at {want}.")
            if not agreed and not self.agree(f"Publish {want} on the chain? It costs a small fee in "
                                             "test TAO."):
                return False
            if self.send(chain, wallets.serve_argv(w, ip, self.port),
                         lambda r: r.axon == want) is None:
                raise Stop("the chain does not show your address yet: btcli's lines above say why. "
                           "Run the same command to go on.")
            ui.say(f"   Published: the validator now sends pages to {want}.")
            return True
        except ChainFailure as e:
            raise Stop(f"the testnet did not answer ({type(e).__name__}). Run the same command in a "
                       "minute: it looks at what is done and goes on from there.") from None
        finally:
            chain.close()

    def agree(self, question: str) -> bool:
        """The explicit yes for a transaction: --register, or a typed y. Enter is a no."""
        if self.opts.register or self.ui.yes(question, default=False):
            return True
        self.ui.say("   Nothing was sent. "
                    + ("Run the same command when you are ready." if self.ui.interactive
                       else "Add --register to allow it."))
        return False

    def afford(self, chain: Any) -> bool:
        ui, cold = self.ui, self.wallet.coldkey_ss58()
        while True:
            have, burn = chain.balance_rao(cold), chain.burn_rao()
            ui.say(f"   Your coldkey {cold}")
            ui.say(f"   holds {tao(have)} test TAO. Registering burns {tao(burn)} now, plus a small "
                   "fee. Test TAO has no market value.")
            if have >= burn + FEES_RAO:
                if not self.agree(f"Register this hotkey and burn about {tao(burn)} test TAO?"):
                    return False
                if chain.burn_rao() <= burn:  # it only falls until somebody else registers
                    return True
                ui.say("   The price rose since that question. Nothing was sent yet.")
                continue
            ui.say(f"   That is not enough: have at least {tao(burn + FEES_RAO)}. Free test TAO: "
                   f"{FAUCET}")
            ui.say("   Paste the coldkey address above there. This can take a while. If it gives "
                   f"none: {SITE}/docs/mining#what-you-need")
            if ui.ask("Enter: look again, q: stop and go on later", code=WAITING, otherwise="the "
                      "coldkey needs more test TAO. Nothing was registered.").lower() == "q":
                raise Stop("Nothing was registered. When the test TAO is there, run the same "
                           "command: it goes on from here.")

    # --- the end -------------------------------------------------------------------------------

    def step_next(self, registered: bool) -> None:
        ui = self.ui
        ui.step("What happens next" if registered else "Where this stands")
        if registered:
            when = "within about 30 minutes"
            try:
                if n := rounds.next_round(self.newest()):
                    at = dt.datetime.fromtimestamp(n.unix).astimezone()
                    when = f"round {n.number}, at about {at:%H:%M %Z}"
            except rounds.FetchError:
                pass
            ui.say(f"   Next round: {when}. The miner's log then shows one 'answered' line for each "
                   "of 8 pages.")
            ui.say("   Your first score is published about 2.5 hours after that round: "
                   f"{SITE}/leaderboard")
        else:
            ui.say("   Not registered, so no round asks this miner yet.")
        ui.say("")
        for name, command in self.commands():
            ui.say(f"   {name:<8} {command}")
        if self.wallet_inside():
            ui.say(f"   Your wallet is inside that folder, in {self.wallet.path}. Move it out before you "
                   "delete the folder.")
        else:
            ui.say(f"   Your wallet stays in {self.wallet.path}, whatever you remove.")

    def one_line(self) -> str:
        """The install command, for the folder that this miner is in."""
        if self.root == (self.home / "ledgerline").resolve():
            return ONE_LINE
        return f"{DOWNLOAD} | LEDGERLINE_DIR={shlex.quote(str(self.root))} bash"

    def wallet_inside(self) -> bool:
        """The wallet lies in the clone (~/ledgerline/wallets is this project's old default)."""
        return self.wallet.path.resolve().is_relative_to(self.root.resolve())

    def commands(self) -> list[tuple[str, str]]:
        """Lines to copy into a shell. None of them deletes a wallet."""
        q = shlex.quote
        delete = f"rm -rf {q(str(self.root))}" if not self.wallet_inside() else (
            f"then move your wallet out of {self.root} and delete that folder")
        program = q(str(Path(sys.executable).with_name("ledgerline")))
        out = [("status", f"{program} start --status"),
               ("update", f"{self.one_line()}   (the same command)")]
        if self.hand_made:
            return out
        if sd := self.sd:
            return [("log", sd.journal("-f")), *out,
                    ("stop", sd.command("stop", service.NAME)),
                    ("remove", (f"{sd.command('disable', '--now', service.NAME)}; "
                               f"rm {q(str(sd.unit))}; {delete}"))]
        return [("log", str(self.work / "miner.log")), *out,
                ("stop", "Ctrl-C in the terminal where it runs"),
                ("remove", f"stop it, then {delete.removeprefix('then ')}")]

    def stay(self) -> int:
        """No systemd: the miner is a child of this process, so this process stays."""
        self.ui.say("\n   The miner runs in this terminal. Its log follows; Ctrl-C stops it.\n")
        self.child.on_line = self.ui.say
        code = self.child.wait()
        raise Stop(f"the miner stopped by itself (exit {code}). Its last lines are above.", FAILED)

    def go(self) -> int:
        ui = self.ui
        ui.say(f"Ledgerline miner setup, code {self.code()[:12]}, folder {self.root}")
        ui.say("Steps that are already done are skipped. Ctrl-C stops at any time; the same command "
               "goes on.")
        try:
            self.step_model()
            self.step_wallet()
            self.step_env()
            self.step_score()
            if self.opts.check_only:
                ui.say("\nStopped after the test, as asked: no service, nothing registered.")
                return DONE
            self.step_service()
            done = self.step_register(self.step_reach())
            self.step_next(done)
            return self.stay() if self.child else DONE
        except (Stop, KeyboardInterrupt, EOFError):
            if self.serving:
                ui.say("\n   The miner keeps running as a service. To stop it: "
                       + self.sd.command("stop", service.NAME))
            raise
        finally:
            if self.child:
                self.child.stop()

    # --- --dry-run and --status ----------------------------------------------------------------

    def plan(self) -> int:
        """What a run would do from here. Reads this machine only: no key is used, nothing is
        written, started, downloaded or sent."""
        ui, env = self.ui, {**self.env(), **self.given}
        ui.say(f"Dry run in {self.root}. Nothing is changed.")

        def line(n: str, done: bool, text: str) -> None:
            ui.say(f"  {n} {'done: ' if done else 'would '}{text}")

        model = env.get(VLM + "MODEL")
        if model and self.knows("tested") and not self.opts.new_model:
            line("1 model  ", True, f"{model} was tested")
        elif model or env.get(VLM + "API_KEY"):
            line("1 model  ", False, f"test {model or 'a model of your provider'} on one page (one "
                                     "paid call), then save it")
        else:
            line("1 model  ", False, "ask for an API key or a local model, test it on one page (one "
                                     "paid call), then save it")
        w = self.choose_wallet(ask=False)
        if w.has_hotkey():
            line("2 wallet ", True, f"{w.name} / {w.hotkey} exists")
        elif others := wallets.find_wallets(w.path):
            line("2 wallet ", False, f"ask which to use: one of the {len(others)} here, or a new one")
        else:
            line("2 wallet ", False, f"let btcli make it: {wallets.shown(wallets.create_argv(w))}")
        ready = env.get("LEDGERLINE_ALLOWLIST") == VALIDATOR and "LEDGERLINE_WALLET_NAME" in env
        line("3 env    ", ready, f"{self.env_file} is set" if ready else f"write {self.env_file} "
             "with mode 600, only the validator let in")
        old = self.knows("scored")
        if old and not self.opts.check:
            line("4 score  ", True, f"{old['mean']:.3f} over {old['pages']} pages on {old['on']}")
        else:
            line("4 score  ", False, "start the miner on 127.0.0.1 and score it on 6 to 8 pages "
                                     "(one paid call each)")
        if self.opts.check_only:
            ui.say("  and stop there (--check-only).")
            return DONE
        port, sd = env.get("LEDGERLINE_PORT", "8091"), self.systemd()
        if sd is None:
            line("5 run    ", False, "run the miner in this terminal (no systemd here)")
        elif service.healthy(int(port)) and not self.is_service(sd, int(port)):
            line("5 run    ", False, f"ask whether to stop the older miner on port {port}, which this "
                                     f"command did not start, then write {sd.unit} and start it")
        elif sd.active() and self.state().get("service") == {"code": self.code(),
                                                              "env": self.env_stamp()}:
            line("5 run    ", True, "the service runs this code and these settings")
        else:
            line("5 run    ", False, f"write {sd.unit}, then {sd.command('daemon-reload')}; "
                 f"{sd.command('enable', service.NAME)}; {sd.command('restart', service.NAME)}")
        line("6 port   ", False, f'ask {SITE}/api/reach whether TCP {port} is open: {{"port": '
                                 f"{port}}}, nothing else is sent")
        line("7 chain  ", False, "read the subnet. If this hotkey is not on it, show the cost and ask "
                                 "for a yes, then:")
        ui.say(f"            {wallets.shown(wallets.register_argv(w))}")
        ui.say(f"            {wallets.shown(wallets.serve_argv(w, '<your IP>', int(port)))}")
        return DONE

    def status(self) -> int:
        """One line each: service, port, chain, last answers, last published score."""
        ui, env = self.ui, self.env()
        if not env.get("LEDGERLINE_WALLET_NAME"):
            raise Stop(f"nothing is set up here yet. Start with: {ONE_LINE}", FAILED)
        w = self.choose_wallet(ask=False)
        port, hotkey, sd = int(env.get("LEDGERLINE_PORT", "8091")), w.hotkey_ss58(), self.systemd()
        up, model = service.healthy(port), env.get(VLM + "MODEL")
        ours = up and self.is_service(sd, port)
        old = service.holder(port) if up and not ours else None
        # With systemd, whatever else answers is not ours. Without it, what differs from miner.env.
        stray = up and not ours and (bool(sd) or bool(old and self.like_ours(old) != (True, True)))
        if stray:
            ui.say(f"service     NOT running. An older miner answers on port {port}"
                   + (f" (process {old.pid})." if old else "."))
            then = old.settings.get(VLM + "MODEL", "not known") if old else model
            ui.say("            It keeps the code and settings that it was started with"
                   + (f": model {then}, not {model}." if then != model else "."))
            ui.say(f"            To replace it: {self.one_line()}   (it asks first)")
        else:
            by = "" if not ours else " (systemd)" if sd and sd.active() else (
                " (systemd, the service of another login)")
            ui.say(f"service     {'running' + by if up else 'NOT running'} on port {port}, model {model}")
        if not up:
            ui.say(f"            To start it: {self.one_line()}")
        got = self.look(port)
        ui.say("port        " + (f"reachable at {got.ip}:{port}" if got.ok else
                                 "not known: our site could not look" if got.reason == "unknown"
                                 else f"NOT reachable from outside ({got.reason})"))
        try:
            chain = self.open_chain()
            try:
                row = chain.snapshot().by_hotkey().get(hotkey)
            finally:
                chain.close()
            ui.say("registered  " + (f"uid {row.uid}, published address {row.axon or 'none'}" if row
                                     else "no") + f"  ({hotkey})")
        except Exception as e:  # noqa: BLE001 - the SDK's connection errors vary; one line is enough
            ui.say(f"registered  not known: the testnet could not be read ({type(e).__name__})")
        log = self.work / "miner.log"
        lines = sd.log_lines() if sd else (
            log.read_text(encoding="utf-8", errors="replace").splitlines() if log.exists() else [])
        good, bad, last = service.last_answers(lines)
        ui.say("last 24 h   not known: the older miner writes its log where it was started" if stray
               else f"last 24 h   {good} answered, {bad} not" if sd else
               f"in the log  {good} answered, {bad} not")
        if last and not stray:
            ui.say(f"            {last[:200]}")
        try:
            newest = self.newest()
            s = rounds.score_of(newest, hotkey)
            ui.say(f"last score  round {s.round}: {s.mean:.3f}, {s.valid} of {s.documents} answers "
                   f"valid{' (' + ', '.join(s.reasons) + ')' if s.reasons else ''}" if s else
                   f"last score  none in round {newest['round']}, the newest one published (about "
                   "2.5 hours old)")
        except rounds.FetchError as e:
            ui.say(f"last score  not known: {e}")
        return DONE if up and not stray else WAITING


def main(opts: Options, *, status: bool = False, dry_run: bool = False) -> int:
    from .ui import INTERRUPTED, has_terminal

    root = Path(__file__).resolve().parents[2]
    ui = Ui(interactive=has_terminal() and not opts.yes)
    if not (root / "site" / "public" / "miner.sh").is_file():
        raise ConfigError(f"`ledgerline start` runs from a clone of the repository. Use: {ONE_LINE}")
    # The model key is read here once. btcli, Chromium, systemctl and sudo do not get it.
    environ = dict(os.environ)
    os.environ.pop(VLM + "API_KEY", None)
    s = Start(root, ui, opts, environ)
    for name in ("SIGTERM", "SIGHUP"):  # a kill cleans up as Ctrl-C does, or the miner stays behind
        n = getattr(signal, name, None)
        if n is not None and signal.getsignal(n) == signal.SIG_DFL:  # nohup's choice stands
            signal.signal(n, signal.default_int_handler)
    try:
        return s.status() if status else s.plan() if dry_run else s.go()
    except Stop as e:
        text = str(e)
        ui.say(f"\n{text[0].upper() + text[1:]}")
        return e.code
    except (OSError, subprocess.SubprocessError) as e:
        ui.say(f"\nThis step failed ({type(e).__name__}: {e}). Run the same command to try again.")
        return FAILED
    except (KeyboardInterrupt, EOFError):
        ui.say("\nStopped. Run the same command to go on from here.")
        return INTERRUPTED
