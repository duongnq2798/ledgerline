# Ledgerline: public gateway evidence (Plan 4)

Observed on 2026-12-11, outside checks from 17:42:34 to about 17:50 UTC (the outside requests ran 17:42:34 to 17:43:23; the judge-style recompute followed right after). The deploy gates ran earlier the same day. Every value below was copied from command output or from the project ledger (raw outputs in [evidence/plan4/](evidence/plan4/)). Anything not observed is marked "not recorded". Times are UTC.

## What is live

| Item | Value |
|---|---|
| Upload page | http://77.216.230.5:8101/ |
| API | `POST http://77.216.230.5:8101/v1/extract?schema_id=<id>` (Bearer key) |
| Round pages | http://77.216.230.5:8100/rounds/index.html |
| Code | `93d75123927f0e35c9370c07f18e1f6eed162dca` (`DEPLOYED_SHA`, 93d7512); tests at that commit: 1081 passed, 13 skipped; ruff: All checks passed |
| Gateway hotkey (unregistered) | `5HYaSZ98fvjgsKFPK1MwrU8kzSjWbzoKqfHNBX1GhWRFQiKx` |
| Trusted lane | `ll-vlm` uid 11 (8091), `ll-vlmb` uid 12 (8092) |
| Limits | 10 per address per hour, 200 miner calls per UTC day (50 of them kept for API keys), 20 per key per day, 2 in flight, 10 MiB, 50 MP, one PDF page |

## Deploy (four gates)

Each gate was approved by the user in chat before it ran. The gate rows below come from the operator's gate log, copied verbatim into [evidence/plan4/gates.txt](evidence/plan4/gates.txt) (notes written at the time, not raw terminal captures).

| Gate | What changed | When (UTC) | Output |
|---|---|---|---|
| 1 | hotkey `gateway` created (mode 600 files; never printed) | 2026-12-11, time not recorded | address `5HYaSZ98fvjgsKFPK1MwrU8kzSjWbzoKqfHNBX1GhWRFQiKx`; not in leaderboard round 69; holds no tTAO ([gates.txt](evidence/plan4/gates.txt)) |
| 2 | gateway allowlisted on `miner-vlm`, `miner-vlm-b`; `miner-vlm` concurrency 10 | 2026-12-11, miners restarted 08:48:23 (heartbeat `last_round` 74 to 75 at 08:47:57) | `miner-vlm.env allowlist entries: 5`, `miner-vlm-b.env allowlist entries: 2`; check_ordering after round 76: exit 0, `OK` ([gates.txt](evidence/plan4/gates.txt); [evidence/plan4/gate2-check-ordering.txt](evidence/plan4/gate2-check-ordering.txt)) |
| 3 | deploy 93d7512, `gateway` (loopback) and `selfcheck` started; 13 programs RUNNING | 2026-12-11; first self-check (round 74) recorded 11:05:18 | `deployed 93d75123927f0e35c9370c07f18e1f6eed162dca`; round 74 `MATCH` in 8.5 s; `GET /health` -> `{"ok":true,"trusted_miners":2,"published_round":74,"budget_left_today":200}` ([gates.txt](evidence/plan4/gates.txt); [evidence/plan4/gate3-selfcheck.txt](evidence/plan4/gate3-selfcheck.txt)) |
| 4 | gateway bound to 0.0.0.0:8101 | 2026-12-11, time not recorded | `LISTEN 0.0.0.0:8101`; from outside `GET /health` -> 200 `{"ok":true,"trusted_miners":2,"published_round":74,"budget_left_today":200}` (as recorded in the gate log, [gates.txt](evidence/plan4/gates.txt)) |

Known risk accepted by the user at Gate 4: a client that never reads its reply can hold a connection (16 per address, 256 in total), so a deliberate attack from enough addresses can make the gateway unavailable until restart. No money or data is at risk. Since the follow-up deploy of da859c8 on 2026-12-12 (only `gateway` restarted), the gateway aborts a connection when the client leaves response bytes unread (the kernel will not take them) for 10 s. A client that reads just often enough keeps resetting that timer, so a patient slow reader can still hold connections, at the cost of its own read rate. A live probe (40 pipelined requests, never read) was reset after 10.5 s ([followup-slow-reader-deploy.txt](evidence/plan4/followup-slow-reader-deploy.txt)).

A later observation, not the Gate 4 moment: `curl -s http://77.216.230.5:8101/health` at 2026-12-11T17:57:54Z returned `{"ok":true,"trusted_miners":2,"published_round":87,"budget_left_today":196}` ([evidence/plan4/health-later.txt](evidence/plan4/health-later.txt)).

## Outside checks

Run from a machine outside the VPS; raw output in [evidence/plan4/task10-outside.txt](evidence/plan4/task10-outside.txt). The API key (id `ec0b0c6bb797`, label `plan4-check`, 20 a day) is not in this repository.

