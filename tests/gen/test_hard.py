"""The hard tier (v5-hard-docs): more line items, look-alike dates and numbers, harsher images,
and nothing changed for the three tiers every earlier formula draws from."""

import io
from collections import Counter

import pytest
from markupsafe import escape
from PIL import Image

from ledgerline.cli import MINER_CHECK_TIERS
from ledgerline.gen.augment import ALL_TIERS, HARD, TIERS, augment
from ledgerline.gen.prng import Stream
from ledgerline.gen.render import render_html
from ledgerline.gen.round import build_truth, plan_round, tiers_for
from ledgerline.schemas import validate
from tests.gen.test_augment import sample_png

SEEDS = [i.to_bytes(2, "big") + bytes(30) for i in range(60)]


def hard_plans():
    return [p for s in SEEDS for p in plan_round(s, 12, ALL_TIERS) if p.tier == HARD]


@pytest.mark.parametrize("formula", ["v1-syn", "v2-syn-photo", "v3-syn-hard", "v4-syn-llr"])
def test_earlier_formulas_keep_three_tiers(formula):
    assert tiers_for(formula) == TIERS


def test_v5_and_local_checks_draw_four_tiers():
    assert tiers_for("v5-hard-docs") == ALL_TIERS == (*TIERS, HARD)
    assert tiers_for(None) == ALL_TIERS
    assert MINER_CHECK_TIERS == ALL_TIERS


def test_three_tier_plans_are_the_default():
    for s in SEEDS[:10]:
        assert plan_round(s) == plan_round(s, 8, TIERS)


def test_four_tiers_are_stratified():
    tiers = Counter(p.tier for p in plan_round(SEEDS[0], 12, ALL_TIERS))
    assert tiers == {t: 3 for t in ALL_TIERS}


def test_hard_pages_are_longer_and_carry_look_alikes():
    plans = hard_plans()
    assert {p.schema_id for p in plans} == {"commercial_invoice.v1", "receipt.v1",
                                            "vn_einvoice.v1"}
    for p in plans:
        td = build_truth(p)
        n = len(td.truth["line_items"])
        assert n >= (12 if p.schema_id == "receipt.v1" else 16)
        assert validate(p.schema_id, td.truth) == []
        v = td.view
        assert v["hard"] is True and v["other_date"] != v["issue_date"]
        assert v["ref_no"] != td.truth["invoice_number"]
        html = render_html(td)
        assert v["other_date"] in html and v["ref_no"] in html


def test_other_tiers_print_no_look_alikes():
    for s in SEEDS[:10]:
        for p in plan_round(s, 12, ALL_TIERS):
            if p.tier != HARD:
                v = build_truth(p).view
                assert not {"hard", "other_date", "ref_no", "other_label"} & v.keys()


def test_hard_image_is_deterministic_smaller_and_often_turned():
    png = sample_png()
    shapes = set()
    for i in range(12):
        a, mime = augment(png, HARD, Stream(bytes(32), i, "aug"))
        assert a == augment(png, HARD, Stream(bytes(32), i, "aug"))[0]
        assert mime == "image/jpeg"
        img = Image.open(io.BytesIO(a))
        img.load()
        assert max(img.size) <= 0.81 * 600 + 1
        shapes.add("wide" if img.width > img.height else "tall")
    assert shapes == {"wide", "tall"}  # 600 x 400 in: some pages come out sideways


def test_golden_truth_v5_unchanged():
    """The four-tier plans and their truth, pinned like tests/golden/truth_v1.json."""
    import json
    import pathlib

    from ledgerline.gen.round import truth_sha256

    golden = json.loads((pathlib.Path(__file__).parents[1] / "golden" / "truth_v5.json")
                        .read_text(encoding="utf-8"))
    assert len(golden) == 3 and all(len(e["docs"]) == 12 for e in golden)
    for entry in golden:
        got = [{"schema_id": p.schema_id, "tier": p.tier, "variant": p.variant,
                "defective": p.defective, "truth_sha256": truth_sha256(build_truth(p).truth)}
               for p in plan_round(bytes.fromhex(entry["seed"]), 12, ALL_TIERS)]
        assert got == entry["docs"]


def test_hard_tables_split_in_two_with_a_carried_forward_line():
    for p in hard_plans():
        td = build_truth(p)
        v, rows = td.view, td.truth["line_items"]
        if p.schema_id == "receipt.v1":
            assert len(v["hard_lines"]) == len(rows)
            continue
        assert [r["no"] for r in v["page1"] + v["page2"]] == list(range(1, len(rows) + 1))
        html = render_html(td)
        assert html.count(v["carried"]) == 2  # carried forward, then brought forward
        assert v["carried_label"] in html and v["brought_label"] in html


def test_hard_descriptions_are_the_whole_printed_text():
    plans = hard_plans()
    longer = sum(any(len(r["description"]) > 45 for r in build_truth(p).truth["line_items"])
                 for p in plans)
    assert longer >= len(plans) // 2
    for p in plans[:12]:
        td = build_truth(p)
        html = render_html(td)
        assert all(escape(r["description"]) in html for r in td.truth["line_items"])


def test_some_hard_receipt_rows_print_faint():
    rows = [r for p in hard_plans() if p.schema_id == "receipt.v1"
            for r in build_truth(p).view["hard_lines"]]
    assert 0.15 < sum(r["faded"] for r in rows) / len(rows) < 0.45
