import pathlib
import sys

from playwright.sync_api import sync_playwright

d = pathlib.Path(sys.argv[1]).resolve()
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width":1600,"height":900}, device_scale_factor=1)
    for name in ["stamp","terminal","flow"]:
        pg.goto((d/f"{name}-1600x900.html").as_uri()); pg.evaluate("document.fonts.ready")
        pg.wait_for_timeout(300)
        print(name, pg.evaluate("[...document.fonts].filter(f=>f.status=='loaded').map(f=>f.family).join(',')"),
              pg.evaluate("[document.documentElement.scrollWidth, document.documentElement.scrollHeight]"))
        pg.screenshot(path=str(d/f"{name}-1600x900.png"))
    b.close()
