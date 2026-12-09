import copy

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ledgerline.gen.doc import DocPlan
from ledgerline.gen.families import BUILDERS
from ledgerline.schemas import SCHEMA_IDS, get_path, get_schema
from ledgerline.score.document import score_document

SEED = bytes(range(32))


def truth_for(fam, seed=SEED, idx=0):
    return BUILDERS[fam](DocPlan(seed, idx, fam, "clean", 0, False)).truth


def set_path(obj, path, value):
    *parents, leaf = path.split(".")
    for p in parents:
        obj = obj[p]
    obj[leaf] = value


def corrupt(f, v):
    """A wrong, schema-valid value for field f whose ground truth is v."""
    if v is None:
        return {"amount": 1, "quantity": 1, "date": "2000-01-01", "id": "X", "text": "zzzz",
                "bool": True, "enum": f.enum[0] if f.enum else None}[f.type]
    if f.type in ("amount", "quantity"):
        return v + 1
    if f.type == "date":
        return "2000-01-01" if v != "2000-01-01" else "2000-01-02"
    if f.type == "id":
        return v + "9"
    if f.type == "text":
        return "zz" + v[::-1]
    if f.type == "bool":
        return not v
    return next(e for e in f.enum if e != v)


@pytest.mark.parametrize("fam", SCHEMA_IDS)
def test_perfect_prediction_scores_one(fam):
    t = truth_for(fam)
    s = score_document(fam, t, copy.deepcopy(t))
    assert s.valid and s.doc_acc == 1.0 and s.header == 1.0 and s.f1_rows == 1.0


def test_string_amount_invalidates_document():
    t = truth_for("vn_einvoice.v1")
    pred = copy.deepcopy(t)
    pred["total"] = "1.250.000"
    s = score_document("vn_einvoice.v1", t, pred)
    assert not s.valid and s.doc_acc == 0.0 and s.reason


def test_float_amount_invalidates_document():
    t = truth_for("commercial_invoice.v1")
    pred = copy.deepcopy(t)
    pred["line_items"][0]["amount"] = float(pred["line_items"][0]["amount"])
    assert score_document("commercial_invoice.v1", t, pred).doc_acc == 0.0


@pytest.mark.parametrize("pred", [None, [1, 2], "total: 5", 42])
def test_non_object_prediction_is_invalid(pred):
    t = truth_for("receipt.v1")
    assert not score_document("receipt.v1", t, pred).valid


def test_unknown_key_is_invalid():
    t = truth_for("receipt.v1")
    assert not score_document("receipt.v1", t, {**t, "notes": "hi"}).valid


def test_critical_field_weighs_more():
    t = truth_for("commercial_invoice.v1")
    wrong_total = copy.deepcopy(t)
    wrong_total["total"] += 1
    wrong_sub = copy.deepcopy(t)
    wrong_sub["subtotal"] += 1
    fam = "commercial_invoice.v1"
    assert score_document(fam, t, wrong_total).doc_acc < score_document(fam, t, wrong_sub).doc_acc


def test_empty_prediction_is_valid_but_low():
    t = truth_for("commercial_invoice.v1")
    s = score_document("commercial_invoice.v1", t, {})
    assert s.valid and 0.0 <= s.doc_acc < 0.65 and s.f1_rows == 0.0


@given(seed=st.binary(min_size=32, max_size=32), fam=st.sampled_from(SCHEMA_IDS), data=st.data())
def test_fixing_a_header_field_never_lowers_score(seed, fam, data):
    t = truth_for(fam, seed)
    header = get_schema(fam).header
    picks = data.draw(st.lists(st.integers(0, len(header) - 1), min_size=1, max_size=6, unique=True))
    pred = copy.deepcopy(t)
    for i in picks:
        set_path(pred, header[i].path, corrupt(header[i], get_path(t, header[i].path)))
    before = score_document(fam, t, pred)
    assert before.valid
    for i in picks:
        set_path(pred, header[i].path, get_path(t, header[i].path))
        after = score_document(fam, t, pred)
        assert after.doc_acc >= before.doc_acc
        before = after
    assert before.doc_acc == 1.0


def test_fixing_a_line_field_raises_score():
    t = truth_for("commercial_invoice.v1")
    pred = copy.deepcopy(t)
    pred["line_items"][0]["amount"] += 1
    pred["line_items"][0]["hs_code"] += "9"
    worse = score_document("commercial_invoice.v1", t, pred).doc_acc
    pred["line_items"][0]["amount"] -= 1
    assert score_document("commercial_invoice.v1", t, pred).doc_acc > worse
