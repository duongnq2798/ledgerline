"""Our mirror must equal what bittensor 11.3.8 submits (normalize after clip)."""

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

pytestmark = pytest.mark.chain
sdk = pytest.importorskip("bittensor.intents.weights")

from ledgerline.score.weights import U16_MAX, chain_u16


@given(st.lists(st.floats(0.0, 1e6, allow_nan=False, allow_infinity=False), min_size=1,
                max_size=40),
       st.integers(1, U16_MAX))
def test_matches_sdk(ws, limit):
    assume(sum(ws) > 0)
    uids = list(range(1, len(ws) + 1))
    floats = list(ws)
    try:
        if limit < U16_MAX:
            floats = sdk.clip_to_max_weight(floats, limit / U16_MAX)
        expected = sdk.normalize(uids, floats)
    except Exception:  # noqa: BLE001 - any SDK refusal must be mirrored
        with pytest.raises(Exception):  # noqa: B017 - SDK and mirror must both refuse
            chain_u16(uids, ws, limit)
        return
    assert chain_u16(uids, ws, limit) == expected
