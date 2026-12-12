import configparser
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from ledgerline.cli import check_public_dir
from ledgerline.config import (
    ConfigError,
    gateway_settings,
    miner_settings,
    result_cache_settings,
    round_delta,
    selfcheck_settings,
    validator_settings,
    vlm_config,
)
from ledgerline.miner.backends import BACKENDS

ROOT = Path(__file__).resolve().parents[1]
ENV_DIR = ROOT / "deploy" / "env"
MINERS = ("vlm", "vlm-b", "baseline", "random", "prior", "oversize", "copy-1", "copy-2",
          "perturb", "noisy")  # spec §9: copy x2; Plan 7: noisy
ROOT_DIR = "/root/ledgerline"


def conf():
    c = configparser.RawConfigParser(strict=True)
    c.read(ROOT / "deploy" / "supervisord.conf.template")
    return c


def parse_env(path: Path) -> dict[str, str]:
    """Parse single-quoted KEY='value' lines the way `set -a; . file` would."""
    out: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.fullmatch(r"([A-Z][A-Z0-9_]*)='([^'\$`]*)'", line)
        assert m, f"{path.name}: not a single-quoted KEY='value' line: {line!r}"
        out[m.group(1)] = m.group(2)
    return out


def test_every_process_is_defined_and_confined():
    c = conf()
    names = {s.split(":", 1)[1] for s in c.sections() if s.startswith("program:")}
    assert names == {"validator", "public", "gateway", "selfcheck"} | {
        f"miner-{m}" for m in MINERS}
    ports = []
    for s in c.sections():
        if not s.startswith("program:"):
            continue
        cmd, env = c.get(s, "command"), c.get(s, "environment")
        assert f"{ROOT_DIR}/.venv/bin/ledgerline" in cmd
        assert f'HOME="{ROOT_DIR}/home"' in env
        ports += [int(p) for p in re.findall(r"LEDGERLINE_PORT=\"(\d+)\"|--port (\d+)", cmd + env)
                  for p in p if p]
    assert len(ports) == 12 and len(ports) == len(set(ports))
    assert all(not 11000 <= p <= 22999 for p in ports)
    assert c.get("unix_http_server", "file").startswith(f"{ROOT_DIR}/")
    for key in ("logfile", "pidfile", "childlogdir"):
        assert c.get("supervisord", key).startswith(f"{ROOT_DIR}/")


def test_programs_use_known_backends_and_their_own_env_files():
    c = conf()
    for m in MINERS:
        cmd = c.get(f"program:miner-{m}", "command")
        assert f". {ROOT_DIR}/env/miner-{m}.env || exit 1;" in cmd
        backend = re.search(r"--backend (\S+?)'", cmd).group(1)
        assert backend in BACKENDS
        assert backend == ("copy" if m.startswith("copy") else m)
    assert f". {ROOT_DIR}/env/validator.env || exit 1;" in c.get("program:validator", "command")
    assert "--host 127.0.0.1 --port 8100" in c.get("program:public", "command")
    gw = c.get("program:gateway", "command")
    assert f". {ROOT_DIR}/env/gateway.env || exit 1;" in gw and "validator.env" not in gw
    assert "ledgerline gateway --host 127.0.0.1 --port 8101'" in gw
    sc = c.get("program:selfcheck", "command")
    assert f". {ROOT_DIR}/env/validator.env || exit 1;" in sc and sc.endswith("selfcheck'")


def test_env_examples_hold_no_secrets():
    files = list(ENV_DIR.glob("*.env.example"))
    assert {f.name for f in files} == {"validator.env.example", "miner.env.example",
                                       "gateway.env.example"}
    for f in files:
        for line in f.read_text().splitlines():
            if line.lstrip().startswith("#"):
                continue
            key, _, value = line.partition("=")
            if re.search(r"(_KEY|MNEMONIC|SECRET|PASSWORD|TOKEN)$", key):
                assert value in ("", "''"), f"{f.name}: {key} must stay empty"


def test_env_examples_pin_every_path_outside_home():
    for f in ENV_DIR.glob("*.env.example"):
        env = parse_env(f)
        assert env["LEDGERLINE_WALLET_PATH"] == f"{ROOT_DIR}/wallets"
    v = parse_env(ENV_DIR / "validator.env.example")
    assert v["LEDGERLINE_DATA_DIR"] == f"{ROOT_DIR}/data"
    assert v["LEDGERLINE_PUBLIC_DIR"] == f"{ROOT_DIR}/public"


