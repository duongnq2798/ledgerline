"""Build the architecture diagrams in docs/diagrams/ from this one file.

    uv run python docs/diagrams/src/build.py

Every diagram is drawn here by hand on a 4px grid (no auto-layout), in the site's working-paper
palette (site/app/globals.css) with the site's Red Hat fonts embedded, so the SVGs render the
same on GitHub, offline and in any browser. Each diagram is written twice:

- docs/diagrams/<slug>.svg: the file README.md and docs/ARCHITECTURE.md embed;
- docs/diagrams/src/<slug>.html: the same SVG in a page, for review and the diagram checks.

When the architecture changes, edit the diagram's function below and run the script again.
"""

from __future__ import annotations

import base64
import html
import itertools
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs" / "diagrams"
SRC = OUT / "src"
FONTS = ROOT / "site" / "assets" / "fonts"

# Working-paper palette (site/app/globals.css). accent is the site's accent-text tangerine, dark
# enough for 4.5:1 as text; link is the site's verified green, used for public HTTP paths.
PAPER = "#F5F1EA"
SHEET = "#FFFDFA"
INK = "#14110F"
MUTED = "#58514C"
SOFT = "#5D5751"
ACCENT = "#A83A00"
ACCENT_TINT = "#FED8C4"
LINK = "#246E3A"


def ink(a: float) -> str:
    return f"rgba(20,17,15,{a})"


NAME = "'LL Display','Red Hat Display',system-ui,sans-serif"
TEXT = "'LL Text','Red Hat Text',system-ui,sans-serif"
MONO = "'LL Mono','Red Hat Mono',ui-monospace,monospace"

KINDS = {  # fill, stroke, dash
    "focal": (ACCENT_TINT, ACCENT, None),
    "backend": (SHEET, INK, None),
    "store": (ink(0.05), MUTED, None),
    "external": (ink(0.03), ink(0.45), None),
    "input": ("rgba(88,81,76,0.10)", SOFT, None),
    "optional": (ink(0.02), ink(0.45), "4,3"),
}
ARROWS = {"muted": MUTED, "accent": ACCENT, "link": LINK}


def font_css() -> str:
    faces = [
        ("LL Display", "red-hat-display-latin-600-normal.woff", 600),
        ("LL Text", "red-hat-text-latin-500-normal.woff", 500),
        ("LL Mono", "red-hat-mono-latin-500-normal.woff", 500),
    ]
    out = []
    for fam, f, w in faces:
        b64 = base64.b64encode((FONTS / f).read_bytes()).decode()
        out.append(f"@font-face{{font-family:'{fam}';font-weight:{w};font-style:normal;"
                   f"src:url(data:font/woff;base64,{b64}) format('woff');}}")
    return "".join(out)


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def mono_w(text: str, size: float, track: float = 0.06) -> float:
    return len(text) * size * (0.62 + track)


