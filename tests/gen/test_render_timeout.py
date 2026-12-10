"""Review M1: a hung renderer fails the call instead of blocking the main thread forever."""

import threading
import time

import pytest

from ledgerline.gen.render import RenderThread, RenderTimeout


class SlowRenderer:
    browser_version = "fake"
    release = threading.Event()

    def __enter__(self):
        return self

    def render(self, html, width):
        if html == "hang":
            self.release.wait(10)
        return b"png"

    def __exit__(self, *exc):
        return None


def test_hung_render_times_out_and_wedges_the_thread():
    exits = []
    SlowRenderer.release.clear()
    try:
        rt = RenderThread(call_timeout_s=0.3, factory=SlowRenderer)
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(RenderThread, "_hard_exit", staticmethod(exits.append))
            rt.__enter__()
            assert rt.render("ok", 100) == b"png"
            t0 = time.monotonic()
            with pytest.raises(RenderTimeout, match="0.3s"):
                rt.render("hang", 100)
            assert time.monotonic() - t0 < 5
            with pytest.raises(RenderTimeout, match="wedged"):  # fails fast, does not queue
                rt.render("ok", 100)
            rt.__exit__(None, None, None)
            assert exits == [1]  # supervisord restarts; the stuck worker is never joined
    finally:
        SlowRenderer.release.set()


def test_healthy_renderer_exits_cleanly():
    rt = RenderThread(call_timeout_s=5, factory=SlowRenderer)
    with rt:
        assert rt.browser_version == "fake"
        assert rt.render("ok", 100) == b"png"


def test_wedged_exit_keeps_the_code_of_the_error_in_flight():
    codes = []
    SlowRenderer.release.clear()
    try:
        rt = RenderThread(call_timeout_s=0.2, factory=SlowRenderer,
                          exit_code_for=lambda e: 3 if isinstance(e, KeyError) else 1)
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(RenderThread, "_hard_exit", staticmethod(codes.append))
            rt.__enter__()
            with pytest.raises(RenderTimeout):
                rt.render("hang", 100)
            rt.__exit__(KeyError, KeyError("j"), None)
            rt2 = RenderThread(call_timeout_s=0.2, factory=SlowRenderer)
            rt2.__enter__()
            with pytest.raises(RenderTimeout):
                rt2.render("hang", 100)
            rt2.__exit__(None, None, None)
        assert codes == [3, 1]
    finally:
        SlowRenderer.release.set()


def test_hung_startup_does_not_block_interpreter_exit():
    class HungStart:
        def __enter__(self):
            SlowRenderer.release.wait(10)
            return self

    codes = []
    SlowRenderer.release.clear()
    try:
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(RenderThread, "_hard_exit", staticmethod(codes.append))
            with pytest.raises(RenderTimeout, match="start"):
                RenderThread(call_timeout_s=0.2, factory=HungStart).__enter__()
        assert codes == [1]
    finally:
        SlowRenderer.release.set()


class HungClose(SlowRenderer):
    def __exit__(self, *exc):
        self.release.wait(10)


def test_hung_close_is_bounded_and_logged(caplog):
    """Review Minor 6: Chromium that never closes must not hang the exit. The close is bounded
    by call_timeout_s, logged, and the process leaves without joining the stuck worker."""
    codes = []
    SlowRenderer.release.clear()
    try:
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(RenderThread, "_hard_exit", staticmethod(codes.append))
            t0 = time.monotonic()
            with RenderThread(call_timeout_s=0.3, factory=HungClose) as rt:
                assert rt.render("ok", 100) == b"png"
            assert time.monotonic() - t0 < 5
            keeps_code = RenderThread(call_timeout_s=0.3, factory=HungClose,
                                      exit_code_for=lambda e: 3 if isinstance(e, KeyError) else 1)
            # The error in flight still propagates, and its exit code is kept.
            with pytest.raises(KeyError), keeps_code:
                raise KeyError("j")
        assert codes == [1, 3]
        assert "did not close" in caplog.text
    finally:
        SlowRenderer.release.set()


def test_hung_close_does_not_hang_the_real_process():
    """End to end with the real os._exit: interpreter exit joins executor threads, so a process
    whose Chromium never closes would otherwise never exit."""
    import subprocess
    import sys

    code = (
        "import threading\n"
        "from ledgerline.gen.render import RenderThread\n"
        "class Hung:\n"
        "    browser_version = 'x'\n"
        "    def __enter__(self): return self\n"
        "    def __exit__(self, *e): threading.Event().wait()\n"
        "with RenderThread(call_timeout_s=0.5, factory=Hung):\n"
        "    pass\n"
        "print('unreachable')\n"
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                       timeout=120, check=False)
    assert r.returncode == 1 and "unreachable" not in r.stdout
    assert "did not close" in r.stderr
