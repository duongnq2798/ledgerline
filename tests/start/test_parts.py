"""The parts under `ledgerline start`: settings file, models, reachability, service, wallets."""

import gzip
import hashlib
import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import httpx
import pytest

from ledgerline.config import ConfigError
from ledgerline.gen.round import truth_sha256
from ledgerline.start import envfile, models, pages, reach, rounds, service, wallets
from ledgerline.start.ui import Stop, Ui
from ledgerline.verify import FetchError
from tests.start.conftest import COLD, HOT, IP, KEY, ROOT, make_wallet, ok

# --- miner.env ----------------------------------------------------------------------------------


def test_env_changes_only_the_lines_that_change(tmp_path):
    f = tmp_path / "miner.env"
    f.write_text("# my notes\nexport A='1'\nB=\"two words\" # why\nA=old\nC=3\n")
    assert envfile.read(f) == {"A": "old", "B": "two words", "C": "3"}
    assert envfile.write(f, {"A": "9", "D": "x y"}, remove=("C", "Z"))
    assert f.read_text() == "# my notes\nA='9'\nB=\"two words\" # why\nD='x y'\n"
    assert not envfile.write(f, {"A": "9"}, remove=("C",))
    assert not (tmp_path / "miner.env.new").exists()


@pytest.mark.skipif(os.name != "posix", reason="Windows has no file modes")
def test_env_is_private_even_when_it_was_not(tmp_path):
    f = tmp_path / "miner.env"
    f.write_text("A='1'\n")
    f.chmod(0o644)
    assert not envfile.write(f, {"A": "1"})  # nothing to change but the mode
    assert stat.S_IMODE(f.stat().st_mode) == 0o600
    f.chmod(0o644)
    assert envfile.write(f, {"A": "2"}) and stat.S_IMODE(f.stat().st_mode) == 0o600


def test_env_refuses_what_a_shell_or_systemd_would_read_differently(tmp_path):
    for bad in ("it's", "a\\b", "a\nLEDGERLINE_ALLOWLIST=x"):
        with pytest.raises(ConfigError) as e:
            envfile.write(tmp_path / "miner.env", {"K": bad})
        assert bad not in str(e.value)
    assert not (tmp_path / "miner.env").exists()
    (tmp_path / "x").write_text("A='open\n")
    with pytest.raises(ConfigError, match="line 1"):
        envfile.read(tmp_path / "x")


# --- questions ----------------------------------------------------------------------------------


def test_a_secret_is_never_printed():
    out = []
    ui = Ui(True, lambda q: "", lambda q: f" {KEY} ", out.append)
    assert ui.ask_hidden("key", otherwise="") == KEY
    ui.say(f"the provider said: bad key {KEY}!")
    assert out == ["the provider said: bad key ***!"]


def test_without_a_terminal_defaults_stand_and_questions_stop():
    ui = Ui(False, None, None, lambda s: None)
    assert ui.ask("Model", "a/b") == "a/b" and ui.yes("Go?") and not ui.yes("Pay?", default=False)
    with pytest.raises(Stop, match="set X"):
        ui.ask("Which?", otherwise="set X")


# --- models -------------------------------------------------------------------------------------


def row(id, image=True, price="0.0000002", params=("response_format",), **kw):
    return {"id": id, "architecture": {"input_modalities": ["text"] + ["image"] * image,
                                       "output_modalities": ["text"]},
            "pricing": {"prompt": price, "completion": price}, "supported_parameters": params, **kw}


