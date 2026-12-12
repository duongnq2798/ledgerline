"""The private photo-anchor pool (spec §8): documents generated from a secret master seed with the
pinned generator, their ground truth, and the pages the operator prints and photographs.

Everything in a pool directory is private until a document retires (spec §7): the master seed,
and per document its seed, salt and ground truth. Before that only `truth_commit` is published,
and it is salted, so a guessed answer cannot be confirmed against it.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..canon import canonical_json, sha256_hex
from ..gen.doc import DocPlan
from ..gen.prng import Stream
from ..gen.render import page_width, render_html
from ..gen.round import DEFECT_RATE, build_truth
from ..schemas import SCHEMA_IDS
from ..validator.state import atomic_write
from .printing import photo_guide, print_pdf

MANIFEST_VERSION = "ll-anchor-manifest/1"
POOL_DOCS = 40
COHORT_DOCS = 8  # documents exposed together until they retire (schedule.py)
VARIANTS = 3  # layout variants per family (DocPlan.variant)
PRINT_SCALE = 2  # device pixel ratio: a 1240 px page renders at 2480 px, A4 at 300 dpi
SEED_FILE = "master_seed.bin"
MANIFEST = "manifest.json"
PAGES = "pages"
PDF = "print.pdf"
GUIDE = "PHOTO_GUIDE.md"


def derive(master: bytes, what: str, idx: int = 0) -> bytes:
    """A 32-byte value bound to the master seed, a purpose and a document index."""
    if not isinstance(master, bytes) or len(master) != 32:
        raise ValueError("the master seed must be exactly 32 bytes")
    return hashlib.sha256(b"ledgerline-anchor/1\x00" + what.encode() + b"\x00" + master
                          + idx.to_bytes(4, "big")).digest()


def pool_id(master: bytes) -> str:
    return "pool-" + derive(master, "pool").hex()[:12]


def truth_commit(salt: bytes, truth: dict[str, Any]) -> str:
    """The published commitment to a document's ground truth, salted so it is hiding."""
    return sha256_hex(b"ledgerline-anchor-truth/1" + salt + canonical_json(truth))


@dataclass(frozen=True)
class PoolDoc:
    doc_id: str
    page: int  # 1-based position in print.pdf
    cohort: int
    plan: DocPlan
    salt: bytes


def plan_pool(master: bytes, n: int = POOL_DOCS) -> list[PoolDoc]:
    """n documents spread evenly over the families and layout variants, in cohorts of
    COHORT_DOCS consecutive documents. Document k has family k mod 3 and variant (k div 3) mod 3
    in seeded orders, so any 3 consecutive documents cover every family and any 9 every
    (family, variant). Every document is printed clean: the camera is the photo stratum's
    difficulty."""
    if not 1 <= n <= 1000:
        raise ValueError("a pool holds 1..1000 documents")
    fams = Stream(master, 0, "anchors/families").shuffle(SCHEMA_IDS)
    variants = Stream(master, 0, "anchors/variants").shuffle(range(VARIANTS))
    out = []
    for k in range(n):
        family, variant = fams[k % len(fams)], variants[(k // len(fams)) % VARIANTS]
        seed = derive(master, "seed", k)
        defective = Stream(seed, 0, "anchors/defective").chance(DEFECT_RATE)
        out.append(PoolDoc(derive(master, "doc", k).hex()[:16], k + 1, k // COHORT_DOCS,
                           DocPlan(seed, 0, family, "clean", variant, defective),
                           derive(master, "salt", k)))
    return out


def build_pool(root: Path, master: bytes, renderer, generator: dict[str, Any],
               n: int = POOL_DOCS) -> tuple[Path, dict[str, Any]]:
    """Render the pool into root/<pool_id>/ and return (that directory, the manifest).

    Writes master_seed.bin and manifest.json (mode 600), pages/<doc_id>.png (the rendered
    pages, used to match photos), print.pdf (one document per A4 page, in page order) and
    PHOTO_GUIDE.md. Refuses an existing non-empty directory: a pool is never rebuilt over
    pages that may already be printed. `renderer` renders at PRINT_SCALE."""
    pid = pool_id(master)
    out = Path(root) / pid
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} already holds a pool; a pool is never rebuilt over "
                              "pages that may already be printed")
    docs, pngs = [], []
    for d in plan_pool(master, n):
        td = build_truth(d.plan)
        png = renderer.render(render_html(td), page_width(td))
        atomic_write(out / PAGES / f"{d.doc_id}.png", png)
        pngs.append(png)
        docs.append({"doc_id": d.doc_id, "page": d.page, "cohort": d.cohort,
                     "schema_id": d.plan.schema_id, "variant": d.plan.variant,
                     "defective": d.plan.defective, "seed": d.plan.seed.hex(),
                     "salt": d.salt.hex(), "truth": td.truth,
                     "truth_commit": truth_commit(d.salt, td.truth),
                     "page_sha256": sha256_hex(png)})
    manifest = {"version": MANIFEST_VERSION, "pool_id": pid,
                "generator": {**generator, "print_scale": PRINT_SCALE}, "docs": docs}
    atomic_write(out / SEED_FILE, master, 0o600)
    atomic_write(out / MANIFEST, canonical_json(manifest), 0o600)
    atomic_write(out / PDF, print_pdf(pngs))
    atomic_write(out / GUIDE, photo_guide(pid, n).encode("utf-8"))
    return out, manifest


@dataclass(frozen=True)
class ManifestDoc:
    doc_id: str
    page: int
    cohort: int
    plan: DocPlan
    salt: bytes
    truth: dict[str, Any]
    truth_commit: str
    page_sha256: str


@dataclass(frozen=True)
class Manifest:
    pool_id: str
    generator: dict[str, Any]
    docs: tuple[ManifestDoc, ...]

    def doc(self, doc_id: str) -> ManifestDoc:
        for d in self.docs:
            if d.doc_id == doc_id:
                return d
        raise KeyError(doc_id)


def load_manifest(pool_dir: Path) -> Manifest:
    """Read and check a pool's private manifest. Every document's ground truth is regenerated
    from its seed with the code running now and must equal the stored one, so a pool is never
    used under a generator that would have printed something else. Raises ValueError."""
    p = Path(pool_dir) / MANIFEST
    try:
        m = json.loads(p.read_bytes())
        if m.get("version") != MANIFEST_VERSION:
            raise ValueError(f"unknown manifest version {m.get('version')!r}")
        docs = []
        for e in m["docs"]:
            plan = DocPlan(bytes.fromhex(e["seed"]), 0, e["schema_id"], "clean",
                           int(e["variant"]), bool(e["defective"]))
            salt = bytes.fromhex(e["salt"])
            if build_truth(plan).truth != e["truth"]:
                raise ValueError(f"document {e['doc_id']}: the generator running now does not "
                                 "reproduce its ground truth (pinned generator: "
                                 f"{m['generator'].get('code_sha')})")
            if truth_commit(salt, e["truth"]) != e["truth_commit"]:
                raise ValueError(f"document {e['doc_id']}: truth_commit does not match")
            docs.append(ManifestDoc(e["doc_id"], int(e["page"]), int(e["cohort"]), plan, salt,
                                    e["truth"], e["truth_commit"], e["page_sha256"]))
    except (OSError, KeyError, TypeError, AttributeError) as e:
        raise ValueError(f"{p}: unreadable pool manifest ({type(e).__name__}: {e})") from e
    if len({d.doc_id for d in docs}) != len(docs) or not docs:
        raise ValueError(f"{p}: no documents, or a doc_id twice")
    return Manifest(m["pool_id"], dict(m["generator"]), tuple(docs))
