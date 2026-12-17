# Builds each docs set's page list (its information architecture) from llms.txt, else the
# sitemap (nested sitemaps followed), else the sidebar links captured from the page.
import json, glob, re, urllib.request, urllib.parse
def get(u):
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 research"})
        return urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
    except Exception as e:
        return ""
def sitemap(u, depth=0):
    t = get(u); locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", t)
    if "<sitemapindex" in t and depth < 2:
        out = []
        for l in locs: out += sitemap(l, depth + 1)
        return out
    return locs
for f in sorted(glob.glob("data/*.json")):
    d = json.load(open(f, encoding="utf-8"))
    base = d.get("docs")
    if not base: continue
    lines, src = [], ""
    t = get(urllib.parse.urljoin(base, "/llms.txt"))
    if t and "<html" not in t[:300].lower():
        src = "llms.txt"
        for m in re.finditer(r"^\s*-\s*\[([^\]]+)\]\(([^)]+)\)(?::\s*(.*))?$", t, re.M):
            lines.append(f"{m.group(1)}  <{m.group(2)}>")
        heads = re.findall(r"^#{1,3} (.+)$", t, re.M)
    if not lines:
        locs = sitemap(urllib.parse.urljoin(base, "/sitemap.xml"))
        if locs: src = "sitemap.xml"; lines = locs
    if not lines:
        src = "sidebar"; lines = [f"{x['t']}  <{x['h']}>" for x in (d.get("docsPage") or {}).get("sidebar", [])]
    open(f"ia/{d['slug']}.txt", "w", encoding="utf-8").write(f"# {d['name']} docs, from {src} ({len(lines)} entries)\n" + "\n".join(lines) + "\n")
    print(d["slug"].ljust(14), src.ljust(12), len(lines))
