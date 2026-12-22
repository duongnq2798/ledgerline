"""receipt.v2 (v6-service-charge): some receipts print a service charge, and nothing changes for
receipt.v1 or for the rounds and photo pools that were planned before it."""

import hashlib
import json
import pathlib
import re
from collections import Counter

import pytest

from ledgerline.anchors.pool import plan_pool
from ledgerline.gen.augment import ALL_TIERS
from ledgerline.gen.doc import DocPlan
from ledgerline.gen.lines import pct
from ledgerline.gen.render import page_width, render_html
from ledgerline.gen.round import (
    FAMILIES,
    FAMILIES_V2,
    build_truth,
    families_for,
    plan_round,
    tiers_for,
    truth_sha256,
)
from ledgerline.schemas import validate

V6 = "v6-service-charge"
V1_HTML_SHA256 = "7fe3ab86aed2755559616f389508297f387f68d8dea5aea373bcd6df672f2f13"  # before receipt.v2
OLD = ["v1-syn", "v2-syn-photo", "v3-syn-hard", "v4-syn-llr", "v5-hard-docs"]
RATE = re.compile(r"\((\d+)%\)")


def receipts(schema_id, n=600, defective=False):
    return [build_truth(DocPlan(i.to_bytes(2, "big") + bytes(30), 0, schema_id, "clean", i % 3,
                                defective)) for i in range(n)]


V2 = receipts("receipt.v2")
CHARGED = [td for td in V2 if td.truth["service_charge"] is not None]


@pytest.mark.parametrize("formula", OLD)
def test_earlier_formulas_keep_the_original_families(formula):
    assert families_for(formula) == FAMILIES == ("commercial_invoice.v1", "receipt.v1",
                                                 "vn_einvoice.v1")


def test_v6_and_local_checks_draw_receipt_v2_over_four_tiers():
    assert families_for(V6) == families_for(None) == FAMILIES_V2
    assert FAMILIES_V2 == ("commercial_invoice.v1", "receipt.v2", "vn_einvoice.v1")
    assert tiers_for(V6) == ALL_TIERS


def test_a_plan_keeps_the_original_families_by_default():
    seed = bytes(range(32))
    assert plan_round(seed, 12, ALL_TIERS) == plan_round(seed, 12, ALL_TIERS, FAMILIES)
    v2 = plan_round(seed, 12, ALL_TIERS, FAMILIES_V2)
    assert Counter(p.schema_id for p in v2) == dict.fromkeys(FAMILIES_V2, 4)


def test_a_printed_photo_pool_keeps_its_plan():
    ids = [d.plan.schema_id for d in plan_pool(bytes(range(32)), 6)]
    assert set(ids) == set(FAMILIES) and ids[:3] == ids[3:]


def test_receipt_v1_pages_did_not_change():
    h, n = hashlib.sha256(), 0
    for i in range(20):
        for p in plan_round(i.to_bytes(2, "big") + bytes(30), 12, ALL_TIERS):
            if p.schema_id == "receipt.v1":
                h.update(render_html(build_truth(p)).encode())
                n += 1
    assert (n, h.hexdigest()) == (80, V1_HTML_SHA256)


def test_receipt_v1_never_carries_a_service_charge():
    for td in receipts("receipt.v1", 100):
        assert "service_charge" not in td.truth
        assert "Phí phục vụ" not in (html := render_html(td)) and "Service charge" not in html


def test_two_shop_receipts_in_five_print_a_charge_and_subscriptions_never():
    shops = [td for td in V2 if not td.view["saas"]]
    assert 0.34 < len(CHARGED) / len(shops) < 0.46
    assert not any(td.view["saas"] for td in CHARGED)


def test_the_charge_is_a_rate_of_the_subtotal_and_the_tax_is_charged_on_both():
    rates = {"VND": set(), "USD": set()}
    for td in CHARGED:
        t = td.truth
        rate = int(RATE.search(td.view["service_label"])[1])
        rates[t["currency"]].add(rate)
        assert t["service_charge"] == pct(t["subtotal"], rate)
        if t["tax_total"] is not None:
            tax = int(RATE.search(td.view["tax_label_line"])[1])
            assert t["tax_total"] == pct(t["subtotal"] + t["service_charge"], tax)
    assert rates == {"VND": {5, 10}, "USD": {10, 15, 18, 20}}


def test_every_total_adds_up_with_and_without_tax():
    assert {td.truth["tax_total"] is None for td in CHARGED} == {True, False}
    for td in V2:
        t = td.truth
        assert validate("receipt.v2", t) == [] and t["arithmetic_consistent"] is True
        assert t["subtotal"] + (t["service_charge"] or 0) + (t["tax_total"] or 0) == t["total"]


def test_a_defective_receipt_is_wrong_in_its_total_only():
    for good, bad in zip(V2[:100], receipts("receipt.v2", 100, defective=True), strict=True):
        assert bad.truth["total"] != good.truth["total"]
        assert bad.truth["arithmetic_consistent"] is False
        same = {"total", "arithmetic_consistent"}
        assert ({k: v for k, v in good.truth.items() if k not in same}
                == {k: v for k, v in bad.truth.items() if k not in same})


def test_the_page_prints_the_charge_between_subtotal_and_tax():
    for td in CHARGED[:60]:
        v, html = td.view, render_html(td)
        assert v["service_label"].startswith(("Phí phục vụ (", "Service charge ("))
        row = f'<td>{v["service_label"]}</td><td class="num">{v["service"]}</td>'
        assert html.index(v["subtotal_label"]) < html.index(row) < html.index(v["total_label"])
        if v["tax_total"] is not None:
            assert html.index(row) < html.index(v["tax_label_line"])
        assert page_width(td) == 576


def test_golden_truth_v6_unchanged():
    golden = json.loads((pathlib.Path(__file__).parents[1] / "golden" / "truth_v6.json")
                        .read_text(encoding="utf-8"))
    assert len(golden) == 3 and all(len(e["docs"]) == 12 for e in golden)
    for entry in golden:
        got = [{"schema_id": p.schema_id, "tier": p.tier, "variant": p.variant,
                "defective": p.defective, "truth_sha256": truth_sha256(build_truth(p).truth)}
               for p in plan_round(bytes.fromhex(entry["seed"]), 12, ALL_TIERS, FAMILIES_V2)]
        assert got == entry["docs"]