def test_validator_example_loads_through_config():
    env = parse_env(ENV_DIR / "validator.env.example")
    s = validator_settings(env)
    assert s.netuid <= 65535 and not s.allow_local and s.poll_s >= 1
    assert env["LEDGERLINE_NETWORK"] == "test"
    assert round_delta(env) == 600  # the deployment opts in to 30-min rounds (spec default 200)
    sc = selfcheck_settings({**env, "LEDGERLINE_NETUID": "697"})
    assert (sc.network, sc.netuid, sc.public_url) == ("test", 697, "http://77.216.230.5:8100")


def test_gateway_example_loads_through_config():
    env = parse_env(ENV_DIR / "gateway.env.example")
    s = gateway_settings(env)
    assert s.wallet.hotkey == "gateway" and s.wallet.path == f"{ROOT_DIR}/wallets"
    assert [url for _, url in s.trusted] == ["http://127.0.0.1:8091", "http://127.0.0.1:8092"]
    assert str(s.gateway_dir).replace("\\", "/").endswith("/root/ledgerline/gateway")
    assert (s.ip_per_hour, s.daily_calls, s.max_inflight) == (10, 200, 2)


@pytest.mark.parametrize("backend", ["vlm", "vlm-b", "baseline", "copy", "perturb"])
def test_miner_example_loads_through_config(backend):
    env = parse_env(ENV_DIR / "miner.env.example")
    assert env["LEDGERLINE_WALLET_HOTKEY"] == "<set-me>"  # must not silently run as a real hotkey
    env["LEDGERLINE_WALLET_HOTKEY"] = "m-test"
    s = miner_settings(env, backend)
    assert s.allowlist
    if backend in ("copy", "perturb"):
        assert s.upstream_url and s.upstream_hotkey
    if backend in ("vlm", "vlm-b"):
        with pytest.raises(ConfigError, match="API_KEY"):  # the user types the key on the VPS
            vlm_config(env)
        assert vlm_config({**env, "LEDGERLINE_VLM_API_KEY": "test"}).json_mode
        assert env["LEDGERLINE_VLM_PROVIDER"] == "openai"
        assert result_cache_settings(env).enabled
        # The documented anthropic switch: provider + model, BASE_URL line deleted.
        ant = {k: v for k, v in env.items() if k != "LEDGERLINE_VLM_BASE_URL"}
        ant.update(LEDGERLINE_VLM_PROVIDER="anthropic", LEDGERLINE_VLM_MODEL="claude-haiku-5-5",
                   LEDGERLINE_VLM_API_KEY="test")
        c = vlm_config(ant)
        assert c.provider == "anthropic" and c.base_url == "" and c.effort == "low"


def test_public_dir_is_a_sibling_the_guard_accepts(tmp_path):
    env = parse_env(ENV_DIR / "validator.env.example")
    for name in ("data", "wallets", "env", "public"):
        (tmp_path / name).mkdir()
    local = {**env, "LEDGERLINE_DATA_DIR": str(tmp_path / "data"),
             "LEDGERLINE_WALLET_PATH": str(tmp_path / "wallets")}
    check_public_dir(tmp_path / "public", local)
    with pytest.raises(ConfigError):
        check_public_dir(tmp_path, local)


def test_lockfile_has_hashes_and_pins():
    text = (ROOT / "deploy" / "requirements.lock.txt").read_text()
    assert "--hash=sha256:" in text
    assert re.search(r"^bittensor==11\.3\.8", text, re.MULTILINE)
    assert re.search(r"^rapidocr==3\.10\.1", text, re.MULTILINE)
    assert re.search(r"^supervisor==", text, re.MULTILINE)
    assert re.search(r"^playwright==", text, re.MULTILINE)
    assert re.search(r"^anthropic==", text, re.MULTILINE)  # the claude extra (vlm provider)
    assert re.search(r"^pypdfium2==4\.30\.0", text, re.MULTILINE)  # the pdf extra (gateway)


def test_public_binds_loopback_and_no_inet_http_server():
    c = conf()
    assert "--host 127.0.0.1" in c.get("program:public", "command")
    assert "0.0.0.0" not in (ROOT / "deploy" / "supervisord.conf.template").read_text()
    assert not c.has_section("inet_http_server")


def test_log_caps_and_group_kill():
    c = conf()
    assert c.get("supervisord", "logfile_maxbytes") == "10MB"
    assert c.get("supervisord", "logfile_backups") == "3"
    for s in c.sections():
        if s.startswith("program:"):
            assert c.get(s, "redirect_stderr") == "true", s
            assert c.get(s, "stdout_logfile_maxbytes") == "10MB", s
            assert c.get(s, "stdout_logfile_backups") == "3", s
            assert c.get(s, "stopasgroup") == "true" and c.get(s, "killasgroup") == "true", s


