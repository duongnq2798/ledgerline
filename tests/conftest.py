import pytest
from hypothesis import settings

settings.register_profile("ledgerline", deadline=None, max_examples=60)
settings.load_profile("ledgerline")


@pytest.fixture(scope="session")
def renderer():
    from ledgerline.gen.render import Renderer

    with Renderer() as r:
        yield r
