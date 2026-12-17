# Builds each docs set's page list (its information architecture) from llms.txt, else the
# sitemap (nested sitemaps followed), else the sidebar links captured from the page.
import glob
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path


def get(u: str) -> str:
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 research"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read().decode("utf-8", "replace")
    except (OSError, ValueError):
        return ""


def sitemap(u: str, depth: int = 0) -> list[str]:
    t = get(u)
    locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", t)
    if "<sitemapindex" in t and depth < 2:
        out: list[str] = []
        for loc in locs:
            out += sitemap(loc, depth + 1)
        return out
    return locs


def main() -> None:
    for f in sorted(glob.glob("data/*.json")):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        base = d.get("docs")
        if not base:
            continue
        lines: list[str] = []
        src = ""
        t = get(urllib.parse.urljoin(base, "/llms.txt"))
        if t and "<html" not in t[:300].lower():
            src = "llms.txt"
            for m in re.finditer(r"^\s*-\s*\[([^\]]+)\]\(([^)]+)\)(?::\s*(.*))?$", t, re.MULTILINE):
                lines.append(f"{m.group(1)}  <{m.group(2)}>")
        if not lines:
            locs = sitemap(urllib.parse.urljoin(base, "/sitemap.xml"))
            if locs:
                src, lines = "sitemap.xml", locs
        if not lines:
            src = "sidebar"
            lines = [f"{x['t']}  <{x['h']}>" for x in (d.get("docsPage") or {}).get("sidebar", [])]
        head = f"# {d['name']} docs, from {src} ({len(lines)} entries)\n"
        Path(f"ia/{d['slug']}.txt").write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
        print(d["slug"].ljust(14), src.ljust(12), len(lines))


if __name__ == "__main__":
    main()
