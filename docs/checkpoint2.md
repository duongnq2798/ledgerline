# Ledgerline: Checkpoint #2 evidence

Kept as recorded: the checkpoint closed on 2026-12-22. Current figures are in [JUDGING.md](JUDGING.md).

Ledgerline is a Bittensor subnet for document extraction, running on testnet as **netuid 697**. Checkpoint #2 ("Working Prototype") runs from Dec 14 to Dec 22 (UTC+8). This file has four parts: a short state on 2026-12-14 with the form text to submit, a short state on 2026-12-13, the state on 2026-12-12, then the evidence first observed on 2026-12-10. The three older parts are kept as recorded.

## State on 2026-12-14

Live reads from outside the VPS on 2026-12-13, 17:54:24 to 18:02:13 UTC (2026-12-14 in UTC+7, the date this section is named for), over the public HTTP endpoints only (no SSH, no chain transaction, no extraction call). Repository at `main` 8620149. Rows not listed here are as on 2026-12-13 below.

| Item | Value | Source |
|---|---|---|
| Published rounds | 15 to 184, 170 rounds, no gap. The site's CDN copy of `rounds/index.json` is byte-identical to the validator's, and every one of the 170 logs fetched through the CDN gunzips to the sha256 listed in it | `https://ledgerline-subnet.vercel.app/data/rounds/index.json` and `http://77.216.230.5:8100/rounds/index.json` (17:54:24), the logs through the CDN (17:56:44 to 18:01:59) |
| Self-check | Rounds 29 to 184 `MATCH` (156 rounds, no gap), each `check.json`'s `log_sha256` equal to the sha256 of the log file served now; rounds 15 to 28 have no `check.json` (404); no `MISMATCH`, no other verdict. Round 184: 27 ok, 3 skipped, 0 failed | `round-NNNNNN.check.json` under `http://77.216.230.5:8100/rounds/` (17:56:44 to 18:01:59) |
| Links | Round 184 (`v4-syn-llr`, 10 miners) holds all three link kinds: `coldkey` (the floor miners), `identity` (`vlm` and its exact and perturbed copies, 400 of 400 shared documents identical) and `llr` (`noisy` with each member of `vlm`'s cluster, LLR 94.52 on 109 informative values, no identity link) | `clusters.links` in the round 184 log (18:02:13) |
| Weights | Last set in round 183; `weights_status` `not_due` in round 184 | `leaderboard.json` (17:55:09) |
| Gateway | `{"ok":true,"trusted_miners":2,"published_round":184,"budget_left_today":199}` | `http://77.216.230.5:8101/health` (17:55:10) |
| Demo and pitch video | https://youtu.be/Be1WdSiw2XY (4:53); also on the site's home page, "Watch demo". Replaced on 2026-12-17 by https://youtu.be/90gdTK1DvFQ (4:42) | [demo-video.md](demo-video.md) |

### Form text for Checkpoint #2 (≤300 chars)

To submit before 2026-12-22 23:59 UTC+8. If you submit on a later day, refresh the round and MATCH counts from the files above, and recount.

```text
Ledgerline, testnet netuid 697: the validator generates invoices/receipts with exact JSON truth, scores 10 miners, pays linked copies one share (identity and LLR links, both live), publishes logs anyone can recompute. Rounds 15-184: 156 self-checked MATCH, 0 MISMATCH. ledgerline-subnet.vercel.app
```

297 characters (counted with Python `len`), from the 2026-12-14 reads.

## State on 2026-12-13

Live reads from outside the VPS on 2026-12-13, 13:25:26 to 13:38:21 UTC, over the public HTTP endpoints and one public chain RPC endpoint only (no SSH, no chain transaction, no extraction call). Repository at `main` 375c6c7. The full judge view, with sources, is the README's [For judges](../README.md#for-judges) table.

| Item | Value | Source |
|---|---|---|
| Published rounds | 15 to 175, 161 rounds, no gap. The site's CDN copy of `rounds/index.json` is byte-identical to the validator's, and all 161 logs match their sha256 in it | `https://ledgerline-subnet.vercel.app/data/rounds/index.json` (13:25:26), `http://77.216.230.5:8100/rounds/index.json` (13:25:34), the logs through the CDN (13:29:28 to 13:30:09) |
| Self-check | Rounds 29 to 175 `MATCH` (147 rounds), each for the log's current bytes; rounds 15 to 28 never checked; no `MISMATCH`. Round 175: 27 ok, 3 skipped (`chain_log_hash`, `images`, `u16`: no vector planned that round), 0 failed | `round-NNNNNN.check.json` under `http://77.216.230.5:8100/rounds/` (13:30:09 to 13:32:47) |
| Miners | 10 queried each round; 14 hotkeys registered (uid 0, the validator, and 3 excluded hotkeys are never queried). `noisy` (uid 13) joined in round 129 | round 175 log (`registered`, `exclude_hotkeys`, `miners`); [evidence/plan7/replay.md](evidence/plan7/replay.md) |
| Weights | Last set in round 174: u16 31203 for each of uids 8, 9, 10, 11 and 13 (one cluster, the winner pool), 65535 for uid 12, 0 for the floor miners | round 174 log; `leaderboard.json` (13:25:35) |
| Statistical link | `noisy` is in `vlm`'s cluster by `llr` links only, with no identity link, in every published round from 133 to 175; LLR 94.52 on 109 informative values in round 175 (τ 6.907756, at least 10 needed) | `clusters.links` in each log |
| Gateway | `{"ok":true,"trusted_miners":2,"published_round":175,"budget_left_today":200}` | `http://77.216.230.5:8101/health` (13:26:00) |
| Recompute on Windows | `uv run ledgerline verify --round 135` from a checkout at 375c6c7: note, `skip signatures`, `MATCH`, exit 0, 35.2 s | run at 13:36:54 |
| Demo and pitch video | https://youtu.be/Be1WdSiw2XY, 4:53, recorded on 2026-12-13 (round 135; the leaderboard and live line show round 177) | [demo-video.md](demo-video.md) |
| Tests | Python: `1171 passed, 13 skipped in 210.20s` (Windows 10, 375c6c7, 13:34:54 to 13:38:28 UTC); site: 17 files, 204 tests passed (`npm test`) | local runs |

### Form text for Checkpoint #2 (≤300 chars), 2026-12-13 version

Superseded by the form text under "State on 2026-12-14" above.

```text
Ledgerline, testnet netuid 697: the validator generates invoices/receipts with exact JSON truth, scores 10 miners, pays linked copies one share (identity and LLR links, both live), publishes logs anyone can recompute. Rounds 15-175: 147 self-checked MATCH, 0 MISMATCH. ledgerline-subnet.vercel.app
```

297 characters (counted with Python `len`), from the 2026-12-13 reads.

## State on 2026-12-12

Live reads from outside the VPS on 2026-12-12, 06:56:15 to 06:59:02 UTC, over the public HTTP endpoints only (no SSH, no chain transaction, no extraction call). Repository at `main` 6bb6a58. Values not read live come from the evidence files linked in each row.

### What is live

| Item | Value | Source |
|---|---|---|
| Subnet | testnet netuid 697; tempo 360, `commit_reveal_enabled` true, `commit_reveal_period` 2, `max_weights_limit` 65535, `min_allowed_weights` 1 | `hyper` in the round 114 log |
| Randomness anchor | Δ 600 drand rounds, N 10000, `r_start` 34680108, `s0` f6de040e…5dc0 (unchanged since 2026-12-10) | `anchor` in the round 114 log |
| Round cadence | 150 blocks between rounds 113 (end block 8641911) and 114 (8642061), about 30 minutes | `rounds/index.json` |
| Validator public files | http://77.216.230.5:8100: `leaderboard.json`, `rounds/index.json`, `rounds/index.html`, a page and a `.check.json` per round | read 06:56:16 to 06:57:08 |
| Public site | https://ledgerline-subnet.vercel.app: `/`, `/leaderboard`, `/rounds`, `/verify`, `/try` and `/data/rounds/index.json` all 200 | read 06:57:19 |
| Round files through the site's CDN | `/data/rounds/index.json` byte-identical to the validator's `rounds/index.json`; `/verify` gives `U=https://ledgerline-subnet.vercel.app/data` | read 06:57:19 |
| Gateway | http://77.216.230.5:8101/health: `{"ok":true,"trusted_miners":2,"published_round":114,"budget_left_today":200}` | read 06:56:15 |
| Deployed code | 10acf68 (validator, self-check and gateway; the round 114 log's `generator.code_sha` and the self-check's `tool.code_sha` are 10acf689a75164dd6a4288ecad6012d996b85e92) | round 114 log and check.json; [evidence/site/vps-pages-deploy.md](evidence/site/vps-pages-deploy.md) |

### Rounds and the self-check

- Published rounds: 15 to 114, 100 rounds, no gap (`rounds/index.json`, 06:56:16).
- Self-check stamps on `rounds/index.html` (06:57:08): rounds 29 to 114 `MATCH` (86 rounds); rounds 15 to 28 "not checked yet"; no `MISMATCH`. The self-check only takes rounds from the newest 48 published (`BACKLOG` in `ledgerline/selfcheck.py`), and it started on 2026-12-11, so rounds 15 to 28 were never in its window.
- On the site, `/verify` first showed round 111 (a cached page whose index was fetched at 05:19:12 UTC); the next request, 22 s later, showed round 114. The site serves the cached page once after its 60 s cache expires and rebuilds it in the background.

Latest published round, 114 (log fetched 06:56:42; gzip sha256 10ea1800…080b, the gunzipped log's sha256 a886d125…2cf0 as listed in `rounds/index.json`):

| Item | Value |
|---|---|
| End block | 8642061 |
| Formula | `v4-syn-llr` (`ll-round/3`) |
| Documents | 8: `receipt.v1` clean, camera, scan; `commercial_invoice.v1` clean, scan; `vn_einvoice.v1` camera, scan, clean; all stratum `syn` |
| Miners queried | 9, 72 responses |
| drand round | 34748508 |
| Commitment | block 8642067, extrinsic 8642067-0007, `ok: true` |
| Weights | `set`: block 8642070, extrinsic 8642070-0006, block hash 0x7e7cf23831cd8173983618a35c763ed82b6817d6e072835f95f63b4057d6d9f3 |
| u16 | `{"10": 40591, "11": 40591, "12": 65535, "8": 40591, "9": 40591}` |
| Self-check | `MATCH`: 29 ok, 2 skipped (`chain_log_hash`, `images`), 0 failed; `ledgerline recompute --chain --network test --netuid 697 --public public --round 114`, exit 0, 7.4 s, checked 2026-12-12T06:47:43Z |

The self-check output for round 114 includes `ok   signatures: verified, 72 responses`, `ok   chain_drand: drand round 34748508: signature and randomness = the chain's pulse`, `ok   window: 49 earlier round(s) 65..113` and `ok   u16: status set`.

### Nodes and roles

13 hotkeys are registered (the `registered` list in the round 114 log). Hotkeys are public ss58 addresses. Roles and model backends are from the 2026-12-10 tables below and [mechanism-deploy.md](mechanism-deploy.md) (D1: `vlm` and `vlm-b` moved to their own coldkeys); skill, cluster and u16 are from `leaderboard.json` for round 114 (read 06:56:16).

| uid | Role | Hotkey | Skill | Cluster (size) | u16 |
|---|---|---|---|---|---|
| 0 | owner / validator | `5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV` | n/a | n/a | n/a |
| 1 | `vali`, excluded | `5DPDpVmqoHo2jBR1nZSw6Xs4AU59iBrkgcQzYZ5AZNp6Hjm5` | n/a | n/a | n/a |
| 2 | old `m-vlm`, excluded since D1 | `5FRAKMocuC66E1BGnwRcQCmjm3X5GkAvvXkv9UrNvFDPPAy8` | n/a | n/a | n/a |
| 3 | baseline (RapidOCR) | `5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq` | 0.0 | 1 (4) | 0 |
| 4 | random | `5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef` | 0.0 | 1 (4) | 0 |
| 5 | prior | `5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ` | 0.0 | 1 (4) | 0 |
| 6 | oversize (all 8 answers over the caps) | `5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W` | 0.0 | 1 (4) | 0 |
| 7 | old `m-vlm-b`, excluded since D1 | `5CkcW2mGcJwZco8MnZBbMJga2UqoDFnWkwLYLsPDcBjpjt2Z` | n/a | n/a | n/a |
| 8 | copy of `vlm` | `5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD` | 0.9701 | 2 (4), winner pool | 40591 |
| 9 | copy of `vlm` | `5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np` | 0.9701 | 2 (4), winner pool | 40591 |
| 10 | perturbed copy of `vlm` | `5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo` | 0.9701 | 2 (4), winner pool | 40591 |
| 11 | `vlm` (Claude Haiku 5.5) | `5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau` | 0.9699 | 2 (4), winner pool | 40591 |
| 12 | `vlm-b` (DeepSeek) | `5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C` | 0.9436 | 3 (1) | 65535 |

Cluster 1 is the four floor miners, linked by their shared coldkey. Cluster 2 is `vlm` and its three copiers, each on its own coldkey, linked by identical canonical answers on 400 of 400 shared documents (the `identity` links in the round 114 log). Its four members split one share, so `vlm-b`, alone, gets the highest u16. No statistical (`llr`) link exists in round 114.

### Gateway

Live since 2026-12-11 (four user-approved gates), with the slow-reader guard deployed on 2026-12-12 (da859c8) and the branded pages on 2026-12-12 (10acf68). Trusted lane: uids 11 and 12 only. Limits: 10 per address per hour, 20 per key per day, 200 miner calls per UTC day, 2 in flight, 10 MiB, 50 MP, one PDF page. Three API answers on generated documents scored `doc_acc` 1.0 against their truth. Details: [gateway.md](gateway.md), [evidence/plan4/](evidence/plan4/).

### Firewall posture

- Miner ports 8091 to 8099: the `LEDGERLINE-MINERS` chain accepts loopback and 77.216.230.5 and drops the rest (applied 2026-12-10; see the 2026-12-10 part below).
- Public ports 8100 and 8101: the `LEDGERLINE-PUBLIC` chain (2026-12-12) rejects a source's 33rd concurrent connection and drops new connections above 5 a second per source after a burst of 300. Loopback and the VPS's own address are exempt. Outside probes: 40 held connections gave 32 open and 8 reset (at the first setting). Details: [evidence/site/public-ports-firewall.md](evidence/site/public-ports-firewall.md).
- The repository records no change to the 2026-12-10 caveat: the firewall rules and supervisord do not survive a VPS reboot and are started by hand.
- Ports 8100 and 8101 are plain HTTP.

### Tests

- Local run at 6bb6a58 on Windows 10, 2026-12-12: `1101 passed, 13 skipped in 157.68s` (pytest, finished 07:02:59 UTC). The skipped tests need packages or modules this setup does not have (for example bittensor, which has no Windows wheels, and the optional OCR extra).
- CI (`.github/workflows/ci.yml`): Ubuntu 24.04, `uv sync --locked --all-extras`, Playwright Chromium, `ruff check`, `pytest`.
- Recompute on Windows from the site's CDN: round 20 (rounds 15 to 21 downloaded with the `/verify` recipe, 06:58:43 UTC), `ledgerline recompute --public public --round 20 --skip-signatures`: `MATCH`, exit 0.

### Newer evidence

| File | What it records |
|---|---|
| [mechanism-deploy.md](mechanism-deploy.md), [evidence/plan3/](evidence/plan3/) | The switches `v1-syn` → `v3-syn-hard` (round 42) → `v4-syn-llr` (round 46) on the live subnet; on-chain rows reproduced by `recompute --chain` (rounds 35 to 48 `MATCH`) |
| [sim/results.md](sim/results.md) | Simulator: operator share vs number of copies, rank swaps vs δ, identity false links |
| [gateway.md](gateway.md), [evidence/plan4/](evidence/plan4/) | Gateway gates, outside checks, privacy marker test, cost, self-check rounds, slow-reader follow-up |
| [evidence/site/](evidence/site/) | Site production deploy, Lighthouse, CDN data route, VPS pages deploy, public-port firewall, screenshots |

### The 2026-12-10 gaps, two days later

| Item (from the table at the end of this file) | State on 2026-12-12 |
|---|---|
| Copy clusters + 40% winner pool | Live: `v3-syn-hard` from round 42, `v4-syn-llr` from round 46 |
| `ledgerline recompute` | Live, with `--chain`; the validator's self-check runs it on every newly published round |
| Photo anchors | Not live. The code that builds the private pool, the A4 print PDF and the photo guide exists (`ledgerline/anchors/`, commit fa99dc5); no photos yet, so every scored document is synthetic |
| Simulator | Done: `ledgerline sim experiments`, [sim/results.md](sim/results.md) |
| Gateway | Live on port 8101, free with quotas; no payment rail |
| Miner trust by permit + stake | No change recorded: one validator, allowlists |
| Re-anchoring when the hash chain runs out | No change |
| Supervisor start on VPS reboot | No change recorded |
| TLS for miner endpoints | No change; miner ports are closed to outside addresses |

### Form text (≤300 chars), 2026-12-12 version

Superseded by the form text under "State on 2026-12-13" above.

```text
Ledgerline, testnet netuid 697: the validator generates invoices and receipts with exact JSON truth, scores 9 miners, splits one share among copies and publishes logs anyone can recompute. Live: rounds 15-114, 86 self-checked MATCH, 0 MISMATCH; extraction API; ledgerline-subnet.vercel.app
```

289 characters (counted with Python `len`). The round and MATCH counts are from 2026-12-12 06:57 UTC; refresh them from `rounds/index.html` before submitting.

## First observed 2026-12-10

Observed on 2026-12-10, 06:21 UTC (VPS commands) to 06:21:54 UTC (URL checks). Every value below was copied from command output or from files on the VPS. Anything not yet observed is marked "pending (not yet observed)". Branch `feat/network`, HEAD c226639.

### Subnet

| Item | Value |
|---|---|
| netuid | 697 |
| Creation message | "Subnet 697 registered." |
| Creation block | 8624548 |
| Creation extrinsic id | 8624548-0006 |
| Creation block hash | 0x73ae7f67b7bbef349f0b59f7fe6a34b67a3dd4f78e9af5d5172a71cc21a36bb0 |
| Lock / fee | 1 tTAO lock (registration_price_rao 1000000000), fee 0.001731779 tTAO |
| Evidence file | `/root/ledgerline/ops-evidence/subnets-create.json` |
| Commit-reveal period set | extrinsic 8624555-0007, block hash 0x7f0ec276f69927eeeb40529262970d5d789ac3786a2e96e8a4e177b96b3d0554 (`hparams-set-crp.json`) |

`ledgerline chain-info` at block 8628434:

```
netuid 697 block 8628434 Hyper(tempo=360, max_weights_limit=65535, min_allowed_weights=1, weights_version=0, commit_reveal_period=2, commit_reveal_enabled=True)
```

Anchor (hash-chain randomness) was re-initialised at delta 600 by extrinsic 8625104-0007, block 8625104, block hash 0x0b7637d7f418e1a2d1cf8b2c80b43f51fed142a7988b30fd7d61218df36114f5, r_start 34680108 (`anchor-commit-delta600.json`). `data/state.json` shows `anchor.delta` 600, `r_start` 34680108.

### Nodes

Roles are from `/root/ledgerline/roles.json`; uids and axons from `chain-info`. Hotkeys are public ss58 addresses. Miners run on 77.216.230.5.

| uid | Role | Hotkey | Axon port |
|---|---|---|---|
| 0 | owner / validator (permit, stake 9878.7108) | 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV | none |
| 1 | `vali`, registered, excluded from scoring | 5DPDpVmqoHo2jBR1nZSw6Xs4AU59iBrkgcQzYZ5AZNp6Hjm5 | none |
| 2 | vlm | 5FRAKMocuC66E1BGnwRcQCmjm3X5GkAvvXkv9UrNvFDPPAy8 | 8091 |
| 3 | baseline | 5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq | 8093 |
| 4 | random | 5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef | 8094 |
| 5 | prior | 5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ | 8095 |
| 6 | oversize | 5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W | 8096 |
| 7 | vlm-b | 5CkcW2mGcJwZco8MnZBbMJga2UqoDFnWkwLYLsPDcBjpjt2Z | 8092 |
| 8 | copy | 5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD | 8097 |
| 9 | copy | 5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np | 8098 |
| 10 | perturb | 5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo | 8099 |

VLM backends (measurements recorded in `deploy/README.md`):

| Role | Backend | Document accuracy | Cost per call |
|---|---|---|---|
| vlm | Claude Haiku 5.5 (`claude-haiku-5-5`, anthropic provider, effort low) | 1.000 | $0.00093 |
| vlm-b | DeepSeek `deepseek-flash` (OpenAI-compatible provider) | 0.989 | $0.00104 at peak ($0.00052 off-peak) |

`supervisorctl status` at the time of observation: 11 programs RUNNING (9 miners, `validator`, `public`); miners and validator uptime 0:54:08, `public` uptime 0:53:06.

### Rounds

- First logged round: 15. Rounds 1 to 14 were missed (`missed: [1..14]` in `data/state.json`) because the anchor was re-initialised at delta 600, and no round log exists for them.
- Latest round in the private log: 22 (`last_round` 22 in `data/state.json`).
- Published rounds (`public/rounds`, served at `/rounds/index.json`): 15, 16, 17. Rounds 18 to 22 are in the private log and not yet published.

Commit receipts (the `commit` field of each log):

| Round | Source | Block | Block hash | Extrinsic id |
|---|---|---|---|---|
| 15 | published | 8627445 | 0x199ac0df7f63564bfd222d6b824eb72e5d396c4c60913135b38965a08f616e4b | 8627445-0006 |
| 16 | published | 8627509 | 0xe9aac8bc2153db3ed2b0a9553d819a0e8cba47354ae614215f1685663e6bd08e | 8627509-0005 |
| 17 | published | 8627661 | 0x21e0b63dabb1daaf00f49a59ed15b3cad689de869a72bb610e562299ba371414 | 8627661-0007 |

All three have `ok: true`.

### Weights

Round 15 (published), status `set`:

```
u16:     {"10": 65535, "2": 65535, "7": 38838, "8": 65535, "9": 65535}
float:   {"10": 0.2177404300383635, "2": 0.2177404300383635, "7": 0.12903827984654598, "8": 0.2177404300383635, "9": 0.2177404300383635}
receipt: block 8627448, block_hash 0xbd46d9efdf415f14fccd6c995a55167c26ff18e881234d76b6fcc830e478db3b, extrinsic_id 8627448-0006
```

Round 16 (published), status `not_due`:

```
u16:          {}
last_set_u16: {"10": 65535, "2": 65535, "7": 38838, "8": 65535, "9": 65535}
receipt:      none (no weights extrinsic in this round)
```

Private log, not yet published: round 18 also has status `set` (receipt block 8627813, extrinsic_id 8627813-0005, block_hash 0x79190bfb163685ecfeaba97cb16429ae16e47422a8feb5d65cb1c6cf5857299c, u16 for uid 7 is 58306). Round 21 `set` (extrinsic 8628262-0006, uid 7 u16 59549) is the latest set, reflected in `last_weights` in `data/state.json`.

### Ordering

Output of `check_ordering.py public roles.json`, verbatim:

```
round 17 (end block 8627653)
  baseline  5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq  skill=0.0000
  copy      5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD  skill=0.9899
  copy      5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np  skill=0.9899
  oversize  5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W  skill=0.0000
  perturb   5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo  skill=0.9899
  prior     5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ  skill=0.0000
  random    5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef  skill=0.0000
  vlm       5FRAKMocuC66E1BGnwRcQCmjm3X5GkAvvXkv9UrNvFDPPAy8  skill=0.9899
  vlm-b     5CkcW2mGcJwZco8MnZBbMJga2UqoDFnWkwLYLsPDcBjpjt2Z  skill=0.9304
NOTE E4: copy/perturb are paid like vlm (Plan 2 gap, closed by Plan 3 clustering)
OK
```

The check passes. The E4 note is a known gap, shown rather than hidden: copy and perturb miners earn the same weight as the honest VLM miner until Plan 3 adds clustering.

### Published artifacts

D4 (public exposure) was approved by the user on 2026-12-10. Checked with `curl` at 2026-12-10 06:21 UTC:

| URL | HTTP status |
|---|---|
| http://77.216.230.5:8100/ | 200 |
| http://77.216.230.5:8100/rounds/index.json | 200 |
| http://77.216.230.5:8100/leaderboard.json | 200 |

`/rounds/index.json` lists rounds 15, 16 and 17 with end blocks 8627438, 8627503 and 8627653 and a sha256 per round log.

Miner ports 8091 to 8099 are firewalled from outside: the `LEDGERLINE-MINERS` iptables chain accepts loopback and 77.216.230.5, and drops everything else (`ops-evidence/firewall-applied.txt`, applied 2026-12-10T03:14:23Z; re-applied 2026-12-10T05:29:16Z after the c226639 deploy, `d4-reapplied.txt`).

Operations caveat: the firewall rules and supervisord do not survive a VPS reboot. The user chose a manual start, so after a reboot supervisord must be started and the firewall re-applied by hand.

### Hardening since first light

After a whole-branch review, fix commits 23e1b8b, a64216b, 0cceab5 and c226639 were deployed on 2026-12-10 at 05:27 UTC. `state.json` and `public/rounds` are now bound to the committed anchor; the public server is bounded at 64 connections and 20 s each; a poll watchdog was added; permanent errors exit with code 2 or 3. The test suite stood at 738 passed and 7 skipped (Windows-only skips).

### Known gaps (deferred to Plan 3)

| Item | Spec | Why it can wait until after Checkpoint #2 |
|---|---|---|
| Copy clusters + 40% winner pool | 6.2 | Plan 2 shows the copy problem honestly (E4); clustering changes payouts, not the plumbing. |
| `ledgerline recompute` (replay a published log into the same weights) | 7 | Logs already carry the seed, the chain value, the per-document results and the post-state, which is everything recompute needs. |
| Photo anchors (`v2-syn-photo` formula) | 4.4 | `formula` is logged per round, so the switch is visible and versioned. |
| Simulator (honest/adversarial population at scale) | 10 | The e2e test (Task 17) covers correctness; the simulator is about economics. |
| Gateway (paid public API in front of miners) | 11 | Not needed for the subnet to function. |
| Miner trust by permit + stake (`Authorizer(min_stake=...)`), refreshed from the metagraph | 3.3 | Implemented and tested in Task 12, but the CLI wires allowlists only: one validator for now. |
| Re-anchoring when the hash chain runs out | 4.1 | 10,000 rounds x ~10 min is about 69 days, longer than the hackathon. `ChainExhausted` stops the loop loudly. |
| Supervisor start on VPS reboot | ops | Needs a crontab entry on a shared host: a user decision. |
| TLS for miner endpoints | 3 | Requests are signed and responses are signed; TLS adds confidentiality, not integrity. |
