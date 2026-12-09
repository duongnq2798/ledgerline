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
