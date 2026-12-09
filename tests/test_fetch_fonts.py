import hashlib
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location("fetch_fonts", ROOT / "scripts" / "fetch_fonts.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_committed_fonts_match_pins():
    mod = load()
    assert set(mod.SHA256) == set(mod.FILES)
    for name, digest in mod.SHA256.items():
        assert hashlib.sha256((mod.DEST / name).read_bytes()).hexdigest() == digest, name


def test_main_is_offline_when_fonts_present(monkeypatch):
    mod = load()

    def boom(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr(mod.urllib.request, "urlopen", boom)
    assert mod.main() == 0
