# tests/validator/test_lock.py
"""Review I4: one validator process per data dir."""

import os
import subprocess
import sys
import textwrap

import pytest

from ledgerline.cli import main
from ledgerline.validator.lock import DataDirLock, DataDirLocked


def test_second_holder_is_refused_until_release(tmp_path):
    a = DataDirLock(tmp_path / "data")
    a.acquire()
    try:
        with pytest.raises(DataDirLocked, match="another ledgerline validator") as e:
            DataDirLock(tmp_path / "data").acquire()
        assert str(os.getpid()) in str(e.value)  # the holder is named
    finally:
        a.release()
    with DataDirLock(tmp_path / "data"):  # free again
        pass
    a.release()  # idempotent


HOLD = textwrap.dedent("""
    import sys, time
    from ledgerline.validator.lock import DataDirLock
    lock = DataDirLock(sys.argv[1])
    lock.acquire()
    print("held", flush=True)
    time.sleep(60)
""")


def _holder(data_dir):
    p = subprocess.Popen([sys.executable, "-c", HOLD, str(data_dir)], stdout=subprocess.PIPE,
                         text=True)
    assert p.stdout.readline().strip() == "held"
    return p


def _kill(p):
    """Kill the holder and, on Windows, its child: a venv launcher may sit in between, and
    killing only the launcher leaves the real process holding the lock (a source of flakes)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True,
                       check=False)
    p.kill()
    p.wait()


def test_lock_held_by_another_process_and_freed_when_it_dies(tmp_path):
    p = _holder(tmp_path / "data")
    try:
        # (the pid is the holder's; on Windows a venv launcher may sit between us and it)
        with pytest.raises(DataDirLocked, match=r"\(pid [0-9]+\)"):
            DataDirLock(tmp_path / "data").acquire()
    finally:
        _kill(p)  # no clean release: the OS drops the lock, the file stays (not stale)
    assert (tmp_path / "data" / ".lock").exists()
    with DataDirLock(tmp_path / "data"):
        pass


@pytest.mark.parametrize("argv", [["validator", "run", "--once"], ["validator", "run"],
                                  ["validator", "init"]])
def test_cli_refuses_a_second_validator_with_exit_2(tmp_path, monkeypatch, capsys, argv):
    for k in list(os.environ):
        if k.startswith("LEDGERLINE_"):
            monkeypatch.delenv(k)
    monkeypatch.setenv("LEDGERLINE_WALLET_HOTKEY", "vali")
    monkeypatch.setenv("LEDGERLINE_NETUID", "1")
    monkeypatch.setenv("LEDGERLINE_DATA_DIR", str(tmp_path / "data"))
    p = _holder(tmp_path / "data")
    try:
        # Exits before the wallet or chain is touched (bittensor is not even imported here).
        assert main(argv) == 2
    finally:
        _kill(p)
    err = capsys.readouterr().err
    assert "another ledgerline validator process" in err and str(tmp_path / "data") in err
