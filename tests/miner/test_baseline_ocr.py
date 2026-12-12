"""Real OCR on rendered documents: the baseline must be a working, positive floor."""

import statistics

import pytest

from ledgerline.gen.round import render_round
from ledgerline.miner.backends.baseline import BaselineBackend
from ledgerline.schemas import validate
from ledgerline.score.document import score_document

pytestmark = [pytest.mark.ocr, pytest.mark.render, pytest.mark.timeout(600)]
pytest.importorskip("rapidocr")


def test_baseline_floor_on_a_round(renderer):
    docs = render_round(bytes([1]) * 32, renderer)
    b = BaselineBackend()
    scores = []
    for d in docs:
        r = b.extract_sync(d.image, d.plan.schema_id)
        assert validate(d.plan.schema_id, r) == []
        scores.append(score_document(d.plan.schema_id, d.truth, r).doc_acc)
    mean = statistics.fmean(scores)
    print("baseline doc_acc per doc:", [round(s, 3) for s in scores], "mean", round(mean, 3))
    assert 0.15 <= mean <= 0.8  # a floor: clearly positive, clearly beatable
