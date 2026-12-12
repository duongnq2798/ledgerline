"""Download bundled OFL fonts (Vietnamese coverage) from github.com/google/fonts."""

import hashlib
import os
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


SHA256 = {
    "BeVietnamPro-Regular.ttf": "cd1ef6e9d7db28ad5cdb88a65ccbe693870e60d340b791f349d248342b4fe4c3",
    "BeVietnamPro-Bold.ttf": "7f738fe5c43c8872807b20e2d30d42163618de8a4daf7f48a939adac32c16847",
    "RobotoMono-wght.ttf": "66a80e79d17e4c7cabd162e2916578a4cc08fd19eef6e2a643305eae9c567b2b",
    "NotoSerif-wdth-wght.ttf": "4d8e6761424656867019081a1a01336f3cb086982682698714054fc33f782713",
    "OFL-BeVietnamPro.txt": "6b7f8f73609a25ea78c891e34cf37b06f8a676b7ea986e941e43b009110f2a85",
    "OFL-RobotoMono.txt": "50ab8dd54680d3473f649c9db86fece88434d097c7834475c1c72d2f8c429215",
    "OFL-NotoSerif.txt": "cee9892f9f0cc8fe882c9e9537ee6a89621d86ee7ceaf70b02e2b2b1c25c061a",
}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    DEST.mkdir(parents=True, exist_ok=True)
    for name, rel in FILES.items():
        target = DEST / name
        if target.exists():
            if _sha(target.read_bytes()) != SHA256[name]:
                print(f"MISMATCH {name}: delete it to re-fetch", file=sys.stderr)
                return 1
            print(f"ok {name}")
            continue
        with urllib.request.urlopen(BASE + rel, timeout=60) as r:
            data = r.read()
        if _sha(data) != SHA256[name]:
            print(f"upstream changed {name}: got {_sha(data)}", file=sys.stderr)
            return 1
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, target)
        print(f"wrote {name} ({len(data)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
