"""HTML rendering (Jinja2) and rasterization (Playwright Chromium)."""

from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path
from typing import Self
from urllib.parse import urlparse

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .doc import TruthDoc

log = logging.getLogger(__name__)

_HERE = Path(__file__).parent
FONT_DIR = _HERE / "assets" / "fonts"
FONT_FILES = ("BeVietnamPro-Regular.ttf", "BeVietnamPro-Bold.ttf", "RobotoMono-wght.ttf",
              "NotoSerif-wdth-wght.ttf")
ORIGIN = "https://ledgerline.invalid"
_ENV = Environment(
    loader=FileSystemLoader(_HERE / "templates"),
    autoescape=select_autoescape(enabled_extensions=("html", "j2"), default_for_string=True),
)
_FACES = "['16px BVP', 'bold 16px BVP', '16px Mono', '16px Serif']"
_FONT_LOAD_JS = (f"async () => {{ await Promise.all({_FACES}.map(f => document.fonts.load(f)));"
                 " await document.fonts.ready; return true; }")
_FONT_CHECK_JS = f"() => {_FACES}.every(f => document.fonts.check(f))"


def page_width(td: TruthDoc) -> int:
    if td.plan.schema_id.startswith("receipt.") and not td.view.get("saas"):
        return 576
    return 1240


def render_html(td: TruthDoc) -> str:
    name = td.plan.schema_id.split(".")[0] + ".html.j2"
    return _ENV.get_template(name).render(v=td.view, variant=td.plan.variant)


def _font_bytes() -> dict[str, bytes]:
    missing = [n for n in FONT_FILES if not (FONT_DIR / n).exists()]
    if missing:
        raise RuntimeError(f"fonts missing {missing}: run `uv run python scripts/fetch_fonts.py`")
    return {n: (FONT_DIR / n).read_bytes() for n in FONT_FILES}


def font_pack_hash() -> str:
    h = hashlib.sha256()
    for name, data in _font_bytes().items():
        h.update(name.encode())
        h.update(hashlib.sha256(data).digest())
    return h.hexdigest()


class Renderer:
    """One headless Chromium page, reused for every document. `scale` is the device pixel
    ratio: 1 for round documents, 2 for the printed photo-anchor pool (a 1240 px page becomes
    2480 px, A4 at 300 dpi)."""

    def __init__(self, scale: int = 1) -> None:
        self.scale = scale

    def __enter__(self) -> Self:
        from playwright.sync_api import sync_playwright

        self._fonts = _font_bytes()
        self._html = ""
        self.blocked: list[str] = []
        self._pw = sync_playwright().start()
        try:
            self._browser = self._pw.chromium.launch()
            self.browser_version: str = str(self._browser.version)
            self._page = self._browser.new_page(device_scale_factor=self.scale)
            # Playwright consults routes in reverse registration order: the catch-all
            # registered first only sees requests the origin route below does not take.
            self._page.route("**/*", self._block)
            self._page.route(f"{ORIGIN}/**", self._serve)
        except BaseException:
            self._pw.stop()
            raise
        return self

    def _block(self, route) -> None:
        self.blocked.append(route.request.url)
        route.abort()

    def _serve(self, route) -> None:
        path = urlparse(route.request.url).path
        font = path[len("/fonts/"):] if path.startswith("/fonts/") else None
        if path == "/doc":
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=self._html)
        elif font in self._fonts:
            route.fulfill(status=200, content_type="font/ttf", body=self._fonts[font])
        else:
            route.fulfill(status=404, body="")

    def render(self, html: str, width: int) -> bytes:
        self._html = html
        self._page.set_viewport_size({"width": width, "height": 800})
        self._page.goto(f"{ORIGIN}/doc", wait_until="load")
        self._page.evaluate(_FONT_LOAD_JS)
        if not self.fonts_loaded():
            raise RuntimeError("bundled fonts failed to load")
        return self._page.screenshot(full_page=True, type="png", animations="disabled")

    def fonts_loaded(self) -> bool:
        return bool(self._page.evaluate(_FONT_CHECK_JS))

    def __exit__(self, *exc) -> None:
        try:
            self._browser.close()
        finally:
            self._pw.stop()