def r4(v: float) -> int:
    return int(-(-v // 4) * 4)


class Diagram:
    def __init__(self, slug: str, w: int, h: int, title: str, desc: str) -> None:
        self.slug, self.w, self.h, self.title, self.desc = slug, w, h, title, desc
        self.layers: dict[str, list[str]] = {k: [] for k in
                                             ("zones", "arrows", "labels", "nodes", "top")}

    # ---- zones -------------------------------------------------------------------------
    def zone(self, x: int, y: int, w: int, h: int, label: str) -> None:
        lw = r4(mono_w(label, 8, 0.14) + 16)
        self.layers["zones"] += [
            (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{ink(0.02)}" '
            f'stroke="{ink(0.28)}" stroke-width="0.8" stroke-dasharray="4,4"/>'),
            f'<rect x="{x + 12}" y="{y - 8}" width="{lw}" height="16" rx="2" fill="{PAPER}"/>',
            (f'<text x="{x + 20}" y="{y + 3}" fill="{SOFT}" font-size="8" font-family="{MONO}" '
            f'letter-spacing="0.14em">{esc(label)}</text>'),
        ]

    # ---- nodes -------------------------------------------------------------------------
    def node(self, x: int, y: int, w: int, h: int, name: str, sub: str | None = None,
             tag: str | None = None, kind: str = "backend") -> None:
        fill, stroke, dash = KINDS[kind]
        d = f' stroke-dasharray="{dash}"' if dash else ""
        sw = "1.2" if kind == "focal" else "1"
        g = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{PAPER}"/>',
             (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" '
             f'stroke="{stroke}" stroke-width="{sw}"{d}/>')]
        cx = x + w / 2
        top = y
        if tag:
            tw = r4(mono_w(tag, 7, 0.1) + 10)
            tc = ACCENT if kind == "focal" else SOFT
            g += [(f'<rect x="{x + 8}" y="{y + 8}" width="{tw}" height="12" rx="2" fill="none" '
                  f'stroke="{tc}" stroke-opacity="0.55" stroke-width="0.8"/>'),
                  (f'<text x="{x + 8 + tw / 2:g}" y="{y + 17}" fill="{tc}" font-size="7" '
                  f'font-family="{MONO}" text-anchor="middle" letter-spacing="0.1em">'
                  f'{esc(tag)}</text>')]
            top = y + 12
        mid = top + (y + h - top) / 2
        if sub:
            g += [(f'<text x="{cx:g}" y="{mid - 1:g}" fill="{INK}" font-size="13" '
                  f'font-weight="600" font-family="{NAME}" text-anchor="middle">{esc(name)}</text>'),
                  (f'<text x="{cx:g}" y="{mid + 14:g}" fill="{MUTED}" font-size="10" '
                  f'font-family="{MONO}" text-anchor="middle">{esc(sub)}</text>')]
        else:
            g.append(f'<text x="{cx:g}" y="{mid + 5:g}" fill="{INK}" font-size="13" '
                     f'font-weight="600" font-family="{NAME}" text-anchor="middle">'
                     f'{esc(name)}</text>')
        self.layers["nodes"].append("<g>" + "".join(g) + "</g>")

    # ---- connectors --------------------------------------------------------------------
    def path(self, pts: list[tuple[float, float]], kind: str = "muted", dashed: bool = False,
             hop: tuple[float, float] | None = None, marker: str | None = "arrow",
             width: float = 1.2) -> None:
        """An orthogonal connector through pts, rounded at each bend (r=8). hop=(x, y): a
        16px bridge on a horizontal segment at that point."""
        r = 8
        d = [f"M {pts[0][0]:g},{pts[0][1]:g}"]
        for i in range(1, len(pts) - 1):
            (x0, y0), (x1, y1), (x2, y2) = pts[i - 1], pts[i], pts[i + 1]
            ax = x1 - r * sign(x1 - x0)
            ay = y1 - r * sign(y1 - y0)
            bx = x1 + r * sign(x2 - x1)
            by = y1 + r * sign(y2 - y1)
            d.append(self._seg(pts[i - 1], (ax, ay), hop))
            d.append(f"Q {x1:g},{y1:g} {bx:g},{by:g}")
            pts[i] = (bx, by)  # the next segment starts after the arc
        d.append(self._seg(pts[-2], pts[-1], hop))
        color = ARROWS[kind]
        dash = ' stroke-dasharray="5,4"' if dashed else ""
        mk = ""
        if marker:
            mid = {"muted": "arrow", "accent": "arrow-accent", "link": "arrow-link"}[kind]
            if marker == "open":
                mid = "arrow-open"
            mk = f' marker-end="url(#{mid})"'
        self.layers["arrows"].append(
            f'<path d="{" ".join(d)}" fill="none" stroke="{color}" stroke-width="{width}"'
            f'{dash}{mk}/>')

    @staticmethod
    def _seg(a: tuple[float, float], b: tuple[float, float],
             hop: tuple[float, float] | None) -> str:
        if hop and a[1] == b[1] == hop[1] and min(a[0], b[0]) < hop[0] < max(a[0], b[0]):
            s = 1 if b[0] > a[0] else -1
            return (f"L {hop[0] - 8 * s:g},{a[1]:g} a 8,8 0 0,{1 if s > 0 else 0} {16 * s},0 "
                    f"L {b[0]:g},{b[1]:g}")
        return f"L {b[0]:g},{b[1]:g}"

    def label(self, cx: float, cy: float, text: str, color: str = SOFT,
              anchor: str = "middle") -> None:
        """An arrow label on an opaque mask, its box centred on (cx, cy)."""
        w = r4(mono_w(text, 9) + 12)
        x = cx - w / 2 if anchor == "middle" else (cx if anchor == "start" else cx - w)
        tx = x + w / 2
        self.layers["labels"] += [
            f'<rect x="{x:g}" y="{cy - 7:g}" width="{w}" height="14" rx="2" fill="{PAPER}"/>',
            (f'<text x="{tx:g}" y="{cy + 3:g}" fill="{color}" font-size="9" font-family="{MONO}" '
            f'text-anchor="middle" letter-spacing="0.06em">{esc(text)}</text>')]

    def note(self, x: float, y: float, lines: list[str], anchor: str = "middle",
             color: str = MUTED, size: float = 10) -> None:
        """Free-standing explanatory text (not on a connector)."""
        out = [(f'<text x="{x:g}" y="{y:g}" fill="{color}" font-size="{size}" '
               f'font-family="{TEXT}" text-anchor="{anchor}">')]
        for i, ln in enumerate(lines):
            out.append(f'<tspan x="{x:g}" dy="{0 if i == 0 else size + 4}">{esc(ln)}</tspan>')
        out.append("</text>")
        self.layers["top"].append("".join(out))

    def raw(self, layer: str, s: str) -> None:
        self.layers[layer].append(s)

    def legend(self, y: int, items: list[tuple[str, str, str]]) -> None:
        """items: (kind, style, text); kind 'node' (style = node kind) or 'line' (style =
        arrow kind, '+dash' for dashed)."""
        g = [(f'<line x1="24" y1="{y - 16}" x2="{self.w - 24}" y2="{y - 16}" stroke="{ink(0.12)}" '
             f'stroke-width="0.8"/>'),
             (f'<text x="24" y="{y + 4}" fill="{SOFT}" font-size="8" font-family="{MONO}" '
             f'letter-spacing="0.14em">LEGEND</text>')]
        x = 96
        for k, style, text in items:
            if k == "node":
                fill, stroke, dash = KINDS[style]
                d = f' stroke-dasharray="{dash}"' if dash else ""
                g.append(f'<rect x="{x}" y="{y - 6}" width="20" height="12" rx="3" fill="{fill}" '
                         f'stroke="{stroke}" stroke-width="1"{d}/>')
            else:
                kind, _, dash = style.partition("+")
                dd = ' stroke-dasharray="5,4"' if dash else ""
                g.append(f'<line x1="{x}" y1="{y}" x2="{x + 20}" y2="{y}" '
                         f'stroke="{ARROWS[kind]}" stroke-width="1.4"{dd}/>')
            g.append(f'<text x="{x + 28}" y="{y + 4}" fill="{MUTED}" font-size="10" '
                     f'font-family="{TEXT}">{esc(text)}</text>')
            x += 28 + int(len(text) * 5.6) + 24
        self.layers["top"].append("".join(g))

    # ---- output ------------------------------------------------------------------------
    def svg(self) -> str:
        s = self.slug
        markers = "".join(
            f'<marker id="{mid}" markerWidth="8" markerHeight="6" refX="7" refY="3" '
            f'orient="auto"><polygon points="0 0, 8 3, 0 6" fill="{c}"/></marker>'
            for mid, c in (("arrow", MUTED), ("arrow-accent", ACCENT), ("arrow-link", LINK)))
        markers += (f'<marker id="arrow-open" markerWidth="8" markerHeight="6" refX="7" refY="3" '
                    f'orient="auto"><polyline points="0 0, 8 3, 0 6" fill="none" '
                    f'stroke="{MUTED}" stroke-width="1.2"/></marker>')
        body = "\n".join("\n".join(self.layers[k]) for k in
                         ("zones", "arrows", "labels", "nodes", "top"))
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" '
                f'width="{self.w}" height="{self.h}" role="img" '
                f'aria-labelledby="{s}-title {s}-desc">\n'
                f'<title id="{s}-title">{esc(self.title)}</title>\n'
                f'<desc id="{s}-desc">{esc(self.desc)}</desc>\n'
                f'<defs><style>{font_css()}</style>{markers}</defs>\n'
                f'<rect width="100%" height="100%" fill="{PAPER}"/>\n{body}\n</svg>\n')

    def write(self) -> None:
        svg = self.svg()
        (OUT / f"{self.slug}.svg").write_text(svg, encoding="utf-8", newline="\n")
        page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(self.title)}</title>