def web(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_the_provider_is_named_only_for_a_certain_prefix():
    got = {k: models.provider_of(k) for k in ("sk-or-v1-a", "sk-ant-api03-a", "sk-proj-a", "AIzaSy")}
    assert [p.id for p in got.values()] == ["openrouter", "anthropic", "openai", "google"]
    assert models.provider_of("sk-abc") is None and models.provider_of("gsk_abc") is None


def test_only_models_that_exist_and_take_images_are_offered():
    listed = [row(models.SUGGESTED[0]), row(models.SUGGESTED[1], image=False),
              row(models.SUGGESTED[2]), row(models.SUGGESTED[3], expiration_date="2027-01-01"),
              row(models.SUGGESTED[4]), row("deepseek/deepseek-v5-flash"), row("x/auto", price="-1")]
    http = web(lambda r: httpx.Response(200, json={"data": listed}))
    shelf = models.catalog(http)
    got = models.choices(http, models.PROVIDERS[0], KEY, shelf, shuffle=lambda x: None)
    assert [c.model for c in got] == [models.SUGGESTED[i] for i in (0, 2, 4)]
    # the short list has aged: other listed models take its place, never one like ours
    shelf = models.catalog(web(lambda r: httpx.Response(200, json={"data": [
        row("new/a"), row("new/b:free"), row("anthropic/claude-haiku-5.5"),
        row("deepseek/deepseek-v5-flash"), row("dear/c", price="0.0001")]})))
    got = models.choices(http, models.PROVIDERS[0], KEY, shelf)
    assert [c.model for c in got] == ["new/a"]


def test_enter_never_takes_a_dear_model():
    prices = ("0.000005", "0.0000002", "0.000004", "0.0000001", "0.0000003", "0.000003")
    http = web(lambda r: httpx.Response(200, json={"data": [
        row(m, price=p) for m, p in zip(models.SUGGESTED, prices, strict=True)]}))
    shelf = models.catalog(http)
    first = {models.choices(http, models.PROVIDERS[0], KEY, shelf)[0].model for _ in range(200)}
    assert first == {models.SUGGESTED[i] for i in (1, 3, 4)}  # the three cheapest, each in turn


def test_a_provider_list_is_met_with_the_public_one():
    shelf = models.catalog(web(lambda r: httpx.Response(200, json={"data": [
        row("google/gemini-x"), row("openai/r1", params=("reasoning",)), row("openai/plain"),
        row("anthropic/claude-big-5.1", price="0.000005")]})))

    def google(r):
        assert r.headers["authorization"] == "Bearer k" and r.url.path.endswith("/openai/models")
        return httpx.Response(200, json={"data": [{"id": "models/gemini-x"}, {"id": "models/tts"}]})

    def openai(r):
        return httpx.Response(200, json={"data": [{"id": "r1"}, {"id": "plain"}, {"id": "gone"}]})

    def claude(r):
        assert r.headers["x-api-key"] == "k" and "authorization" not in r.headers
        yes = {"image_input": {"supported": True}, "effort": {"supported": True}}
        return httpx.Response(200, json={"data": [
            {"id": "claude-big-5-1", "capabilities": yes},
            {"id": "claude-haiku-5-5", "capabilities": yes}, {"id": "claude-text"}]})

    p = models.PROVIDERS
    offer = lambda i, h: [c.model for c in models.choices(web(h), p[i], "k", shelf)]
    assert offer(3, google) == ["models/gemini-x"] and offer(2, openai) == ["plain"]
    got = models.choices(web(claude), p[1], "k", shelf)
    assert [(c.model, c.listed.id) for c in got] == [("claude-big-5-1", "anthropic/claude-big-5.1")]


@pytest.mark.parametrize("status", [400, 401, 403])
def test_a_wrong_key_is_found_before_any_paid_call(status):
    http = web(lambda r: httpx.Response(status, json={"error": "no"}))
    with pytest.raises(models.KeyRefused) as e:
        models.choices(http, models.PROVIDERS[3], KEY, {})
    assert KEY not in str(e.value)


def test_no_list_is_not_an_error():
    def down(r):
        raise httpx.ConnectError("no")

    assert models.catalog(web(down)) == {} and models.local_servers(web(down)) == []
    assert models.choices(web(down), models.PROVIDERS[2], KEY, {}) == []


def test_local_models_that_see():
    def h(r):
        if r.url.port == 11434 and r.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "seer"}, {"id": "blind"}]})
        if r.url.path == "/api/show":
            sees = json.loads(r.content)["model"] == "seer"
            return httpx.Response(200, json={"capabilities": ["vision"] if sees else ["tools"]})
        return httpx.Response(404)

    assert models.local_servers(web(h)) == [
        models.LocalServer("Ollama", "http://127.0.0.1:11434/v1", ("seer",))]


def test_a_key_never_travels_to_another_provider():
    old = {models.KIND: "openai", models.BASE: "https://openrouter.ai/api/v1", models.MODEL: "a/b",
           models.KEY: "sk-or-old", "LEDGERLINE_VLM_JSON_MODE": "0"}
    assert models.merge(old, {models.BASE: "https://other.example/v1"}) == {
        models.BASE: "https://other.example/v1"}
    assert models.merge(old, {models.KEY: "sk-ant-new"}) == {models.KEY: "sk-ant-new"}
    assert models.merge(old, {models.KEY: "sk-or-new"}) == {**old, models.KEY: "sk-or-new"}
    new = models.merge(old, {models.MODEL: "c/d"})  # settings of the old model go
    assert new[models.KEY] == "sk-or-old" and "LEDGERLINE_VLM_JSON_MODE" not in new


