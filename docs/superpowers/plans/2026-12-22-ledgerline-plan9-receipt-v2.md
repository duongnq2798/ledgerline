# receipt.v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Receipts with a service charge can be answered and paid for, and every amount has one written scale rule.

**Architecture:** A new schema id `receipt.v2` next to an untouched `receipt.v1`. A new formula `v6-service-charge` selects which families a round draws, through `families_for(formula)`, the way `tiers_for(formula)` already selects tiers.

**Tech Stack:** Python 3.12, uv, pytest, Jinja2 templates, Next.js docs.

**Spec:** `docs/superpowers/specs/2026-12-22-receipt-v2-design.md`

## Global Constraints

- `receipt.v1`, `truth_v1.json` and `truth_v5.json` do not change by a byte.
- Every published round (29 on) recomputes to `MATCH`.
- `v6-service-charge` keeps v5's weight rule and constants, τ included.
- Docs say "planned" for anything not live. Local commits only: push, deploy, restarts, API spend and posts each need the owner's yes.
- The public site is redeployed only after the gateway that accepts `receipt.v2` is deployed.

## Review Focus

1. An old round re-planned with four ids: truth differs, `MISMATCH`. Pinned in Task 2.
2. A printed photo pool re-planned: photos lose their truth. Pinned in Task 2.
3. A page with a charge but no tax line: charge read, `tax_total` null. Pinned in Tasks 2 and 3.
4. `service_charge` sent on `receipt.v1`: rejected by the schema, as any unknown key. Pinned in Task 1.
5. A defective document with a charge: only the total is wrong. Pinned in Task 2.

## Tasks

### Task 1: schema and scale rule
**Files:** `ledgerline/schemas/registry.py`, `ledgerline/miner/backends/vlm.py`; tests `tests/schemas/test_registry.py`, `tests/miner/test_vlm.py`
**Produces:** `SCHEMA_IDS == ("commercial_invoice.v1", "receipt.v2", "receipt.v1", "vn_einvoice.v1")` (ids accepted on the wire); `CURRENCY_EXP` with IDR, JPY, KRW = 0; `AMOUNT_RULE: str`, used by the schema description and the miner prompt.
- [ ] Tests: `receipt.v2` header paths = v1's with `service_charge` before `tax_total`, not critical; v1 rejects the key; the prompt holds `AMOUNT_RULE` and "subtotal + service_charge + tax_total".
- [ ] Implement, run, commit.

### Task 2: documents and formula
**Files:** `ledgerline/gen/round.py`, `gen/families/__init__.py`, `gen/families/receipt.py`, `gen/render.py`, `gen/templates/receipt.html.j2`, `anchors/pool.py`, `score/aggregate.py`, `score/mechanism.py`, `validator/loop.py`, `recompute.py`, `cli.py`, `tests/fakes.py`; new `tests/gen/test_service_charge.py`, `tests/golden/truth_v6.json`
**Produces:** `FAMILIES`, `FAMILIES_V2: tuple[str, ...]`; `families_for(formula: str | None) -> tuple[str, ...]`; `plan_round(seed, k, tiers, families=FAMILIES)`; `render_round(seed, renderer, k, tiers, families=FAMILIES)`; `make_docs(seed, tiers, families)`.
- [ ] Tests: families per formula; 40% of shop receipts print a charge at 5/10% (VN) or 10/15/18/20% (US), subscriptions never; subtotal + charge + tax = total unless defective; tax on subtotal + charge; label and amount are in the page; a v1 page never prints one; pool ids unchanged; golden v6; a v6 round on the fake chain recomputes to `MATCH`.
- [ ] Implement, run, commit.

### Task 3: readers
**Files:** `ledgerline/miner/backends/baseline.py`, `miner/backends/adversarial.py`, `gateway/pages.py`, `site/content/gateway.json`; their tests
- [ ] Tests: baseline reads both labels, with and without tax, blanks amounts that do not add up, and never emits the key on v1; `prior` answers every id in `SCHEMA_IDS`; the form lists v2 before v1.
- [ ] Implement, run, commit.

### Task 4: measuring tools
**Files:** `scripts/cord_check.py`, new `scripts/service_check.py`; `tests/test_cord_check.py`, new `tests/test_service_check.py`
- [ ] `cord_check ask|baseline|score --schema`. Fixed before any call: primary score = the same four header fields and lines for v1 and v2, amounts compared at the scale section 4 gives for the answer's own currency; `service_charge` reported apart.
- [ ] `service_check bundle --out DIR --n 24` writes generated receipts that print a charge; `service_check score` reports exact `service_charge` and `tax_total` per miner and receipts where both give the same wrong tax.
- [ ] Commit before any miner is asked.

### Task 5: docs
**Files:** `docs/mechanism.md`, `docs/API.md`, `docs/ARCHITECTURE.md`, `README.md`, `site/content/docs/{changelog,mining,scoring,gateway,glossary,mechanism,roadmap}.md`
- [ ] v6 described as built, not live. Scale rule with the ISO 4217 departure. Commit.

### Task 6: proof
- [ ] `uv run pytest`, `uv run ruff check .`, site tests.
- [ ] Recompute every published round from 29 with this code; all `MATCH`.
- [ ] A fresh reviewer reads the branch diff; fix what holds.
