import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ledgerline.schemas import get_schema
from ledgerline.score.lineitems import MIN_SIM, row_sim, score_rows

FIELDS = get_schema("commercial_invoice.v1").line
ROWS = [
    {"description": "Cotton T-shirts, knitted", "hs_code": "6109.10", "quantity": 1200,
     "unit_price": 350, "amount": 420000},
    {"description": "Men's denim trousers", "hs_code": "6203.42", "quantity": 300,
     "unit_price": 1250, "amount": 375000},
    {"description": "LED panel lights 40W", "hs_code": "9405.11", "quantity": 2.5,
     "unit_price": 900, "amount": 2250},
]
SPAM = {"description": "zzz"}


def test_perfect():
    r = score_rows(FIELDS, ROWS, ROWS)
    assert (r.f1, r.precision, r.recall) == (1.0, 1.0, 1.0)
    assert [(i, j) for i, j, _ in r.matched] == [(0, 0), (1, 1), (2, 2)]


def test_order_invariant():
    assert score_rows(FIELDS, ROWS, list(reversed(ROWS))).f1 == 1.0


def test_both_empty_is_perfect():
    assert score_rows(FIELDS, [], None).f1 == 1.0


def test_one_side_empty_is_zero():
    assert score_rows(FIELDS, ROWS, []).f1 == 0.0
    assert score_rows(FIELDS, [], ROWS).f1 == 0.0


def test_spam_rows_lower_precision():
    r = score_rows(FIELDS, ROWS, ROWS + [SPAM] * 10)
    assert r.recall == 1.0
    assert r.precision == pytest.approx(3 / 13)
    assert r.f1 == pytest.approx(6 / 16)


def test_missing_row_lowers_recall():
    r = score_rows(FIELDS, ROWS, ROWS[:2])
    assert r.precision == 1.0 and r.recall == pytest.approx(2 / 3)


def test_one_wrong_field_is_partial_credit():
    pred = [dict(ROWS[0], amount=1), ROWS[1], ROWS[2]]
    assert row_sim(FIELDS, ROWS[0], pred[0]) == pytest.approx(0.8)
    assert score_rows(FIELDS, ROWS, pred).f1 == pytest.approx(2 * 2.8 / 6)


def test_below_min_sim_is_unmatched():
    pred = [{"description": ROWS[0]["description"]}]
    assert row_sim(FIELDS, ROWS[0], pred[0]) < MIN_SIM
    r = score_rows(FIELDS, ROWS[:1], pred)
    assert r.f1 == 0.0 and r.matched == ()


def test_merged_rows_get_at_most_one_match():
    merged = {"description": ROWS[0]["description"] + " " + ROWS[1]["description"],
              "hs_code": "6109.10", "quantity": 1500, "unit_price": None, "amount": 795000}
    assert score_rows(FIELDS, ROWS[:2], [merged]).recall <= 0.5


# Robustness: predicted rows are untrusted miner JSON.

def test_non_dict_pred_rows_count_as_wrong():
    r = score_rows(FIELDS, ROWS, ["junk", 3, None, [1, 2]])
    assert r.f1 == 0.0 and r.matched == ()


def test_wrong_typed_values_count_as_wrong_not_crash():
    bad = {"description": [1], "hs_code": {"x": 1}, "quantity": "12", "unit_price": 1.5,
           "amount": True}
    assert row_sim(FIELDS, ROWS[0], bad) == 0.0
    assert score_rows(FIELDS, ROWS[:1], [bad]).f1 == 0.0


def test_non_list_pred_rows_count_as_empty():
    assert score_rows(FIELDS, ROWS, 42).f1 == 0.0
    assert score_rows(FIELDS, ROWS, {"description": "x"}).f1 == 0.0


_JSON_VALUE = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False, allow_infinity=False)
    | st.text(max_size=40),
    lambda inner: st.lists(inner, max_size=3) | st.dictionaries(st.text(max_size=8), inner, max_size=3),
    max_leaves=8,
)
_PRED_ROW = st.one_of(
    _JSON_VALUE,
    st.dictionaries(st.sampled_from([f.path for f in FIELDS]), _JSON_VALUE, max_size=6),
)


@settings(max_examples=300, deadline=None)
@given(st.lists(_PRED_ROW, max_size=6))
def test_arbitrary_pred_rows_never_crash_and_scores_are_bounded(pred_rows):
    r = score_rows(FIELDS, ROWS, pred_rows)
    assert 0.0 <= r.f1 <= 1.0
    assert 0.0 <= r.precision <= 1.0
    assert 0.0 <= r.recall <= 1.0
