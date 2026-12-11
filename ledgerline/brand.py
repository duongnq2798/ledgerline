"""Ledgerline's "audit ledger" brand for the pages the Python services render: the gateway's
upload, result and error pages, the self-check's round pages and the validator's leaderboard page
(spec 2026-12-11 §4, §7). The colour tokens are the public site's (site/app/globals.css;
tests/test_brand.py keeps the two equal). Fonts are system stacks: these pages load nothing, and
the gateway's CSP is default-src 'none'. Callers escape every value they put in a body."""

from __future__ import annotations

import html
from collections.abc import Sequence
from typing import Any

SITE_URL = "https://ledgerline-subnet.vercel.app"  # the public site (Plan 6 Task 9); "" shows no link
SITE_LABEL = "Public site"

TOKENS: dict[str, dict[str, str]] = {
    "dark": {
        "ink": "#0E100F",
        "ink-raised": "#151816",
        "paper": "#ECE8DF",
        "paper-2": "rgba(236, 232, 223, 0.68)",
        "paper-3": "rgba(236, 232, 223, 0.50)",
        "rule": "rgba(236, 232, 223, 0.09)",
        "rule-strong": "rgba(236, 232, 223, 0.42)",
        "verified": "#7FD6A8",
        "mismatch": "#FF6B6B",
        "pending": "#E8B55B",
    },
    "light": {
        "ink": "#F6F3EC",
        "ink-raised": "#FFFFFF",
        "paper": "#151816",
        "paper-2": "rgba(21, 24, 22, 0.70)",
        "paper-3": "rgba(21, 24, 22, 0.64)",
        "rule": "rgba(21, 24, 22, 0.10)",
        "rule-strong": "rgba(21, 24, 22, 0.50)",
        "verified": "#1E7A4C",
        "mismatch": "#B42318",
        "pending": "#8A5A00",
    },
}

_SERIF = 'ui-serif,"Iowan Old Style",Georgia,serif'
_SANS = 'system-ui,-apple-system,"Segoe UI",Roboto,sans-serif'
_MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"


def _vars(theme: str) -> str:
    return "".join(f"--{k}:{v};" for k, v in TOKENS[theme].items())


CSS = (
    f":root{{color-scheme:dark;{_vars('dark')}}}"
    f"@media (prefers-color-scheme:light){{:root{{color-scheme:light;{_vars('light')}}}}}"
    "*{box-sizing:border-box}"
    "html{background:var(--ink);color:var(--paper)}"
    f"body{{font:16px/1.6 {_SANS};max-width:64rem;margin:0 auto;padding:0 1rem 3rem}}"
    "header{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;"
    "gap:.5rem 1.5rem;padding:1rem 0;margin-bottom:2rem;border-bottom:1px solid var(--rule)}"
    ".brand{display:inline-flex;align-items:center;gap:.5rem;font-weight:600}"
    "nav{display:flex;flex-wrap:wrap;gap:.25rem 1.25rem;font-size:.9375rem}"
    "nav a{color:var(--paper-2)}"
    f"h1{{font:400 2.25rem/1.15 {_SERIF};letter-spacing:-.01em;margin:0 0 1rem}}"
    "h2{font-size:1.25rem;font-weight:600;line-height:1.3;margin:2.5rem 0 .75rem}"
    "p{max-width:70ch}"
    "a{color:inherit;text-decoration-color:var(--rule-strong);text-underline-offset:.2em}"
    "a:hover{text-decoration-color:currentColor}"
    ":focus-visible{outline:2px solid var(--paper);outline-offset:3px}"
    f"code,pre{{font-family:{_MONO};font-size:.9em;font-variant-numeric:tabular-nums}}"
    "pre{background:var(--ink-raised);border:1px solid var(--rule);"
    "border-left:3px solid var(--verified);border-radius:6px;padding:1rem;overflow:auto}"
    ".scroll{overflow:auto;border-top:1px solid var(--rule-strong)}"
    "table{border-collapse:collapse;width:100%;font-size:.9375rem}"
    "td,th{padding:.5rem .75rem;border-bottom:1px solid var(--rule);text-align:left;"
    "vertical-align:baseline;white-space:nowrap}"
    "th{color:var(--paper-2);font-weight:500}"
    f".n{{text-align:right;font-family:{_MONO};font-variant-numeric:tabular-nums}}"
    ".muted{color:var(--paper-2)}"
    ".banner{border:1px dashed var(--pending);border-radius:6px;padding:.75rem 1rem}"
    ".err{color:var(--mismatch)}"
    ".MATCH{color:var(--verified)}.MISMATCH{color:var(--mismatch)}.none{color:var(--pending)}"
    f".stamp{{display:inline-grid;gap:.125rem;margin:.5rem 0 1.5rem;padding:.625rem 1rem .75rem;"
    "border:2px solid currentColor;border-radius:6px;outline:1px solid currentColor;"
    f"outline-offset:3px;font-family:{_MONO};text-transform:uppercase;letter-spacing:.06em;"
    "line-height:1.2;transform:rotate(-6deg)}"
    ".stamp b{font-size:1.5rem;font-weight:600;letter-spacing:.1em}"
    ".stamp small{font-size:.8125rem}.stamp small+b+small{text-transform:none}"
    "select,input,button{font:inherit}"
    "select,input[type=file]{background:var(--ink-raised);color:var(--paper);"
    "border:1px solid var(--rule-strong);border-radius:6px;padding:.4rem .6rem}"
    "button{background:var(--paper);color:var(--ink);border:0;border-radius:999px;"
    "padding:.55rem 1.4rem;font-weight:600;cursor:pointer}"
    ".mark-mid{fill:var(--verified)}"
)

# Three rules of a ledger page on a 16-unit grid, the middle one shorter and verified-green: the
# same geometry as site/components/Mark.tsx and site/app/icon.svg.
MARK_SVG = (
    '<svg width="20" height="20" viewBox="0 0 16 16" aria-hidden="true" focusable="false">'
    '<rect x="2" y="2" width="12" height="2" fill="currentColor"/>'
    '<rect class="mark-mid" x="2" y="7" width="8" height="2"/>'
    '<rect x="2" y="12" width="12" height="2" fill="currentColor"/></svg>'
)


def esc(x: Any) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def stamp(i: int, cls: str, sha: str) -> str:
    """The stamp: round, verdict word, short sha256 of the log (its rounds/index.json entry).
    `cls` is selfcheck.badge's class: MATCH, MISMATCH, or none (shown as NOT CHECKED)."""
    word = cls if cls in ("MATCH", "MISMATCH") else "NOT CHECKED"
    cls = cls if cls in ("MATCH", "MISMATCH") else "none"
    return (f'<p class="stamp {cls}"><small>Round {int(i)}</small><b>{word}</b>'
            f"<small>sha256 {esc(sha[:8])}</small></p>")


def page(title: str, body: str, nav: Sequence[tuple[str, str]] = ()) -> str:
    """A whole page. `title` and the nav's (href, label) pairs are escaped here; `body` is HTML
    the caller built with every value in it escaped."""
    links = "".join(f'<a href="{esc(h)}">{esc(t)}</a>' for h, t in nav)
    if SITE_URL:
        links += f'<a href="{esc(SITE_URL)}">{esc(SITE_LABEL)}</a>'
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{esc(title)}</title><style>{CSS}</style></head><body>"
        f'<header><span class="brand">{MARK_SVG}Ledgerline</span><nav>{links}</nav></header>'
        f"<main>{body}</main></body></html>"
    )
