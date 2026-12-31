"""Test pages for the local score: fresh ones drawn with Chromium, as a round draws them, or the
few sample pages that come with the repository and need no browser."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from ..canon import sha256_hex
from ..gen.round import (
    RenderedDoc,
    doc_id,
    families_for,
    plan_round,
    render_round,
    tiers_for,
    truth_sha256,
)

LIST = Path(__file__).with_name("pages.json")


def sample_pages(root: Path) -> list[RenderedDoc]:
    """The pages of published rounds that the site shows, with their exact truth
    (scripts/start_pages.py). A round sends PNG or JPEG, so the stored WebP is sent as JPEG."""
    from PIL import Image

    out = []
    for p in json.loads(LIST.read_text(encoding="utf-8")):
        seed, k = bytes.fromhex(p["seed"]), p["doc_index"]
        plan = plan_round(seed, 8, tiers_for(p["formula"]), families_for(p["formula"]))[k]
        buf = io.BytesIO()
        with Image.open(root / p["image"]) as im:
            im.convert("RGB").save(buf, "JPEG", quality=92)
        image = buf.getvalue()
        out.append(RenderedDoc(doc_id(seed, k), plan, p["truth"], image, "image/jpeg",
                               sha256_hex(image), truth_sha256(p["truth"])))
    return out


class NoBrowser(Exception):
    """Chromium cannot draw pages here. `missing`: it is only not downloaded yet."""

    def __init__(self, why: str, missing: bool) -> None:
        super().__init__(why)
        self.missing = missing


def fresh_pages(seed: bytes, n: int = 8) -> list[RenderedDoc]:
    """n new documents, drawn as the newest rounds draw them. Raises NoBrowser."""
    from playwright.sync_api import Error as BrowserError

    from ..gen.render import Renderer

    try:
        with Renderer() as r:  # closed before the queries start a loop of their own
            return render_round(seed, r, k=n, tiers=tiers_for(None), families=families_for(None))
    except BrowserError as e:
        text = str(e)
        if "Executable doesn't exist" in text:
            raise NoBrowser("Chromium is not downloaded", True) from None
        if "missing dependencies" in text or "shared libraries" in text:
            raise NoBrowser("Chromium needs system libraries that are not installed", False) from None
        raise NoBrowser(f"Chromium did not start ({type(e).__name__})", False) from None


def get_chromium(run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> bool:
    """Download Playwright's headless Chromium into the user's cache. No root, no system change."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("LEDGERLINE_")}
    try:
        return run([sys.executable, "-m", "playwright", "install", "--only-shell", "chromium"],
                   env=env, check=False).returncode == 0
    except OSError:
        return False