ABS_OK = re.compile(r"^(/root/ledgerline(/|$)|/bin/bash$|/bin/sh$|/usr/bin/env$)")


def test_absolute_paths_are_whitelisted():
    for f in (ROOT / "deploy" / "supervisord.conf.template", ROOT / "scripts" / "deploy_push.sh"):
        for line in f.read_text().splitlines():
            if line.startswith("#!") or line.lstrip().startswith(("#", ";")):
                continue
            for path in re.findall(r"(?<![\w.:])(/[\w.-]+(?:/[\w.${}-]+)*)", line):
                assert ABS_OK.match(path), f"{f.name}: {path} in {line!r}"


def test_push_script_requires_host_and_confirm():
    text = (ROOT / "scripts" / "deploy_push.sh").read_text()
    code = [ln for ln in text.splitlines() if not ln.lstrip().startswith("#")]
    assert not any("ledgerline-vps" in ln for ln in code)  # no default host
    assert 'HOST="${1:-}"' in text and "LEDGERLINE_SSH" not in text
    guard = text.index('"${LEDGERLINE_DEPLOY_CONFIRM:-}" != "$HOST"')
    ssh_calls = [m.start() for m in re.finditer(r"^\s*ssh ", text, re.MULTILINE)]
    assert ssh_calls and all(guard < i for i in ssh_calls)
    assert guard < text.index("archive --format")
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("no bash")
    env = {k: v for k, v in os.environ.items() if k != "LEDGERLINE_DEPLOY_CONFIRM"}
    # no args, no confirm: must exit non-zero at the guard, before any ssh
    r = subprocess.run([bash, str(ROOT / "scripts" / "deploy_push.sh")], check=False, env=env,
                       capture_output=True, text=True, timeout=30, cwd=ROOT)
    assert r.returncode == 2 and "usage" in r.stderr


def test_push_script_only_known_rm_forms():
    for line in (ROOT / "scripts" / "deploy_push.sh").read_text().splitlines():
        if line.lstrip().startswith("#") or not re.search(r"\brm\b", line):
            continue
        assert re.fullmatch(rf"rm -rf {ROOT_DIR}/app\.(new|prev)", line.strip()), line
    sh = (ROOT / "scripts" / "deploy_push.sh").read_text()
    assert not re.search(r"\b(rmdir|unlink|shred|dd)\b|-delete", sh)


def test_push_script_stays_inside_our_dir():
    text = (ROOT / "scripts" / "deploy_push.sh").read_text()
    assert text.startswith("#!/usr/bin/env bash")
    assert "set -euo pipefail" in text
    targets = re.findall(r"rm -rf (\S+)", text)
    assert targets
    assert set(targets) <= {f"{ROOT_DIR}/app.new", f"{ROOT_DIR}/app.prev"}, targets
    assert f"cd {ROOT_DIR}\n" in text and f"export HOME={ROOT_DIR}/home" in text
    assert "--require-hashes" in text


def test_env_files_are_ignored_and_examples_are_not():
    gi = (ROOT / ".gitignore").read_text().splitlines()
    assert "deploy/env/*.env" in gi
    assert not any(line.strip() == "*.example" for line in gi)


def test_validator_survives_outages_but_stops_on_expected_exits():
    """Review N2: exit 1 restarts without limit; exits 2 (config) and 3 (journal/chain) stay
    EXITED for the operator."""
    from ledgerline.cli import EXIT_JOURNAL

    c = conf()
    v = "program:validator"
    assert EXIT_JOURNAL == 3
    assert c.get(v, "autorestart") == "unexpected"
    assert c.get(v, "exitcodes") == "0,2,3"
    assert c.get(v, "startsecs") == "1"
    assert int(c.get(v, "startretries")) >= 1000
    for s in c.sections():
        if s.startswith("program:"):
            assert int(c.get(s, "startretries")) >= 1000, s
            if s != v:
                assert c.get(s, "autorestart") == "unexpected", s
                assert c.get(s, "exitcodes") == "0,2", s
                assert c.get(s, "startsecs") == "1", s
    assert int(c.get("supervisord", "minfds")) >= 2048  # 900 connections per miner (N1)


def test_expected_exit_codes_need_a_tiny_startsecs():
    """supervisord treats any exit before `startsecs` as a failed start (BACKOFF, retried up to
    startretries) whatever `exitcodes` says. Exits 2/3 come seconds after start, so every
    program with a non-zero expected code must have startsecs <= 1."""
    c = conf()
    checked = 0
    for s in c.sections():
        if s.startswith("program:"):
            codes = [int(x) for x in c.get(s, "exitcodes", fallback="0").split(",")]
            if any(codes):
                assert int(c.get(s, "startsecs", fallback="1")) <= 1, s
                checked += 1
    assert checked == 14