<style>
body {{ margin: 0; padding: 3rem 2rem; background: {PAPER}; color: {INK};
  font-family: {TEXT}; display: flex; justify-content: center; }}
.frame {{ max-width: {self.w}px; width: 100%; }}
.eyebrow {{ font-family: {MONO}; font-size: 0.66rem; letter-spacing: 0.18em;
  text-transform: uppercase; color: {MUTED}; margin: 0 0 0.5rem; }}
h1 {{ font-family: {NAME}; font-weight: 600; font-size: 1.75rem; margin: 0 0 1.5rem; }}
.diagram-container {{ width: 100%; overflow-x: auto; }}
svg {{ width: 100%; min-width: {self.w}px; height: auto; display: block; }}
@media print {{ .diagram-container {{ overflow-x: visible; }} svg {{ min-width: 0; }} }}
</style>
</head>
<body>
<div class="frame">
<p class="eyebrow">Ledgerline · architecture</p>
<h1>{esc(self.title)}</h1>
<div class="diagram-container">
{svg}</div>
</div>
</body>
</html>
"""
        (SRC / f"{self.slug}.html").write_text(page, encoding="utf-8", newline="\n")


def sign(v: float) -> int:
    return (v > 0) - (v < 0)


# ======================================================================================
# 1. System architecture: who talks to whom.
# ======================================================================================
def system_architecture() -> Diagram:
    d = Diagram("system-architecture", 960, 680, "Ledgerline system architecture",
                "The validator generates documents, queries miners, commits to the Bittensor "
                "testnet and publishes round logs that the site, the gateway and any verifier "
                "read.")
    # arrows first
    d.path([(360, 136), (360, 232)], "muted")                       # chain -> validator
    d.label(312, 184, "DRAND PULSE")
    d.path([(440, 232), (440, 136)], "muted")                       # validator -> chain
    d.label(504, 184, "COMMIT, WEIGHTS")
    d.path([(500, 252), (640, 252)], "accent")                      # query
    d.label(570, 236, "8 SIGNED DOCS", ACCENT)
    d.path([(640, 284), (500, 284)], "muted", dashed=True)          # answers
    d.label(570, 300, "SIGNED JSON")
    d.path([(740, 232), (740, 136)], "link")                        # miners -> model APIs
    d.label(800, 184, "IMAGE, PROMPT", LINK)
    d.path([(400, 304), (400, 384)], "muted")                       # validator -> logs
    d.label(452, 344, "ROUND LOG")
    d.path([(300, 420), (220, 420)], "link")                        # logs -> site
    d.label(260, 404, "EVERY 60 S", LINK)
    d.path([(400, 456), (400, 520)], "muted")                       # logs -> gateway
    d.label(448, 488, "ACCURACY")
    d.path([(220, 556), (300, 556)], "link")                        # customer -> gateway
    d.label(260, 540, "UPLOAD", LINK)
    d.path([(500, 556), (764, 556), (764, 304)], "muted")           # gateway -> trusted miners
    d.label(824, 430, "TRUSTED LANE")
    d.path([(130, 304), (130, 384)], "link")                        # verifier -> site data
    d.label(180, 344, "DOWNLOAD LOG", LINK)
    d.path([(130, 232), (130, 100), (300, 100)], "link")            # verifier -> chain
    d.label(216, 84, "CHECK CHAIN", LINK)
    # nodes
    d.node(300, 64, 200, 72, "Bittensor testnet", "netuid 697 · drand", "CHAIN", "external")
    d.node(640, 64, 200, 72, "Vision-model APIs", "Claude Haiku · DeepSeek", "THIRD PARTY",
           "external")
    d.node(40, 232, 180, 72, "Verifier", "ledgerline verify", "ANYONE", "input")
    d.node(300, 232, 200, 72, "Validator", "uid 0 · one round / 30 min", "VALIDATOR", "focal")
    d.node(640, 232, 200, 72, "Miners", "uid 3–14 · POST /extract", "MINERS")
    d.node(40, 384, 180, 72, "Public site", "ledgerlinesubnet.com", "VERCEL")
    d.node(300, 384, 200, 72, "Round logs", ":8100 · self-check stamp", "PUBLIC", "store")
    d.node(40, 520, 180, 72, "Customer", "invoice / receipt image", "ANYONE", "input")
    d.node(300, 520, 200, 72, "Gateway", "POST /v1/extract · :8101", "API")
    d.legend(640, [("node", "focal", "Validator"), ("node", "backend", "Service"),
                   ("node", "store", "Published data"), ("node", "external", "Outside system"),
                   ("node", "input", "Person"), ("line", "accent", "Query"),
                   ("line", "link", "Public HTTP"), ("line", "muted+dash", "Reply")])
    return d


# ======================================================================================
# 2. One round, in time order.
# ======================================================================================
def round_sequence() -> Diagram:
    d = Diagram("round-sequence", 960, 800, "One Ledgerline round, start to verdict",
                "Sequence of one round: the validator reads the drand pulse, sends eight signed "
                "documents to every miner, scores and clusters the answers, commits on chain, "
                "publishes the log two tempos later, and a verifier recomputes it to MATCH.")
    xs = {"chain": 112, "val": 304, "min": 496, "logs": 688, "ver": 880}
    top, bottom = 104, 728
    for x in xs.values():
        d.raw("zones", f'<line x1="{x}" y1="{top}" x2="{x}" y2="{bottom}" stroke="{ink(0.22)}" '
                       f'stroke-width="1" stroke-dasharray="3,3"/>')
    # activation bars
    for x, y0, y1 in ((xs["val"], 144, 540), (xs["min"], 256, 300), (xs["chain"], 400, 488),
                      (xs["logs"], 528, 616), (xs["ver"], 568, 716)):
        d.raw("zones", f'<rect x="{x - 4}" y="{y0}" width="8" height="{y1 - y0}" '
                       f'fill="{ink(0.06)}" stroke="{MUTED}" stroke-width="0.8"/>')
    # opt frame (once per tempo)
    d.raw("zones", f'<rect x="84" y="428" width="248" height="72" rx="4" fill="{ink(0.02)}" '
                   f'stroke="{ink(0.22)}" stroke-width="1"/>'
                   f'<rect x="84" y="428" width="40" height="16" rx="2" fill="{PAPER}" '
                   f'stroke="{ink(0.22)}" stroke-width="1"/>'
                   f'<text x="104" y="440" fill="{MUTED}" font-size="8" font-family="{MONO}" '
                   f'text-anchor="middle" letter-spacing="0.12em">OPT</text>'
                   f'<text x="132" y="440" fill="{MUTED}" font-size="9" font-family="{MONO}" '
                   f'letter-spacing="0.04em">[every third round]</text>')
    v, c, m, lg, ve = xs["val"], xs["chain"], xs["min"], xs["logs"], xs["ver"]
    d.path([(c + 4, 152), (v - 4, 152)], "muted", dashed=True, marker="open")
    d.label((c + v) / 2, 136, "DRAND PULSE")
    d.path([(v + 4, 184), (v + 36, 184), (v + 36, 216), (v + 4, 216)], "muted")
    d.label(v + 92, 200, "SEED → DOCS", anchor="middle")
    d.path([(v + 4, 260), (m - 4, 260)], "link")
    d.label((v + m) / 2, 244, "8 SIGNED DOCS", LINK)
    d.path([(m - 4, 296), (v + 4, 296)], "muted", dashed=True)
    d.label((v + m) / 2, 312, "SIGNED JSON")
    d.path([(v + 4, 336), (v + 36, 336), (v + 36, 368), (v + 4, 368)], "muted")
    d.label(v + 104, 352, "SCORE, CLUSTER")
    d.path([(v - 4, 404), (c + 4, 404)], "muted")
    d.label((c + v) / 2, 388, "COMMIT ROUND")
    d.path([(v - 4, 476), (c + 4, 476)], "muted")
    d.label((c + v) / 2, 460, "SET WEIGHTS")
    d.path([(v + 4, 532), (lg - 4, 532)], "muted", dashed=True, marker="open")
    d.label(600, 516, "LOG, 2 TEMPOS ON")
    d.path([(ve - 4, 572), (lg + 4, 572)], "link")
    d.label((lg + ve) / 2, 556, "DOWNLOAD")
    d.path([(lg + 4, 608), (ve - 4, 608)], "muted", dashed=True)
    d.label((lg + ve) / 2, 624, "LOG + INDEX")
    d.path([(ve - 4, 652), (c + 4, 652)], "link")
    d.label(784, 668, "CHECK CHAIN", LINK)
    d.path([(ve + 4, 684), (ve + 36, 684), (ve + 36, 708), (ve + 4, 708)], "accent")
    d.label(ve - 76, 696, "RECOMPUTE: MATCH", ACCENT)
    # actors
    for key, name, sub, kind in (("chain", "Chain + drand", "testnet 697", "external"),
                                 ("val", "Validator", "uid 0", "focal"),
                                 ("min", "Miners", "uid 3–14", "backend"),
                                 ("logs", "Round logs", ":8100 · site /data", "store"),
                                 ("ver", "Verifier", "anyone", "input")):
        d.node(xs[key] - 80, 40, 160, 64, name, sub, None, kind)
    d.legend(768, [("line", "link", "Request"), ("line", "muted+dash", "Reply or one-way"),
                   ("line", "muted", "Step inside one actor"), ("line", "accent", "Verdict")])
    return d


# ======================================================================================
# 3. Scoring data flow: from a seed to weights on chain.
# ======================================================================================
def scoring_flow() -> Diagram:
    d = Diagram("scoring-flow", 960, 520, "From a seed to weights: the scoring data flow",
                "Data flow of one round: a seed becomes eight documents with exact truth, "
                "miners answer, answers are scored field by field, scores become skill above "
                "an OCR baseline, copies are clustered, and the payout becomes weights on chain "
                "and a public log.")
    xs = [24, 272, 520, 768]   # 4 x 168 wide, 80 apart
    w, y1, y2, h = 168, 72, 312, 72
    # row 1 arrows
    for a, b in itertools.pairwise(xs):
        d.path([(a + w, y1 + 36), (b, y1 + 36)], "muted")
    d.label(232, 92, "RENDER")
    d.label(480, 92, "QUERY")
    d.label(728, 92, "COMPARE")
    # turn from row 1 to row 2
    d.path([(912, y1 + h), (912, 232), (108, 232), (108, y2)], "muted")
    d.label(480, 216, "PER MINER, EVERY ROUND")
    # row 2 arrows
    d.path([(xs[0] + w, y2 + 36), (xs[1], y2 + 36)], "muted")
    d.path([(xs[1] + w, y2 + 36), (xs[2], y2 + 36)], "accent")
    d.label(480, 332, "ONE SHARE", ACCENT)
    d.path([(xs[2] + w, y2 + 36), (xs[3], y2 + 36)], "muted")
    d.label(728, 332, "u16")
    d.label(232, 332, "SKILL")
    nodes1 = [("Seed", "SHAKE256(s_i, pulse)", "INPUT", "input"),
              ("Documents + truth", "8 a round · 4 tiers", "GEN", "backend"),
              ("Miner answers", "signed JSON · capped", "QUERY", "backend"),
              ("Field scores", "doc_acc per document", "SCORE", "backend")]
    notes1 = [["Hash chain value + drand", "pulse: nobody picks it"],
              ["Rendered by Chromium;", "the JSON is the truth"],
              ["Same 8 docs for all,", "20 s timeout"],
              ["0.65 × header", "+ 0.35 × row F1"]]
    for x, (n, s, t, k), nt in zip(xs, nodes1, notes1):
        d.node(x, y1, w, h, n, s, t, k)
        d.note(x + w / 2, y1 + h + 20, nt)
    nodes2 = [("Skill", "EMA above OCR baseline", "SCORE", "backend"),
              ("Clusters", "coldkey · identity · LLR", "MECHANISM", "focal"),
              ("Payout", "40% top + 60% skill³", "PAYOUT", "backend"),
              ("Weights + log", "chain · round-N.json.gz", "OUTPUT", "store")]
    notes2 = [["Skill = lead over the", "validator's own OCR"],
              ["Copies are linked and", "split one share"],
              ["A cluster is paid once,", "at its best member"],
              ["Commit-reveal on chain;", "log public 2 tempos on"]]
    for x, (n, s, t, k), nt in zip(xs, nodes2, notes2):
        d.node(x, y2, w, h, n, s, t, k)
        d.note(x + w / 2, y2 + h + 20, nt)
    d.legend(488, [("node", "input", "Input"), ("node", "backend", "Computation"),
                   ("node", "focal", "Anti-copy step"), ("node", "store", "Output"),
                   ("line", "accent", "Where copies lose")])
    return d


# ======================================================================================
# 4. Gateway user flow: a customer's upload.
# ======================================================================================
def gateway_flow() -> Diagram:
    d = Diagram("gateway-flow", 960, 500, "Gateway: from an upload to JSON",
                "User flow through the public gateway: limits are checked, the image is "
                "cleaned, a trusted miner extracts the fields, the answer is checked, and the "
                "customer gets JSON with that miner's measured accuracy.")
    xs = [24, 216, 408, 600, 792]   # 5 x 144 wide, 48 apart
    w, y, h = 144, 200, 80
    cy = y + 40
    for a, b in itertools.pairwise(xs):
        k = "link" if a == xs[0] else "muted"
        d.path([(a + w, cy), (b, cy)], k)
    # refused (above limits)
    d.path([(288, y), (288, 136)], "muted", dashed=True)
    d.label(240, 168, "OVER LIMIT")
    # vision API (above trusted miner)
    d.path([(660, y), (660, 136)], "link")
    d.label(616, 168, "IMAGE", LINK)
    # fallback to the next trusted miner
    d.path([(720, y + h), (720, 344), (688, 344), (688, y + h)], "muted", dashed=True)
    d.label(704, 360, "FAIL: NEXT")
    # accuracy from logs (above response)
    d.path([(864, 136), (864, y)], "muted")
    d.label(912, 168, "RECORD")
    # response back to the customer
    d.path([(864, y + h), (864, 424), (96, 424), (96, y + h)], "accent")
    d.label(480, 408, "JSON + MEASURED ACCURACY", ACCENT)
    d.node(24, y, w, h, "Customer", "photo or 1-page PDF", "ANYONE", "input")
    d.node(216, y, w, h, "Limits", "size · rate · key · day", "CHECK")
    d.node(408, y, w, h, "Clean image", "EXIF off · ≤ 2048 px", "PREPARE")
    d.node(600, y, w, h, "Trusted miner", "signed request", "MINER", "focal")
    d.node(792, y, w, h, "Check answer", "signature · schema", "CHECK")
    d.node(216, 64, w, 72, "Refused", "no miner call", None, "optional")
    d.node(600, 64, w, 72, "Vision-model API", "Claude Haiku · DeepSeek", None, "external")
    d.node(792, 64, w, 72, "Round logs", "skill · per-field record", None, "store")
    d.note(480, 320, ["Uploads stay in memory;", "never written to disk"])
    d.note(288, 320, ["10 MiB, 10 an hour,", "200 calls a UTC day"])
    d.legend(472, [("node", "input", "Person"), ("node", "backend", "Gateway step"),
                   ("node", "focal", "Miner"), ("node", "store", "Published data"),
                   ("line", "accent", "Answer"), ("line", "muted+dash", "Refusal, retry")])
    return d


# ======================================================================================
# 5. Deployment: what runs where.
# ======================================================================================
def chip(d: Diagram, x: int, y: int, w: int, name: str, tag: str) -> None:
    d.raw("top", f'<rect x="{x}" y="{y}" width="{w}" height="24" rx="4" fill="{ink(0.05)}" '
                 f'stroke="{MUTED}" stroke-width="0.8"/>'
                 f'<text x="{x + 10}" y="{y + 16}" fill="{INK}" font-size="11" font-weight="600" '
                 f'font-family="{NAME}">{esc(name)}</text>'
                 f'<text x="{x + w - 10}" y="{y + 16}" fill="{MUTED}" font-size="9.5" '
                 f'font-family="{MONO}" text-anchor="end">{esc(tag)}</text>')


def host(d: Diagram, x: int, y: int, w: int, h: int, name: str, tag: str, kind: str,
         badge: str | None = None) -> None:
    fill, stroke, dash = KINDS[kind]
    dd = f' stroke-dasharray="{dash}"' if dash else ""
    tw = r4(mono_w(tag, 7, 0.1) + 10)
    g = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{PAPER}"/>'
         f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{stroke}" '
         f'stroke-width="{1.2 if kind == "focal" else 1}"{dd}/>'
         f'<rect x="{x + 8}" y="{y + 8}" width="{tw}" height="12" rx="2" fill="none" '
         f'stroke="{SOFT}" stroke-opacity="0.55" stroke-width="0.8"/>'
         f'<text x="{x + 8 + tw / 2:g}" y="{y + 17}" fill="{SOFT}" font-size="7" '
         f'font-family="{MONO}" text-anchor="middle" letter-spacing="0.1em">{esc(tag)}</text>'
         f'<text x="{x + 16 + tw}" y="{y + 18}" fill="{INK}" font-size="13" font-weight="600" '
         f'font-family="{NAME}">{esc(name)}</text>')
    if badge:
        bw = r4(mono_w(badge, 8, 0.1) + 10)
        g += (f'<rect x="{x + w - 8 - bw}" y="{y + 8}" width="{bw}" height="12" rx="2" '
              f'fill="none" stroke="{SOFT}" stroke-width="0.8"/>'
              f'<text x="{x + w - 8 - bw / 2:g}" y="{y + 17}" fill="{SOFT}" font-size="8" '
              f'font-family="{MONO}" text-anchor="middle">{esc(badge)}</text>')
    d.raw("nodes", "<g>" + g + "</g>")


def deployment() -> Diagram:
    d = Diagram("deployment", 960, 640, "Where Ledgerline runs",
                "Deployment: one shared VPS runs the validator, ten demo miners, the public log "
                "server, the self-check and the gateway under supervisord; the site runs on "
                "Vercel; code ships from GitHub; the chain and the model APIs are outside.")
    d.zone(24, 140, 520, 400, "VPS 77.216.230.5 · SHARED HOST · SUPERVISORD")
    d.zone(600, 140, 336, 140, "VERCEL")
    d.zone(600, 336, 336, 204, "OUTSIDE SERVICES")
    # paths
    d.path([(328, 104), (328, 172)], "link")                       # GitHub -> VPS
    d.label(400, 120, "SSH · GIT ARCHIVE", LINK)
    d.path([(344, 88), (768, 88), (768, 172)], "link")             # GitHub -> Vercel
    d.label(556, 72, "VERCEL CLI", LINK)
    d.path([(640, 224), (504, 224)], "link")                       # site polls :8100
    d.label(572, 208, "HTTP :8100", LINK)
    d.path([(504, 392), (640, 392)], "link")                       # validator -> chain
    d.label(572, 376, "WSS", LINK)
    d.path([(504, 468), (640, 468)], "link")                       # miners -> APIs
    d.label(572, 452, "HTTPS", LINK)
    d.path([(184, 600), (184, 508)], "link")                       # users -> public ports
    d.label(264, 572, "HTTP :8100 :8101", LINK)
    # hosts
    host(d, 24, 32, 320, 72, "GitHub · duongnq2798/ledgerline", "SOURCE", "external")
    chip(d, 40, 68, 104, "main", "MIT")
    chip(d, 152, 68, 176, "CI on Ubuntu", "ruff, pytest")
    host(d, 48, 172, 456, 336, "ledgerline (Python 3.12)", "VM", "focal", "×1")
    rows = [("validator", "validator run"), ("public", "serve-public :8100"),
            ("selfcheck", "recompute → stamp"), ("gateway", "/v1/extract :8101"),
            ("miners", "×10 · :8091–8099, :8102"), ("data/ · public/rounds", "round logs")]
    for i, (n, t) in enumerate(rows):
        chip(d, 64, 212 + i * 40, 424, n, t)
    d.note(276, 476, ["iptables: miner ports answer the host only;",
                      "8100 and 8101 are rate-limited per address"], size=9.5)
    host(d, 640, 172, 280, 88, "Next.js site", "CDN", "backend")
    chip(d, 656, 208, 248, "ledgerlinesubnet.com", "Next 16")
    d.note(780, 250, ["re-reads :8100 every 60 s"], size=9.5)
    host(d, 640, 368, 280, 64, "Bittensor testnet", "CHAIN", "external")
    chip(d, 656, 400, 248, "subtensor", "netuid 697")
    host(d, 640, 448, 280, 64, "Vision-model APIs", "API", "external")
    chip(d, 656, 480, 248, "Claude Haiku · DeepSeek", "2 miners")
    d.node(104, 600, 160, 32, "Miners, judges, users", None, None, "input")
    return d


# ======================================================================================
# 6. Component architecture: the Python package.
# ======================================================================================
def components() -> Diagram:
    d = Diagram("component-architecture", 960, 520, "Inside the ledgerline package",
                "Component dependencies: the validator and recompute import the same document "
                "generator and scorer, so a verifier runs the validator's own scoring code; "
                "miners and the gateway share only the signed protocol.")
    top, bot, h = 72, 312, 72
    # arrows
    d.path([(108, top + h), (108, bot)], "muted")                         # miner -> protocol
    d.path([(312, top + h), (312, bot)], "muted")                         # gateway -> protocol
    d.path([(432, top + 36), (496, top + 36)], "muted")                   # gateway -> validator
    d.label(464, 92, "LOGS")
    d.path([(536, top + h), (536, 232), (336, 232), (336, bot)], "muted")  # validator -> protocol
    d.path([(608, top + h), (608, bot)], "muted")                         # validator -> gen
    d.path([(648, top + h), (648, 248), (812, 248), (812, bot)], "muted",
           hop=(796, 248))                                                # validator -> score
    d.path([(760, top + 36), (680, top + 36)], "muted")                   # recompute -> validator
    d.label(720, 92, "REUSES")
    d.path([(852, top + h), (852, bot)], "accent")                        # recompute -> score
    d.label(904, 228, "SAME CODE", ACCENT)
    d.path([(796, top + h), (796, 272), (652, 272), (652, bot)], "muted")  # recompute -> gen
    # nodes
    d.node(24, top, 168, h, "Miner", "miner · backends/", "SERVE")
    d.node(248, top, 184, h, "Gateway", "gateway/ · /v1/extract", "SERVE")
    d.node(496, top, 184, h, "Validator", "validator/ · loop, query", "RUN")
    d.node(760, top, 176, h, "Recompute", "recompute · verify", "CHECK", "focal")
    d.node(48, bot, 336, h, "protocol", "btauth/1 · sr25519 · caps", "SHARED", "store")
    d.node(520, bot, 168, h, "gen", "seed → docs + truth", "SHARED", "store")
    d.node(744, bot, 192, h, "score", "fields · skill · clusters", "SHARED", "store")
    d.note(216, 412, ["Every request and answer is signed;",
                      "size, depth and row caps"])
    d.note(604, 412, ["Same seed, same bytes", "on any OS (golden tests)"])
    d.note(840, 412, ["Mechanism, payout and the", "SDK's u16 quantization"])
    d.legend(488, [("node", "backend", "Entry point (ledgerline CLI)"),
                   ("node", "focal", "Verifier's entry point"),
                   ("node", "store", "Shared library"),
                   ("line", "accent", "Same scoring code as the validator")])
    return d


def main() -> None:
    SRC.mkdir(parents=True, exist_ok=True)
    for build in (system_architecture, round_sequence, scoring_flow, gateway_flow,
                  deployment, components):
        build().write()
        print("wrote", build.__name__)


if __name__ == "__main__":
    main()
