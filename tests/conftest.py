import pytest
from hypothesis import settings

settings.register_profile("ledgerline", deadline=None, max_examples=60)
settings.load_profile("ledgerline")


@pytest.fixture(scope="session")
def renderer():
    from ledgerline.gen.render import Renderer

    with Renderer() as r:
        yield r


def pytest_collection_modifyitems(config, items):
    import importlib.util
    import sys

    if sys.platform != "win32" and importlib.util.find_spec("bittensor") is not None:
        return
    skip = pytest.mark.skip(reason="needs bittensor (extra 'chain'; Linux/macOS only)")
    for item in items:
        if "chain" in item.keywords:
            item.add_marker(skip)