def test_deploy_archive_has_no_carriage_returns():
    """The archive streamed to the VPS must be LF whatever the local core.autocrlf."""
    import io
    import tarfile

    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    inside = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=ROOT,
                            capture_output=True, text=True, check=False)
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        pytest.skip("not a git checkout (e.g. an extracted git archive): nothing to archive")
    push = (ROOT / "scripts" / "deploy_push.sh").read_text()
    assert "git -c core.autocrlf=false archive" in push
    data = subprocess.run(["git", "-c", "core.autocrlf=false", "archive", "--format=tar",
                           "HEAD"], cwd=ROOT, check=True, capture_output=True).stdout
    bad, seen = [], 0
    with tarfile.open(fileobj=io.BytesIO(data)) as tf:
        for m in tf.getmembers():
            if not m.isfile() or not m.name.startswith(("deploy/", "scripts/", "ledgerline/")):
                continue
            if m.name.endswith((".ttf", ".png", ".gz", ".jpg", ".woff", ".woff2")):
                continue
            seen += 1
            if b"\r" in tf.extractfile(m).read():
                bad.append(m.name)
    assert seen > 50 and not bad, bad


# -- Plan 2 residuals: review minor D -----------------------------------------------------------


REANCHOR_PREFIX = f"set -e; cd {ROOT_DIR} || exit 1; "


def _reanchor_move(root: Path) -> str:
    """The documented re-anchor move (README section 10), as the shell runs it on the VPS: the
    README's own command, with only /root/ledgerline replaced by `root`. It starts with
    `set -e; cd ... || exit 1` (final review T10): a failed cd must never move another
    workload's `data` on the shared VPS."""
    import shlex

    text = (ROOT / "deploy" / "README.md").read_text(encoding="utf-8")
    (line,) = [ln for ln in text.splitlines() if ln.startswith("ssh ") and "mv -T" in ln]
    prefix = "ssh ledgerline-vps '"
    assert line.startswith(prefix + REANCHOR_PREFIX) and line.endswith("'")
    cmd = line[len(prefix):-1].replace("<label>", "old")
    return cmd.replace(f"cd {ROOT_DIR} ", f"cd {shlex.quote(str(root))} ", 1)


def test_reanchor_move_starts_in_our_dir_or_stops():
    text = (ROOT / "deploy" / "README.md").read_text(encoding="utf-8")
    (line,) = [ln for ln in text.splitlines() if ln.startswith("ssh ") and "mv -T" in ln]
    assert line.startswith(f"ssh ledgerline-vps '{REANCHOR_PREFIX}")


@pytest.mark.skipif(os.name == "nt" or shutil.which("bash") is None,
                    reason="needs a POSIX bash with GNU mv (the VPS has both)")
def test_reanchor_move_never_runs_outside_our_dir(tmp_path):
    """The shell starts elsewhere (here: another workload's dir holding a `data`) and our dir
    is missing: nothing moves, exit non-zero."""
    other = tmp_path / "other"
    (other / "data").mkdir(parents=True)
    r = subprocess.run(["bash", "-c", _reanchor_move(tmp_path / "missing")], cwd=other,
                       capture_output=True, text=True, check=False)
    assert r.returncode != 0 and (other / "data").is_dir() and not (other / "data.old").exists()


@pytest.mark.skipif(os.name == "nt" or shutil.which("bash") is None,
                    reason="needs a POSIX bash with GNU mv (the VPS has both)")
@pytest.mark.parametrize("have", [("data", "public/rounds"), ("data",), ("data", "data.old")])
def test_reanchor_move_handles_missing_and_taken_dirs(tmp_path, have):
    for d in have:
        (tmp_path / d).mkdir(parents=True)
        (tmp_path / d / "x").write_text(d)
    (tmp_path / "public").mkdir(exist_ok=True)
    elsewhere = tmp_path.parent  # the README's own cd takes the shell into tmp_path
    r = subprocess.run(["bash", "-c", _reanchor_move(tmp_path)], cwd=elsewhere,
                       capture_output=True, text=True, check=False)
    if "data.old" in have:  # a label already used: nothing moves
        assert r.returncode == 1 and "pick another label" in r.stderr
        assert (tmp_path / "data" / "x").exists() and not (tmp_path / "data.old" / "data").exists()
        return
    assert r.returncode == 0, r.stderr
    for d in have:
        assert not (tmp_path / d).exists() and (tmp_path / f"{d}.old" / "x").read_text() == d
