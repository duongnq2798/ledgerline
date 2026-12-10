import copy

import pytest

from ledgerline.gen.round import build_truth, plan_round
from ledgerline.miner.backends.adversarial import perturb_result
from ledgerline.schemas import get_schema
from ledgerline.score.fingerprint import (
    LINE_FIELD,
    canonical_value,
    field_digests,
    field_names,
    fingerprint,
)

PLANS = plan_round(b"\x07" * 32, 9)  # every family x tier at least once


@pytest.mark.parametrize("plan", PLANS, ids=lambda p: f"{p.schema_id}-{p.tier}")
def test_perturbations_do_not_change_the_fingerprint(plan):
    truth = build_truth(plan).truth
    p = perturb_result(plan.schema_id, copy.deepcopy(truth))
    p["line_items"] = list(reversed(p.get("line_items") or []))  # order-invariant scoring
    assert fingerprint(plan.schema_id, p) == fingerprint(plan.schema_id, truth)
    assert field_digests(plan.schema_id, p) == field_digests(plan.schema_id, truth)


def test_a_real_difference_changes_the_fingerprint():
    plan = PLANS[0]
    truth = build_truth(plan).truth
    wrong = copy.deepcopy(truth)
    wrong["total"] = truth["total"] + 1
    assert fingerprint(plan.schema_id, wrong) != fingerprint(plan.schema_id, truth)
    names = field_names(plan.schema_id)
    a, b = field_digests(plan.schema_id, truth), field_digests(plan.schema_id, wrong)
    assert [n for n, x, y in zip(names, a, b) if x != y] == ["total"]


def test_field_names_are_header_paths_then_line_items():
    spec = get_schema("receipt.v1")
    assert field_names("receipt.v1") == tuple(f.path for f in spec.header) + (LINE_FIELD,)
    assert len(field_digests("receipt.v1", {})) == len(field_names("receipt.v1"))


def test_canonical_values():
    spec = {f.path: f for f in get_schema("receipt.v1").header}
    line = {f.path: f for f in get_schema("receipt.v1").line}
    assert canonical_value(spec["seller.name"], "  ") is None
    assert canonical_value(spec["seller.address"], "12  LÊ  LỢI") == canonical_value(
        spec["seller.address"], "12 lê lợi")  # every text field is casefolded
    assert canonical_value(spec["invoice_number"], "#ab-01") == "AB-01"
    assert canonical_value(line["quantity"], 2) == canonical_value(line["quantity"], 2.0004) == 2000
    assert canonical_value(line["quantity"], 2.001) == 2001
    assert canonical_value(line["quantity"], 1e308) == repr(1e308)
    assert canonical_value(spec["total"], 125000) == 125000
