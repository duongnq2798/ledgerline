import datetime as dt
import gzip
import json
import subprocess
import sys

import pytest

from ledgerline import cli
from ledgerline import selfcheck as sc
from ledgerline.validator.logs import log_name, publish_due, write_log

NOW = dt.datetime(2026, 12, 12, 12, 0, tzinfo=dt.UTC)


def local_argv(public, i, *_):
    """recompute without --chain (no bittensor on Windows/CI): a real run, real verdict."""
    return [sys.executable, "-m", "ledgerline.cli", "recompute", "--public", str(public),
            "--skip-signatures", "--round", str(i)]


@pytest.fixture
def published(tmp_path, fleet):
    honest = {"vlm": (2, 9102, fleet.Oracle(fleet.truth), ("vali",)),
              "vlmb": (3, 9103, fleet.Oracle(fleet.truth), ("vali",))}
    return fleet.run_rounds(tmp_path, honest).public_dir


def test_chain_command_is_the_judges_command(tmp_path):
    argv = sc.recompute_argv(tmp_path, 7, "test", 697)
    assert argv[1:] == ["-m", "ledgerline.cli", "recompute", "--chain", "--network", "test",
                        "--netuid", "697", "--public", str(tmp_path), "--round", "7"]


def test_a_real_recompute_gives_the_badge_and_a_changed_log_takes_it_away(published, monkeypatch):
    pub = published
    rounds = sc.published(pub)
    i = rounds[-1]
    assert sc.due(pub, NOW)[0] == i
    for k, v in {"LEDGERLINE_PUBLIC_DIR": str(pub), "LEDGERLINE_NETUID": "697",
                 "LEDGERLINE_PUBLIC_URL": "http://203.0.113.7:8100"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(sc, "recompute_argv", local_argv)
    assert cli.main(["selfcheck", "--once"]) == 0  # runs recompute in a subprocess
    c = sc.current_check(pub, i)
    assert c["verdict"] == "MATCH" and c["exit_code"] == 0 and c["attempts"] == 1
    assert c["counts"]["ok"] > 0 and c["counts"]["fail"] == 0
    assert c["counts"]["skip"] == len(c["skipped"]) and c["skipped"]  # listed, never "ok"
    assert c["command"][:2] == ["ledgerline", "recompute"] and c["output"][-1] == "MATCH"
    assert i not in sc.due(pub, NOW)
    page = (pub / "rounds" / f"{sc.stem(i)}.html").read_text()
    assert 'class="MATCH">MATCH (' in page and "Skipped (not counted as passed)" in page
    assert all(name in page for name in c["skipped"])
    assert f"--netuid 697 --public public --round {i}" in page
    assert "U=http://203.0.113.7:8100" in page
    assert f"for n in {' '.join(str(j) for j in rounds if j > i - sc.WINDOW)}; do" in page
    index = (pub / "rounds" / "index.html").read_text()
    assert f'href="{sc.stem(i)}.html"' in index and f'href="{log_name(i)}"' in index

    # The log changes after the check: the result is stale, the badge goes, it is due again.
    path = pub / "rounds" / log_name(i)
    lg = json.loads(gzip.decompress(path.read_bytes()))
    lg["skills"]["vlm"] = 0.5
    path.write_bytes(gzip.compress(json.dumps(lg).encode()))
    assert sc.current_check(pub, i) is None and sc.due(pub, NOW)[0] == i
    sc.write_pages(pub, "", "test", 697)
    assert "not checked yet" in (pub / "rounds" / f"{sc.stem(i)}.html").read_text()


def fake(code=0, out="", err="", exc=None):
    def run(argv, **kw):
        if exc is not None:
            raise exc
        return subprocess.CompletedProcess(argv, code, out, err)
    return run


def one_round(tmp_path, skills=None):
    pub = tmp_path / "public"
    lg = {"version": "ll-round/3", "round": 1, "end_block": 100, "formula": "v4-syn-llr",
          "validator": {"hotkey": "vali", "uid": 0}, "registered": [], "docs": [],
          "miners": [], "skills": skills or {}, "post_state": {"miners": {}}}
    write_log(tmp_path / "rounds", lg)
    publish_due(tmp_path / "rounds", pub, current_block=10**9, tempo=10)
    return pub


@pytest.mark.parametrize("run,verdict,error", [
    (fake(0, "round 1\n  ok   a\nMATCH\n"), "MATCH", None),
    (fake(1, "round 1\n  FAIL a: x\nMISMATCH\n"), "MISMATCH", None),
    (fake(0, "round 1\n  ok   a\n"), None, "exit 0: (no output)"),  # no verdict line
    (fake(1, "MATCH\n"), None, "exit 1: (no output)"),  # exit and line disagree
    (fake(3, "", "error: inconclusive: not on chain yet\n"), None,
     "exit 3: error: inconclusive: not on chain yet"),
    (fake(exc=subprocess.TimeoutExpired("x", 600)), None, "timed out after 600 s"),
])
def test_only_a_real_verdict_makes_a_badge(tmp_path, run, verdict, error):
    pub = one_round(tmp_path)
    c = sc.run_check(pub, 1, ["py", "-m", "ledgerline.cli", "recompute"], code_sha="abc",
                     runner=run, now=lambda: NOW)
    assert (c["verdict"], c["error"]) == (verdict, error)
    cls, text = sc.badge(sc.current_check(pub, 1))
    if verdict is None:
        assert cls == "none" and text.startswith("no verdict yet (attempt 1 of 4")
    else:
        assert cls == verdict and text.startswith(verdict)


def test_no_verdict_is_retried_later_and_then_given_up(tmp_path):
    pub = one_round(tmp_path)
    for k in range(1, sc.MAX_ATTEMPTS + 1):
        c = sc.run_check(pub, 1, ["py"], code_sha="abc", runner=fake(3), now=lambda: NOW)
        assert c["attempts"] == k
        assert sc.due(pub, NOW) == []  # just tried
        later = NOW + dt.timedelta(seconds=sc.RETRY_S)
        assert sc.due(pub, later) == ([1] if k < sc.MAX_ATTEMPTS else [])


def test_round_pages_escape_log_strings(tmp_path):
    pub = one_round(tmp_path, skills={"<script>alert(1)</script>": 0.5})
    sc.write_pages(pub, "", "test", 697)
    page = (pub / "rounds" / f"{sc.stem(1)}.html").read_text()
    assert "<script>" not in page and "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "not checked yet" in page and "U=http://HOST:8100" in page


def test_a_failed_write_gives_one_recompute_not_a_loop(tmp_path, monkeypatch):
    pub = one_round(tmp_path)
    calls, sleeps = [], []
    real = sc.atomic_write

    def run(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, "round 1\nMATCH\n", "")

    def no_check_write(path, data, *a):
        if str(path).endswith(".check.json"):
            raise OSError("disk full")
        return real(path, data, *a)

    monkeypatch.setattr(sc, "atomic_write", no_check_write)
    sc.run_forever(pub, public_url="", network="test", netuid=697, code_sha="abc", poll_s=60.0,
                   runner=run, sleep=sleeps.append, clock=lambda: NOW, max_passes=6)
    assert len(calls) == 1 and sleeps == [60.0] * 6


def test_a_second_page_pass_with_nothing_changed_opens_no_log(published, monkeypatch):
    pub = published
    assert sc.write_pages(pub, "", "test", 697) > 0
    opened, written = [], []
    real_decompress, real_write = gzip.decompress, sc.atomic_write
    monkeypatch.setattr(gzip, "decompress", lambda b: opened.append(1) or real_decompress(b))
    monkeypatch.setattr(gzip, "open", lambda *a, **k: opened.append(1))
    monkeypatch.setattr(sc, "atomic_write", lambda *a: written.append(a[0]) or real_write(*a))
    assert sc.write_pages(pub, "", "test", 697) == 0
    assert opened == [] and written == []


def test_the_shown_command_is_the_judges_with_a_relative_public(tmp_path):
    want = "ledgerline recompute --chain --network test --netuid 697 --public public --round 7"
    assert " ".join(sc.display_command(sc.recompute_argv(tmp_path, 7, "test", 697))) == want
    assert want in sc._download("", 7, [7], "test", 697)
    pub = one_round(tmp_path / "x")
    c = sc.run_check(pub, 1, sc.recompute_argv(pub, 1, "test", 697), code_sha="abc",
                     runner=fake(0, "MATCH\n"), now=lambda: NOW)
    assert " ".join(c["command"]).endswith("--public public --round 1")
    sc.write_pages(pub, "", "test", 697)
    assert str(pub) not in (pub / "rounds" / f"{sc.stem(1)}.html").read_text()


def test_a_malformed_check_file_is_treated_as_absent(tmp_path):
    pub = one_round(tmp_path)
    c = sc.run_check(pub, 1, ["py"], code_sha="abc", runner=fake(0, "MATCH\n"), now=lambda: NOW)
    del c["counts"]
    sc.check_path(pub, 1).write_text(json.dumps(c))
    assert sc.read_check(pub, 1) is None and sc.current_check(pub, 1) is None
    assert sc.due(pub, NOW) == [1]
    assert sc.write_pages(pub, "", "test", 697) > 0  # does not raise
    assert "not checked yet" in (pub / "rounds" / f"{sc.stem(1)}.html").read_text()
