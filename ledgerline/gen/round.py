"""One round of documents: plan (cheap), truth (cheap), render (needs Chromium)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from ..canon import canonical_json, sha256_hex
from .augment import ALL_TIERS, TIERS, augment
from .doc import DocPlan, TruthDoc
from .families import BUILDERS
from .prng import Stream
from .render import page_width, render_html

K_DEFAULT = 8
DEFECT_RATE = 0.10
# Formulas whose rounds draw from four tiers (clean, scan, camera, hard). Every other formula
# draws from the first three, so rounds published before v5-hard-docs plan exactly as they did.
HARD_TIER_FORMULAS = frozenset({"v5-hard-docs", "v6-service-charge"})
# The schemas a round draws from. plan_round and the photo pool (anchors/pool.py) shuffle these
# tuples, so a change to one re-plans every round and pool already made from it: a new schema
# means a new tuple and a new formula. SCHEMA_IDS (schemas/registry.py) is only what the wire
# accepts.
FAMILIES = ("commercial_invoice.v1", "receipt.v1", "vn_einvoice.v1")
FAMILIES_V2 = ("commercial_invoice.v1", "receipt.v2", "vn_einvoice.v1")
RECEIPT_V2_FORMULAS = frozenset({"v6-service-charge"})


def tiers_for(formula: str | None) -> tuple[str, ...]:
    """The tiers a round of `formula` draws from. None: the newest set (for local checks)."""
    return ALL_TIERS if formula is None or formula in HARD_TIER_FORMULAS else TIERS


def families_for(formula: str | None) -> tuple[str, ...]:
    """The schemas a round of `formula` draws from. None: the newest set (for local checks)."""
    return FAMILIES_V2 if formula is None or formula in RECEIPT_V2_FORMULAS else FAMILIES


def plan_round(seed: bytes, k: int = K_DEFAULT, tiers: tuple[str, ...] = TIERS,
               families: tuple[str, ...] = FAMILIES) -> list[DocPlan]:
    combos = Stream(seed, 0, "round/plan").shuffle([(f, t) for f in families for t in tiers])
    plans = []
    for i in range(k):
        family, tier = combos[i % len(combos)]
        meta = Stream(seed, i, "doc/meta")
        plans.append(DocPlan(seed=seed, doc_idx=i, schema_id=family, tier=tier,
                             variant=meta.uint(3), defective=meta.chance(DEFECT_RATE)))
    return plans


def build_truth(plan: DocPlan) -> TruthDoc:
    return BUILDERS[plan.schema_id](plan)


def doc_id(seed: bytes, idx: int) -> str:
    return hashlib.sha256(b"ledgerline-doc/1" + seed + idx.to_bytes(8, "big")).hexdigest()[:32]


def truth_sha256(truth: dict[str, Any]) -> str:
    return sha256_hex(canonical_json(truth))


@dataclass(frozen=True)
class RenderedDoc:
    doc_id: str
    plan: DocPlan
    truth: dict[str, Any]
    image: bytes
    mime: str
    image_sha256: str
    truth_sha256: str
    stratum: str = "syn"


def render_round(seed: bytes, renderer, k: int = K_DEFAULT, tiers: tuple[str, ...] = TIERS,
                 families: tuple[str, ...] = FAMILIES) -> list[RenderedDoc]:
    out = []
    for plan in plan_round(seed, k, tiers, families):
        td = build_truth(plan)
        png = renderer.render(render_html(td), page_width(td))
        image, mime = augment(png, plan.tier, Stream(seed, plan.doc_idx, "augment"))
        out.append(RenderedDoc(doc_id(seed, plan.doc_idx), plan, td.truth, image, mime,
                               sha256_hex(image), truth_sha256(td.truth)))
    return out
