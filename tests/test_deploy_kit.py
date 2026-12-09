import configparser
import re
from pathlib import Path

import pytest

from ledgerline.cli import check_public_dir
from ledgerline.config import ConfigError, miner_settings, validator_settings, vlm_config
from ledgerline.miner.backends import BACKENDS

ROOT = Path(__file__).resolve().parents[1]
ENV_DIR = ROOT / "deploy" / "env"
MINERS = ("vlm", "vlm-b", "baseline", "random", "prior", "oversize", "copy-1", "copy-2",
          "perturb")  # spec §9: copy x2
ROOT_DIR = "/root/ledgerline"


def conf():
    c = configparser.RawConfigParser(strict=True)
    c.read(ROOT / "deploy" / "supervisord.conf.template")
    return c


def parse_env(path: Path) -> dict[str, str]:
    """Parse the KEY=VALUE lines the way `set -a; . file` would (no quoting, no spaces)."""
    out: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.fullmatch(r"([A-Z][A-Z0-9_]*)=([A-Za-z0-9_./:,+-]*)", line)
        assert m, f"{path.name}: not a plain KEY=VALUE line: {line!r}"
        out[m.group(1)] = m.group(2)
    return out


def test_every_process_is_defined_and_confined():
    c = conf()
    names = {s.split(":", 1)[1] for s in c.sections() if s.startswith("program:")}
    assert names == {"validator", "public"} | {f"miner-{m}" for m in MINERS}
    ports = []
    for s in c.sections():
        if not s.startswith("program:"):
            continue
        cmd, env = c.get(s, "command"), c.get(s, "environment")
        assert f"{ROOT_DIR}/.venv/bin/ledgerline" in cmd
        assert f'HOME="{ROOT_DIR}/home"' in env
        ports += [int(p) for p in re.findall(r"LEDGERLINE_PORT=\"(\d+)\"|--port (\d+)", cmd + env)
                  for p in p if p]
    assert len(ports) == 10 and len(ports) == len(set(ports))
    assert all(not 11000 <= p <= 22999 for p in ports)
    assert c.get("unix_http_server", "file").startswith(f"{ROOT_DIR}/")
    for key in ("logfile", "pidfile", "childlogdir"):
        assert c.get("supervisord", key).startswith(f"{ROOT_DIR}/")


def test_programs_use_known_backends_and_their_own_env_files():
    c = conf()
    for m in MINERS:
        cmd = c.get(f"program:miner-{m}", "command")
        assert f". {ROOT_DIR}/env/miner-{m}.env;" in cmd
        backend = re.search(r"--backend (\S+?)'", cmd).group(1)
        assert backend in BACKENDS
        assert backend == ("copy" if m.startswith("copy") else m)
    assert f". {ROOT_DIR}/env/validator.env;" in c.get("program:validator", "command")
    assert "--port 8100" in c.get("program:public", "command")


def test_env_examples_hold_no_secrets():
    files = list(ENV_DIR.glob("*.env.example"))
    assert {f.name for f in files} == {"validator.env.example", "miner.env.example"}
    for f in files:
        for line in f.read_text().splitlines():
            if line.lstrip().startswith("#"):
                continue
            key, _, value = line.partition("=")
            if re.search(r"(_KEY|MNEMONIC|SECRET|PASSWORD|TOKEN)$", key):
                assert value == "", f"{f.name}: {key} must stay empty"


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


@pytest.mark.parametrize("backend", ["vlm", "vlm-b", "baseline", "copy", "perturb"])
def test_miner_example_loads_through_config(backend):
    env = parse_env(ENV_DIR / "miner.env.example")
    s = miner_settings(env, backend)
    assert s.allowlist
    if backend in ("copy", "perturb"):
        assert s.upstream_url and s.upstream_hotkey
    if backend in ("vlm", "vlm-b"):
        with pytest.raises(ConfigError, match="API_KEY"):  # the user types the key on the VPS
            vlm_config(env)
        assert vlm_config({**env, "LEDGERLINE_VLM_API_KEY": "test"}).json_mode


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
