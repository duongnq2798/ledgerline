"""Download bundled OFL fonts (Vietnamese coverage) from github.com/google/fonts."""

import pathlib
import sys
import urllib.request

BASE = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FILES = {
    "BeVietnamPro-Regular.ttf": "bevietnampro/BeVietnamPro-Regular.ttf",
    "BeVietnamPro-Bold.ttf": "bevietnampro/BeVietnamPro-Bold.ttf",
    "RobotoMono-wght.ttf": "robotomono/RobotoMono%5Bwght%5D.ttf",
    "NotoSerif-wdth-wght.ttf": "notoserif/NotoSerif%5Bwdth,wght%5D.ttf",
    "OFL-BeVietnamPro.txt": "bevietnampro/OFL.txt",
    "OFL-RobotoMono.txt": "robotomono/OFL.txt",
    "OFL-NotoSerif.txt": "notoserif/OFL.txt",
}
DEST = pathlib.Path(__file__).resolve().parents[1] / "ledgerline" / "gen" / "assets" / "fonts"


def main() -> int:
    DEST.mkdir(parents=True, exist_ok=True)
    for name, rel in FILES.items():
        target = DEST / name
        if target.exists():
            print(f"skip {name}")
            continue
        with urllib.request.urlopen(BASE + rel, timeout=60) as r:
            data = r.read()
        target.write_bytes(data)
        print(f"wrote {name} ({len(data)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
