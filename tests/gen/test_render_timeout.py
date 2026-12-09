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
