"""`ledgerline miner-check`: score your own miner before you register it.

It renders a fresh round of generated documents, sends them to your miner's URL exactly as
the validator does (same request body, same btauth request signature, same per-miner
concurrency and timeout), checks the signed answers and scores them with the validator's own
judge. Nothing goes on chain and nothing is published. See docs/mining.md.
"""

from __future__ import annotations

import secrets
from collections.abc import Sequence

import httpx

from .gen.round import RenderedDoc
from .protocol.auth import RequestSigner
from .protocol.models import build_request, to_body
from .protocol.signing import verify_response
from .validator.judge import Judgement, Verify, judge
from .validator.query import Target, run_queries
from .validator.randomness import derive_request_id

TIMEOUT_S = 20.0  # the live validator's per-request timeout (round logs: query.timeout_s)
PER_MINER = 2  # requests in flight per miner, as the live validator sends them

# What a failure reason usually means for someone setting up a miner.
HINTS = {
    "connect": "nothing answered at that URL: is the miner running, and is the port open?",
    "timeout": f"no answer within {TIMEOUT_S:.0f} s: the model is too slow, or the miner is stuck",
    "http_401": "the miner refused the request signature: check LEDGERLINE_ALLOWLIST and that "
                "--miner-hotkey is the miner's own hotkey",
    "http_403": "the signing hotkey is not in the miner's LEDGERLINE_ALLOWLIST",
    "http_422": "the miner refused the request: most often its code does not know the schema "
                "(receipt.v2 needs current code; --formula sends an earlier formula's documents)",
    "http_500": "the miner's model backend failed: read the traceback in the miner's log; usual "
                "causes are a model that is too slow, a bad or expired API key, no credit left, or "
                "the provider's rate limit",
    "http_503": "the miner is overloaded: raise LEDGERLINE_MAX_CONCURRENCY if the backend can "
                "take it",
    "http_504": "the miner ran out of time waiting for its model: use a faster model or provider",
    "bad_signature": "the answer is not signed by --miner-hotkey: the miner runs a different "
                     "hotkey than the one given",
}


def new_seed() -> bytes:
    return secrets.token_bytes(32)


def parse_seed(text: str) -> bytes:
    t = text.strip().lower()
    if len(t) != 64 or any(c not in "0123456789abcdef" for c in t):
        raise ValueError("seed must be 64 hex characters")
    return bytes.fromhex(t)


def check_miner(url: str, miner_hotkey: str, docs: Sequence[RenderedDoc], seed: bytes,
                signer: RequestSigner, *, timeout_s: float = TIMEOUT_S,
                per_miner: int = PER_MINER, verify: Verify = verify_response,
                transport: httpx.AsyncBaseTransport | None = None) -> list[Judgement]:
    """One judgement per document, in order, as the validator would record them."""
    base = url.rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise ValueError("url must start with http:// or https://")
    deadline_ms = int(timeout_s * 1000)
    rids = {d.doc_id: derive_request_id(seed, d.doc_id, miner_hotkey) for d in docs}
    reqs = [(d.doc_id, to_body(build_request(d.plan.schema_id, d.image, d.mime, rids[d.doc_id],
                                             deadline_ms))) for d in docs]
    target = Target(-1, miner_hotkey, "", base)
    replies = run_queries({miner_hotkey: (target, reqs)}, signer, per_miner=per_miner,
                          timeout=timeout_s, transport=transport)[miner_hotkey]
    return [judge(d, miner_hotkey, rids[d.doc_id], replies[d.doc_id], verify=verify,
                  timeout_s=timeout_s) for d in docs]


def mean_score(js: Sequence[Judgement]) -> float:
    return sum(j.score for j in js) / len(js) if js else 0.0


def report(docs: Sequence[RenderedDoc], js: Sequence[Judgement], seed: bytes) -> str:
    lines = [f"seed {seed.hex()}", "",
             f"{'doc':>3}  {'schema':<22} {'tier':<8} {'score':>6}  {'latency':>7}  result"]
    for i, (d, j) in enumerate(zip(docs, js)):
        what = "ok" if j.valid and not j.reason else (j.reason or "invalid")
        lines.append(f"{i:>3}  {d.plan.schema_id:<22} {d.plan.tier:<8} {j.score:>6.3f}  "
                     f"{j.latency_s:>6.2f}s  {what}")
    ok = sum(1 for j in js if j.valid)
    summary = f"mean doc_acc {mean_score(js):.3f} over {len(js)} documents ({ok} valid answers)"
    lines += ["", summary]
    reasons = sorted({j.reason for j in js if j.reason})
    hints = [f"  {r}: {HINTS[r]}" for r in reasons if r in HINTS]
    if hints:
        lines += ["", "what the failures usually mean:", *hints]
    return "\n".join(lines)
