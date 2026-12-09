import io
import json
import pathlib
from collections import Counter

import pytest
from PIL import Image

from ledgerline.canon import sha256_hex
from ledgerline.gen.round import (
    DEFECT_RATE,
    build_truth,
    doc_id,
    plan_round,
    render_round,
    truth_sha256,
)

SEED = bytes(range(32))
GOLDEN = pathlib.Path(__file__).parents[1] / "golden" / "truth_v1.json"


def test_plan_round_deterministic_and_stratified():
    plans = plan_round(SEED)
    assert plans == plan_round(SEED)
    assert len(plans) == 8
    fams = Counter(p.schema_id for p in plans)
    tiers = Counter(p.tier for p in plans)
    assert len(fams) == 3 and min(fams.values()) >= 2
    assert len(tiers) == 3 and min(tiers.values()) >= 2
    assert [p.doc_idx for p in plans] == list(range(8))


def test_plan_round_cycles_when_k_exceeds_combos():
    assert len(plan_round(SEED, 12)) == 12


def test_defect_rate():
    plans = [p for i in range(300) for p in plan_round(i.to_bytes(2, "big") + bytes(30))]
    rate = sum(p.defective for p in plans) / len(plans)
    assert abs(rate - DEFECT_RATE) < 0.04


def test_doc_id_and_hash():
    assert len(doc_id(SEED, 0)) == 32 and doc_id(SEED, 0) != doc_id(SEED, 1)
    t = build_truth(plan_round(SEED)[0]).truth
    assert truth_sha256(t) == truth_sha256(json.loads(json.dumps(t)))


def test_golden_truth_unchanged():
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert len(golden) == 3 and all(len(e["docs"]) == 8 for e in golden)
    for entry in golden:
        seed = bytes.fromhex(entry["seed"])
        got = [
            {"schema_id": p.schema_id, "tier": p.tier, "variant": p.variant,
             "defective": p.defective, "truth_sha256": truth_sha256(build_truth(p).truth)}
            for p in plan_round(seed, 8)
        ]
        assert got == entry["docs"]


@pytest.mark.render
def test_render_round(renderer):
    docs = render_round(SEED, renderer, k=3)
    assert len(docs) == 3
    for d in docs:
        assert d.image_sha256 == sha256_hex(d.image)
        assert d.mime == ("image/png" if d.plan.tier == "clean" else "image/jpeg")
        Image.open(io.BytesIO(d.image)).load()
        assert d.stratum == "syn"


@pytest.mark.render
def test_rendered_requests_fit_the_miner_cap_with_headroom(renderer):
    """Review I7: the miner's ~4 MiB request cap is derived from the largest rendered image
    (protocol.models.MAX_IMAGE_BYTES). Two full rounds must stay far below it."""
    import hashlib

    from ledgerline.miner.server import MAX_REQUEST_BYTES
    from ledgerline.protocol.models import MAX_IMAGE_BYTES, build_request, to_body

    docs = [d for s in (b"cap-a", b"cap-b")
            for d in render_round(hashlib.sha256(s).digest(), renderer)]
    biggest = max(len(d.image) for d in docs)
    assert biggest * 8 < MAX_IMAGE_BYTES  # >= 8x headroom over what we render
    body = max(len(to_body(build_request(d.plan.schema_id, d.image, d.mime, "ab" * 16)))
               for d in docs)
    assert body * 8 < MAX_REQUEST_BYTES