| Check | Request | Status | Time |
|---|---|---|---|
| page upload, generated receipt | `POST /extract` form, `marked-receipt.png` (same pixels as `02_receipt_clean_v0.png`, plus a private marker in the PNG metadata) | 200 | 5.067 s |
| API, receipt.v1 | `02_receipt_clean_v0.png` | 200 | 1.363 s (see note) |
| API, commercial_invoice.v1 | `03_commercial_invoice_scan_v1.jpg` | 200 | 10.285 s |
| API, vn_einvoice.v1 | `00_vn_einvoice_clean_v1.png` | 200 | 5.577 s |
| API, real phone photo | no photo supplied | not recorded | not recorded |
| no key | `/v1/extract` without `Authorization` | 401 | not recorded |
| unknown schema | `schema_id=nope.v1` with the key | 422 | not recorded |
| 11 MB upload | 11,000,000 zero bytes | 413 | not recorded |
| HEIC upload | 11 page uploads of a fake HEIC | 415 for requests 1 to 4 | not recorded |
| per-address limit | the same 11 requests | 429 from request 5 to 11 | not recorded |

Note on the receipt latency. The API receipt.v1 answer took 0.011 s by the served miner's own measure (1.363 s end to end) because the miner answered from its 30-minute memory: the page upload of `marked-receipt.png` came first, and it has the same pixels as `02_receipt_clean_v0.png` (the gateway strips metadata, so the image the miner saw was identical). It is not a model latency. The other two answers (8.597 s and 3.98 s by the miner's own measure) are real model calls.

The HEIC uploads gave 415 for requests 1 to 4 and 429 from request 5, because this address had made earlier requests that hour. The 11 MB, HEIC and 429 lines make no miner call. The sentence "There is no ground truth" was counted on the saved answer page: 1 (controller console; not teed, see the annotation in task10-outside.txt).

## Answers against ground truth

Each API answer was scored with `score_document` against the generated ground truth of the uploaded file. This is a real accuracy figure for these three generated documents, not a claim about uploads in general.

| Document | Served by | Attempts | Latency (s) | doc_acc vs truth | Published skill shown |
|---|---|---|---|---|---|
| receipt (`02_receipt_clean_v0.png`) | uid 11, `5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau` | `ok` | 0.011 (miner memory, see note) | 1.0 | 0.974 |
| commercial_invoice (`03_commercial_invoice_scan_v1.jpg`) | uid 11, same hotkey | `ok` | 8.597 | 1.0 | 0.974 |
| vn_einvoice (`00_vn_einvoice_clean_v1.png`) | uid 11, same hotkey | `ok` | 3.98 | 1.0 | 0.974 |

## Privacy

Marker `LL-PRIVACY-066f2a0850b1ede0` uploaded once (in the PNG metadata of `marked-receipt.png`); files under `/root/ledgerline/gateway` and `/root/ledgerline/logs` holding it: 0. Positive control: the sha256 of `marked-receipt.png` (`8ee879c824ca2aafe54c83b65f35c6f8b146b993cafba2469f533b6547fd5d23`; the line is an operator annotation in the evidence file) appears in 2 lines of the gateway log, so the log does record the upload's hash. Log lines with `"route": "api"` in the last 20000 log lines: 5 (not broken down; which refused requests were logged was not recorded). Usage file: `{"calls":4,"day":"2026-12-11","keys":{"ec0b0c6bb797":3}}`.

## Cost

Miner calls today per `usage.json`: 4 (3 from key `ec0b0c6bb797`, 1 page upload), at $0.00093 (`ll-vlm`) to $0.00104 (`ll-vlmb`) per call: $0.0037 to $0.0042. The three API answers were all served by `ll-vlm`, and the receipt call was answered from the miner's memory, so the true spend was at or below the low end.

## Self-check

Round badges on the public pages, read over HTTP from the rounds' `.check.json` files and saved verbatim in [evidence/plan4/task10-selfcheck-rounds.txt](evidence/plan4/task10-selfcheck-rounds.txt) (fetched 2026-12-11T17:57Z, after the outside checks; the first saved result of round 74 is also in [gate3-selfcheck.txt](evidence/plan4/gate3-selfcheck.txt)). At the time of the outside checks the rounds index showed 58 badges of class `MATCH` and none of any other class.

| Round | Badge | Skipped checks | Duration (s) |
|---|---|---|---|
| 74 | MATCH (checked 2026-12-11T11:05:18Z) | chain_log_hash, images, u16 | 8.5 |
| 85 | MATCH (checked 2026-12-11T16:47:56Z) | chain_log_hash, images, u16 | 11.0 |
| 86 | MATCH (checked 2026-12-11T17:18:18Z) | chain_log_hash, images, u16 | 20.0 |
| 87 | MATCH (checked 2026-12-11T17:47:27Z) | chain_log_hash, images | 6.6 |

Judge-style run of round 86 from its page, in a fresh directory on the VPS: `MATCH`, exit 0 ([evidence/plan4/task10-judge.txt](evidence/plan4/task10-judge.txt)). The `chain_log_hash`, `images` and `u16` lines were `skip`, never counted as passes.

## Not recorded

- The real phone photo row: no photo was supplied, so no real-photo upload was made.
- Response times of the no key, unknown schema, 11 MB and HEIC checks: the log keeps the status only.
- The times of Gate 1 and Gate 4: not written down when they ran.
- Any measurement of the gateway under many simultaneous clients or slow readers.
