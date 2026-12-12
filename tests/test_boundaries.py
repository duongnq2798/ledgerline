"""Heavy/optional dependencies must be imported lazily (inside functions)."""

import subprocess
import sys
import textwrap

SCRIPT = textwrap.dedent("""
    import importlib, pkgutil, sys
    import ledgerline
    for m in pkgutil.walk_packages(ledgerline.__path__, "ledgerline."):
        importlib.import_module(m.name)
    heavy = [n for n in ("bittensor", "rapidocr", "onnxruntime", "playwright",
                                   "anthropic", "pypdfium2") if n in sys.modules]
    print(",".join(heavy))
""")


def test_heavy_deps_are_imported_lazily():
    out = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True,
                         check=True)
    assert out.stdout.strip() == ""


def test_network_deps_installed():
    import fastapi  # noqa: F401
    import httpx  # noqa: F401
    import pydantic  # noqa: F401
    import uvicorn  # noqa: F401