class RenderTimeout(RuntimeError):
    """The dedicated renderer thread did not answer in time (a hung Chromium)."""


class RenderThread:
    """A `Renderer` confined to one dedicated thread for its whole lifetime.

    Sync Playwright marks its event loop as *running* in whichever thread drives it (every sync
    call sets it via `asyncio._set_running_loop`), so in that thread `asyncio.run()` raises and
    any library that drives its own loop there may break. The validator needs `asyncio.run` for
    its miner queries, so every Playwright call (start, render, stop) runs on a single worker
    thread here, and callers in other threads only hand work to it. Same `render(html, width)`
    interface as `Renderer`, so `render_round(seed, RenderThread())` works unchanged.
    """

    browser_version: str = ""
    # A hung Chromium must fail the round (and count toward the validator's consecutive-failure
    # escalation) instead of blocking the main thread forever. Generous: one render is ~1 s.
    call_timeout_s: float = 120.0

    def __init__(self, call_timeout_s: float | None = None, factory=None,
                 exit_code_for=None) -> None:
        # exit_code_for(exc_in_flight) -> process exit code used if the thread is wedged at
        # exit, so a permanent error already propagating keeps its code (default 1).
        self._exit_code_for = exit_code_for or (lambda exc: 1)
        if call_timeout_s is not None:
            self.call_timeout_s = call_timeout_s
        self._factory = factory or Renderer
        self._wedged = False

    # Replaced in tests. A wedged worker cannot be stopped, and interpreter exit joins it, so
    # the only way to let supervisord restart us is to leave without joining.
    _hard_exit = staticmethod(os._exit)

    def __enter__(self) -> Self:
        from concurrent.futures import ThreadPoolExecutor
        from concurrent.futures import TimeoutError as FutureTimeout

        self._ex = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ledgerline-render")
        try:
            self._r = self._ex.submit(self._factory().__enter__).result(
                timeout=self.call_timeout_s)
        except FutureTimeout:
            # Chromium never started and its worker cannot be stopped; interpreter exit would
            # join it forever, so leave now (supervisord restarts).
            self._ex.shutdown(wait=False, cancel_futures=True)
            self._hard_exit(1)  # never returns in production
            raise RenderTimeout(f"renderer did not start within {self.call_timeout_s:g}s") \
                from None
        except BaseException:
            self._ex.shutdown(wait=False)
            raise
        self.browser_version = self._r.browser_version
        return self

    def _call(self, fn, *args):
        from concurrent.futures import TimeoutError as FutureTimeout

        if self._wedged:
            raise RenderTimeout("renderer thread is wedged by an earlier timeout")
        fut = self._ex.submit(fn, *args)
        try:
            return fut.result(timeout=self.call_timeout_s)
        except FutureTimeout:
            self._wedged = True  # the single worker is stuck; later calls would only queue
            raise RenderTimeout(f"renderer did not answer within {self.call_timeout_s:g}s") \
                from None

    def render(self, html: str, width: int) -> bytes:
        return self._call(self._r.render, html, width)

    def fonts_loaded(self) -> bool:
        return self._call(self._r.fonts_loaded)

    @property
    def blocked(self) -> list[str]:
        return self._call(lambda: list(self._r.blocked))

    def __exit__(self, exc_type=None, exc=None, tb=None) -> None:
        """Close Chromium on its thread, bounded by `call_timeout_s` (review Minor 6).

        A worker that is wedged (by an earlier call, or by this close timing out) can never
        be joined, and interpreter exit joins executor threads, so "log and continue" would
        hang the process at exit. Instead it logs and leaves at once, with the exit code
        `main` would return for the error in flight (`exit_code_for`); supervisord restarts
        it with a fresh renderer.
        """
        if not self._wedged:
            try:
                self._call(self._r.__exit__, None, None, None)
            except RenderTimeout:
                log.error("renderer did not close within %gs: exiting without joining its "
                          "thread", self.call_timeout_s)
            finally:
                if not self._wedged:
                    self._ex.shutdown(wait=True)  # idle worker: returns at once
            if not self._wedged:
                return
        self._ex.shutdown(wait=False, cancel_futures=True)
        self._hard_exit(self._exit_code_for(exc))  # never returns in production
