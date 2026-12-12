# Ledgerline: Checkpoint #2 evidence

Observed on 2026-12-10, 06:21 UTC (VPS commands) to 06:21:54 UTC (URL checks). Every value below was copied from command output or from files on the VPS. Anything not yet observed is marked "pending (not yet observed)".

Ledgerline is a Bittensor subnet for document extraction, running on testnet as **netuid 697**. Branch `feat/network`, HEAD c226639.

## Subnet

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

## Nodes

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

## Rounds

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

## Weights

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

## Ordering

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

## Published artifacts

D4 (public exposure) was approved by the user on 2026-12-10. Checked with `curl` at 2026-12-10 06:21 UTC:

| URL | HTTP status |
|---|---|
| http://77.216.230.5:8100/ | 200 |
| http://77.216.230.5:8100/rounds/index.json | 200 |
| http://77.216.230.5:8100/leaderboard.json | 200 |

`/rounds/index.json` lists rounds 15, 16 and 17 with end blocks 8627438, 8627503 and 8627653 and a sha256 per round log.

Miner ports 8091 to 8099 are firewalled from outside: the `LEDGERLINE-MINERS` iptables chain accepts loopback and 77.216.230.5, and drops everything else (`ops-evidence/firewall-applied.txt`, applied 2026-12-10T03:14:23Z; re-applied 2026-12-10T05:29:16Z after the c226639 deploy, `d4-reapplied.txt`).

Operations caveat: the firewall rules and supervisord do not survive a VPS reboot. The user chose a manual start, so after a reboot supervisord must be started and the firewall re-applied by hand.

## Hardening since first light

After a whole-branch review, fix commits 23e1b8b, a64216b, 0cceab5 and c226639 were deployed on 2026-12-10 at 05:27 UTC. `state.json` and `public/rounds` are now bound to the committed anchor; the public server is bounded at 64 connections and 20 s each; a poll watchdog was added; permanent errors exit with code 2 or 3. The test suite stood at 738 passed and 7 skipped (Windows-only skips).

## Known gaps (deferred to Plan 3)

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