ENV = {models.KIND: "openai", models.BASE: "https://api.example.com/v1", models.MODEL: "m",
       models.KEY: KEY}


@pytest.fixture(scope="module")
def page():
    return pages.sample_pages(ROOT)[0]


def reply(status, body):
    return httpx.MockTransport(lambda r: httpx.Response(status, json=body))


def test_one_real_call_is_scored(page):
    body = {"choices": [{"message": {"content": json.dumps(page.truth)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.25}}
    got = models.try_model(ENV, page, transport=reply(200, body))
    assert (got.ok, got.score, got.tokens, got.cost) == (True, 1.0, (10, 5), 0.25)


@pytest.mark.parametrize(("status", "words"), [
    (401, "refused the key"), (402, "wants credit"), (404, "does not have the model m"),
    (429, "rate limit"), (400, "may not take images"), (503, "problem of its own")])
def test_errors_in_plain_words(page, status, words):
    got = models.try_model(ENV, page, transport=reply(status, {"error": {"message": "why\x1b[2J"}}))
    assert not got.ok and words in got.problem and "\x1b" not in got.problem
    assert KEY not in got.problem


def test_an_answer_that_is_not_json(page):
    body = {"choices": [{"message": {"content": "I cannot see an image."}}]}
    got = models.try_model(ENV, page, transport=reply(200, body))
    assert not got.ok and "not in a way the miner can read" in got.problem


def test_a_server_that_is_not_there(page):
    def down(r):
        raise httpx.ConnectError("no")

    got = models.try_model(ENV, page, transport=httpx.MockTransport(down))
    assert "could not be reached" in got.problem


def test_settings_that_a_model_needs_are_found(page):
    seen = []

    def call(env, _page):
        seen.append({k.removeprefix("LEDGERLINE_VLM_"): v for k, v in env.items()
                     if k not in ENV})
        if "LEDGERLINE_VLM_JSON_MODE" not in env:
            return models.Tried(False, 1, 0, "bad", 400)
        fast = env.get("LEDGERLINE_VLM_REASONING_EFFORT") == "none"
        return models.Tried(True, 3 if fast else 16, 0.9, slow=not fast)

    env, got = models.settle(ENV, page, effort=True, say=lambda s: None, call=call)
    assert got.ok and not got.slow and env["LEDGERLINE_VLM_JSON_MODE"] == "0"
    assert [s.get("REASONING_EFFORT") for s in seen] == [None, None, "low", "none"]
    # a wrong key is not a reason to try other settings
    seen.clear()
    refused = lambda e, p: seen.append(1) or models.Tried(False, 1, 0, "", 401)
    models.settle(ENV, page, effort=True, say=lambda s: None, call=refused)
    assert len(seen) == 1


# --- pages --------------------------------------------------------------------------------------


def test_the_sample_pages_are_the_published_ones():
    got = pages.sample_pages(ROOT)
    for doc, p in zip(got, json.loads(pages.LIST.read_text(encoding="utf-8")), strict=True):
        assert doc.truth_sha256 == truth_sha256(p["truth"])
        assert doc.image[:2] == b"\xff\xd8" and doc.mime == "image/jpeg"
        assert doc.plan.schema_id
    assert len({d.plan.schema_id.split(".")[0] for d in got}) == 3  # each kind of page


# --- reachability -------------------------------------------------------------------------------


def site(status, body):
    def h(r):
        assert (r.method, r.url.path, json.loads(r.content)) == ("POST", "/api/reach", {"port": 8091})
        return httpx.Response(status, json=body)

    return httpx.MockTransport(h)


def test_what_the_site_says():
    look = lambda s, b: reach.look(8091, transport=site(s, b))
    assert look(200, {"ip": IP, "ok": True}) == reach.Reach(True, IP)
    assert look(200, {"ip": IP, "ok": False, "reason": "refused"}) == reach.Reach(False, IP, "refused")
    for s, b in ((404, {}), (200, []), (200, {"ip": "10.0.0.1", "ok": True}), (400, {"ok": True}),
                 (200, {"ip": IP, "ok": False, "reason": "new"})):
        got = look(s, b)
        assert not got.ok and got.reason == "unknown"


def test_addresses_the_validator_can_use():
    assert reach.public_ipv4(" 8.8.4.4 ") == IP
    for bad in ("10.0.0.1", "100.64.1.1", "127.0.0.1", "0.0.0.0", "224.0.0.1", "2001:db8::1", "x"):
        assert reach.public_ipv4(bad) is None


def test_the_firewall_that_is_on(tmp_path):
    conf = tmp_path / "ufw.conf"
    conf.write_text("ENABLED=yes\n")
    see = lambda name: lambda n: f"/x/{n}" if n == name else None
    assert reach.firewall_commands(8091, which=see("ufw"), ufw_conf=conf) == [
        ["ufw", "allow", "8091/tcp"]]
    conf.write_text("ENABLED=no\n")
    assert reach.firewall_commands(8091, which=see("ufw"), ufw_conf=conf) == []
    up = lambda argv, **k: ok(argv)
    got = reach.firewall_commands(8091, which=see("firewall-cmd"), run=up, ufw_conf=conf)
    assert [c[-1] for c in got] == ["--add-port=8091/tcp"] * 2 and "--permanent" in got[1]


def test_advice_fits_the_machine():
    shut = reach.Reach(False, IP, "timeout")
    text = " ".join(reach.advice(shut, 8091, wsl=True, mac=False))
    assert "WSL2" in text and "router" in text and "panel" in text and "Mac" not in text
    assert "Mac" in " ".join(reach.advice(shut, 8091, wsl=False, mac=True))
    assert "IPv4" in reach.advice(reach.Reach(False, "", "unsupported_address"), 8091)[0]


# --- the service --------------------------------------------------------------------------------


def test_the_unit_holds_no_secret_and_keeps_to_its_user(monkeypatch):
    monkeypatch.setattr(service, "miner_argv", lambda: ["/h o/50%/python", "-m", "ledgerline.cli"])
    root, env = Path("/h/50%"), Path("/h/50%/miner.env")
    user = service.unit_text(service.Systemd(True, Path("/u")), root, env)
    assert "User=" not in user and "WantedBy=default.target" in user
    assert 'ExecStart="/h o/50%%/python" -m ledgerline.cli' in user and "miner.env" in user
    assert "LEDGERLINE_VLM" not in user
    system = service.unit_text(service.Systemd(False, Path("/s")), root, env)
    assert "User=root" in system and "WantedBy=multi-user.target" in system


def test_systemd_only_where_it_works(tmp_path):
    here = lambda n: "/x"
    find = lambda code, **kw: service.find_systemd(
        run=lambda argv, **k: ok(argv, code=code), home=tmp_path, which=here,
        **{"booted": tmp_path, "root": False, **kw})
    assert find(0).user and find(1) is None and not find(1, root=True).user
    assert find(0, booted=tmp_path / "no") is None


def test_settings_of_this_shell_do_not_reach_the_miner():
    assert service.clean_env({"PATH": "x", "LEDGERLINE_ALLOWLIST": "me"}) == {"PATH": "x"}


def test_the_miner_starts_answers_and_stops(tmp_path, monkeypatch):
    """A real child process: its log goes to a file, and stop() ends it."""
    code = ("import http.server as h,os\nclass H(h.BaseHTTPRequestHandler):\n"
            " def do_GET(s):\n  s.send_response(200);s.end_headers();s.wfile.write(b'{\"ok\":true}')\n"
            "print('up', os.environ.get('LEDGERLINE_X'), flush=True)\n"
            "h.HTTPServer(('127.0.0.1',int(os.environ['LEDGERLINE_PORT'])),H).serve_forever()")
    monkeypatch.setattr(service, "miner_argv", lambda: [service.sys.executable, "-c", code])
    monkeypatch.setenv("LEDGERLINE_X", "leak")
    port = service.any_free_port()
    c = service.Child({"LEDGERLINE_PORT": str(port)}, tmp_path / "s" / "miner.log", tmp_path)
    try:
        assert service.wait_healthy(port, c.alive, 30)
        assert not service.port_free(port, "127.0.0.1")
    finally:
        c.stop()
    assert not c.alive() and next(iter(c.tail)) == "up None"
    assert "up None" in (tmp_path / "s" / "miner.log").read_text()
    assert not service.wait_healthy(port, c.alive, 30)  # a dead miner is not waited for


def test_last_answers():
    lines = ["2026 ledgerline.miner INFO answered receipt.v2 in 3.10 s", "INFO started",
             "2026 ledgerline.miner WARNING refused a request: not on the allowlist"]
    assert service.last_answers(lines) == (1, 1, lines[2])
    assert service.last_answers([]) == (0, 0, "")


# --- wallets ------------------------------------------------------------------------------------


def test_only_public_files_are_read(tmp_path, monkeypatch):
    make_wallet(tmp_path)
    make_wallet(tmp_path, "old", "h1")
    (tmp_path / "empty").mkdir()
    opened = []
    real = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda p, *a, **k: opened.append(p.name) or real(p, *a, **k))
    got = wallets.find_wallets(tmp_path)
    assert [(w.name, w.hotkey) for w in got] == [("ll-miner", "default"), ("old", "h1")]
    assert (got[0].coldkey_ss58(), got[0].hotkey_ss58()) == (COLD, HOT)
    assert set(opened) == {"coldkeypub.txt", "defaultpub.txt"}


def test_btcli_commands(tmp_path):
    w = wallets.WalletFiles(tmp_path, "ll-miner", "default")
    assert wallets.create_argv(w)[1:3] == ["wallet", "create"]
    make_wallet(tmp_path, hotkey="other")
    assert wallets.create_argv(w)[1:3] == ["wallet", "new-hotkey"]  # the coldkey stays
    assert "--overwrite" not in wallets.create_argv(w)
    reg = wallets.register_argv(w)
    assert reg[1:3] == ["-n", "test"] and reg[-1] == "-y" and str(tmp_path) in reg
    assert wallets.shown(reg) == "btcli -n test subnets register --netuid 697 -w ll-miner -H default"
    for bad in ("../x", "-n", "", "a b"):
        with pytest.raises(ConfigError):
            wallets.WalletFiles(tmp_path, bad, "default")


def test_btcli_gets_the_terminal_to_itself():
    seen = {}
    wallets.hand_over(["btcli"], lambda argv, **kw: seen.update(kw) or ok(argv))
    assert seen == {"check": False}  # nothing piped: no secret can be seen here


# --- published rounds ---------------------------------------------------------------------------


def published(log, sha=None):
    raw = json.dumps(log).encode()
    index = {"9": {"sha256": "old"}, "12": {"sha256": sha or hashlib.sha256(raw).hexdigest()}}

    def h(r):
        if r.url.path.endswith("index.json"):
            return httpx.Response(200, json=index)
        assert "12" in r.url.path
        return httpx.Response(200, content=gzip.compress(raw))

    return web(h)


def test_the_newest_round_is_read_and_checked():
    log = {"round": 12, "post_state": {"baseline": {"ema": {"syn": 0.27}}},
           "anchor": {"r_start": 1000, "delta": 600}}
    got = rounds.fetch_log(published(log))
    assert got == log and rounds.baseline_skill(got) == 0.27 and rounds.baseline_skill({}) is None
    with pytest.raises(FetchError, match="sha256"):
        rounds.fetch_log(published(log, sha="0" * 64))


def test_the_next_round():
    log = {"anchor": {"r_start": 1000, "delta": 600}}
    at = lambda pulse: rounds.DRAND_GENESIS + 3 * (pulse - 1)
    first = rounds.next_round(log, at(1))
    assert first.number == 1 and first.unix == at(1600)
    assert rounds.next_round(log, at(1600) - 1) == first
    assert rounds.next_round(log, at(1600) + 1) == rounds.NextRound(2, at(2200))
    assert rounds.next_round({}) is None


# --- the command --------------------------------------------------------------------------------


def test_the_flags_reach_the_flow(monkeypatch):
    from ledgerline import cli
    from ledgerline.start import flow

    seen = {}
    monkeypatch.setattr(flow, "main", lambda opts, **kw: seen.update(kw, opts=opts) or 4)
    assert cli.main(["start", "--yes", "--check-only", "--sample-pages"]) == 4
    assert seen["opts"] == flow.Options(yes=True, check_only=True, sample_pages=True)
    assert not seen["opts"].register and not seen["status"] and not seen["dry_run"]


def test_secrets_and_state_are_ignored_by_git():
    git = shutil.which("git")
    if not git or not (ROOT / ".git").exists():
        pytest.skip("not a git clone")
    r = subprocess.run([git, "check-ignore", "miner.env", "miner.env.new", ".start/state.json"],
                       cwd=ROOT, capture_output=True, text=True, check=False)
    assert len(r.stdout.split()) == 3
