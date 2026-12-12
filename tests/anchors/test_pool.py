import io
import json
import re
from collections import Counter

import pytest
from PIL import Image

from ledgerline.anchors.pool import (
    COHORT_DOCS,
    GUIDE,
    MANIFEST,
    PAGES,
    PDF,
    SEED_FILE,
    build_pool,
    derive,
    load_manifest,
    plan_pool,
    pool_id,
    truth_commit,
)
from ledgerline.anchors.printing import photo_guide, print_pdf
from ledgerline.gen.round import build_truth
from ledgerline.schemas import SCHEMA_IDS

MASTER = bytes(range(32))  # a throwaway test seed


class FakeRenderer:
    """Stands in for Chromium at the print scale: a white page twice the requested width."""

    def __init__(self) -> None:
        self.widths: list[int] = []

    def render(self, html: str, width: int) -> bytes:
        self.widths.append(width)
        return _png(2 * width, 1600)


def _png(w: int, h: int) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, format="PNG")
    return buf.getvalue()


def _pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page\b(?!s)", pdf))


def test_pool_is_spread_evenly_over_families_variants_and_cohorts():
    docs = plan_pool(MASTER, 40)
    fam = Counter(d.plan.schema_id for d in docs)
    assert set(fam) == set(SCHEMA_IDS) and max(fam.values()) - min(fam.values()) <= 1
    combo = Counter((d.plan.schema_id, d.plan.variant) for d in docs)
    assert len(combo) == 9 and set(combo.values()) <= {4, 5}
    assert Counter(d.cohort for d in docs) == {c: COHORT_DOCS for c in range(5)}
    for c in range(5):  # every cohort mixes all families
        assert {d.plan.schema_id for d in docs if d.cohort == c} == set(SCHEMA_IDS)
    assert [d.page for d in docs] == list(range(1, 41))
    assert {d.plan.tier for d in docs} == {"clean"}
    assert len({d.doc_id for d in docs}) == 40 and len({d.plan.seed for d in docs}) == 40


def test_pool_is_a_function_of_the_master_seed():
    a = plan_pool(MASTER, 40)
    assert a == plan_pool(MASTER, 40)
    other = plan_pool(bytes(31) + b"\x01", 40)
    assert {d.doc_id for d in a}.isdisjoint({d.doc_id for d in other})
    assert pool_id(MASTER).startswith("pool-") and pool_id(MASTER) != pool_id(bytes(32))
    with pytest.raises(ValueError, match="32 bytes"):
        derive(b"short", "seed")


def test_truth_commit_is_salted_and_binding():
    truth = build_truth(plan_pool(MASTER, 1)[0].plan).truth
    c = truth_commit(b"\x01" * 32, truth)
    assert c == truth_commit(b"\x01" * 32, json.loads(json.dumps(truth)))
    assert c != truth_commit(b"\x02" * 32, truth)  # same truth, other salt: unlinkable
    assert c != truth_commit(b"\x01" * 32, {**truth, "total": -1})


def test_build_pool_writes_the_private_pool(tmp_path):
    r = FakeRenderer()
    out, manifest = build_pool(tmp_path, MASTER, r, {"code_sha": "abc"}, n=4)
    assert out == tmp_path / pool_id(MASTER)
    assert (out / SEED_FILE).read_bytes() == MASTER
    m = json.loads((out / MANIFEST).read_bytes())
    assert m == manifest and m["pool_id"] == pool_id(MASTER)
    assert m["generator"] == {"code_sha": "abc", "print_scale": 2}
    for d, p in zip(m["docs"], plan_pool(MASTER, 4), strict=True):
        assert (d["doc_id"], d["page"], d["cohort"]) == (p.doc_id, p.page, p.cohort)
        assert d["truth"] == build_truth(p.plan).truth
        assert d["truth_commit"] == truth_commit(p.salt, d["truth"])
        assert (out / PAGES / f"{d['doc_id']}.png").is_file()
    assert len(r.widths) == 4
    pdf = (out / PDF).read_bytes()
    assert pdf.startswith(b"%PDF") and _pages(pdf) == 4
    guide = (out / GUIDE).read_text(encoding="utf-8")
    assert pool_id(MASTER) in guide and "12 photos in total" in guide


def test_build_pool_never_overwrites_a_pool(tmp_path):
    build_pool(tmp_path, MASTER, FakeRenderer(), {}, n=1)
    with pytest.raises(FileExistsError, match="never rebuilt"):
        build_pool(tmp_path, MASTER, FakeRenderer(), {}, n=1)


def test_load_manifest_round_trips_and_refuses_a_changed_generator(tmp_path):
    out, manifest = build_pool(tmp_path, MASTER, FakeRenderer(), {"code_sha": "abc"}, n=2)
    m = load_manifest(out)
    assert m.pool_id == manifest["pool_id"] and [d.page for d in m.docs] == [1, 2]
    assert m.doc(m.docs[1].doc_id) is m.docs[1]
    bad = json.loads((out / MANIFEST).read_bytes())
    bad["docs"][0]["truth"]["invoice_number"] = "EDITED"
    (out / MANIFEST).write_bytes(json.dumps(bad).encode())
    with pytest.raises(ValueError, match="does not reproduce its ground truth"):
        load_manifest(out)


def test_print_pdf_is_one_a4_page_per_document_and_fits_tall_pages():
    pdf = print_pdf([_png(2480, 6000), _png(1152, 1400)])
    assert _pages(pdf) == 2
    assert pdf.count(b"/MediaBox [ 0 0 595.2 841.92 ]") == 2  # A4 at 300 dpi
    with pytest.raises(ValueError, match="no pages"):
        print_pdf([])


def test_photo_guide_covers_the_shots_framing_and_hand_over():
    text = photo_guide("pool-x", 40)
    for needle in ("120 photos in total", "Flat and straight on", "20-30 degrees", "Fold the page",
                   "hard shadow", "all four corners", "Only that page in the photo",
                   "`photos/`", ".heic", "Most Compatible", "Do not send them through",
                   "contact.html"):
        assert needle in text, needle
    assert len(text.splitlines()) < 60  # one page


@pytest.mark.render
def test_anchors_build_cli_renders_pages_at_print_scale(tmp_path, capsys):
    from ledgerline.cli import main
    from ledgerline.gen.render import page_width

    assert main(["anchors", "build", "--out", str(tmp_path), "--docs", "2"]) == 0
    printed = capsys.readouterr().out
    (out,) = [p for p in tmp_path.iterdir() if p.is_dir()]
    assert f"pool {out.name}: 2 documents" in printed and "never commit" in printed
    m = load_manifest(out)  # ground truth regenerates under this code
    for d in m.docs:
        td = build_truth(d.plan)
        with Image.open(out / PAGES / f"{d.doc_id}.png") as img:
            assert img.width == 2 * page_width(td)
    assert _pages((out / PDF).read_bytes()) == 2
    assert "seed" not in printed.lower()


def test_anchors_build_refuses_a_tracked_directory(capsys):
    from ledgerline.cli import main

    assert main(["anchors", "build", "--out", "docs/anchors"]) == 2
    assert "must never be committed" in capsys.readouterr().err
