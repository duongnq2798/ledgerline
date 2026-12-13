# Ledgerline: mechanism deploy evidence (Plan 3)

Observed on 2026-12-10, from 11:46 UTC (first preflight) to 21:48:10 UTC (chain checks). Every value below was copied from command output or from the project ledger. Anything the sources do not record is marked "not recorded". Times are UTC.

Ledgerline is a Bittensor subnet for document extraction, running on testnet as **netuid 697**. Plan 3 changed how the validator turns scores into weights, on the live subnet, in three gated steps:

| Step | Change | Round that first used it |
|---|---|---|
| 1 | `v1-syn` to `v3-syn-hard`: clusters of copies split one share | 42 |
| 2 | code deploy (formula unchanged) | 44 is the first round under the new code |
| 3 | `v3-syn-hard` to `v4-syn-llr`: adds statistical links | 46 (rounds 46 and 47 planned no vector; round 48 is the first `v4-syn-llr` round with weights set on chain) |

Before any of this, the first Plan 3 code went out with the formula unset (round 35, still `v1-syn`; round 35 recomputes `MATCH` under `v1-syn`), and `vlm` and `vlm-b` moved to their own coldkeys. Every `recompute` output below is the tool's output on the round logs. The local previews of rounds 27, 36 and 41 ran with `--skip-signatures` (the signature check is skipped and the outcome is taken from the log); the other recomputes verified the signatures. The `Chain verification` section at the end holds the `--chain` runs.

## What this demonstrates

Under `v1-syn`, round 36 (every hotkey healthy) paid u16 `{"10": 65535, "2": 65535, "7": 62927, "8": 65535, "9": 65535}` (source: the round 36 recompute in the `v4-syn-llr` Preview, [evidence/plan3/task15-step1-preview.txt](evidence/plan3/task15-step1-preview.txt)). Uid 2 is the original `vlm` (old hotkey `m-vlm`) and uids 8, 9 and 10 are its two copies and the perturb copy. Each was paid like the original, so the operator of 3 copies earned 3x the original's share. Under `v3-syn-hard` (round 42), the 4-member cluster {vlm, copy, copy, perturb} splits one share: 0.204080 each, and `vlm-b` stands alone with 0.183681. Under `v4-syn-llr` (round 46), `vlm-b` 0.213173 is above each cluster member's 0.196707. On chain, the same shift is visible: round 45's row (`v3-syn-hard`, reproduced from the chain by a bare `recompute --chain`, `MATCH`) has `vlm-b` (uid 12) at 65535 and each of the four cluster members (uids 8, 9, 10, 11) at 64050, while under `v1-syn` round 36 gave each copy 65535 like the original. Under `v4-syn-llr`, round 48's on-chain row, reproduced from the chain (`MATCH`, also in a clean-env judge-style run), has `vlm-b` (uid 12) at 65535 and each of the four cluster members at 55670. All values are logged in the sections below. Round 39 (u16 909 for `vlm`) is not copy evidence; it is explained in "Operational lesson".

Legend:

- **u16:** the on-chain weight vector, scaled so the top weight is 65535.
- **winner pool:** 40% of the weight goes to the top cluster, and 60% is split in proportion to skill cubed by cluster, then evenly within each cluster.
- **floor miners:** baseline, oversize, prior and random, which score 0 skill.
- **what-if:** recomputing a logged round under another formula, computed and not compared with the log.
- **check_ordering E1 to E5** (`scripts/check_ordering.py`; on the VPS `app/scripts/check_ordering.py`): E1, some honest miner has positive skill; E2, no floor miner has skill at or above the lowest honest miner; E3, `oversize` has zero skill; E4, every copy and perturb miner is in `vlm`'s cluster and every member of that cluster has the same payout weight; E5, `vlm` and `vlm-b` are never in one cluster.
- **`skip chain_*`:** expected without `--chain`, since no chain read was made.
- **D1:** from Plan 3's decision table. The honest `vlm` and `vlm-b` shared the owner coldkey with the floor miners, which would coldkey-link them into one cluster. So they were registered again under new coldkeys `ll-vlm` and `ll-vlmb`, and their old hotkeys are excluded.

## Code

| Item | Value |
|---|---|
| Branch | `feat/mechanism` |
| Previous `DEPLOYED_SHA` on the VPS | c226639 |
| Plan 3 code (formula unset) | 73e1b34a8f4733aa6b0d2d70b920f27ef17c547d |
| `DEPLOYED_SHA` after the deploy | 73e1b34 |
| Deploy command output | `deployed 73e1b34a8f4733aa6b0d2d70b920f27ef17c547d` (`scripts/deploy_push.sh`) |
| Tests at that commit | 831 passed, 10 skipped; ruff: All checks passed; tree clean |
| Restart | `validator` and `public`, after round 34 (`last_round` 34 at 12:18:51); all 11 programs RUNNING, no error lines |

The formula stayed unset; round 35 recomputes `MATCH` under `v1-syn`. The v4 code (`f53fc05`) is in the `v4-syn-llr` section.

## Subnet limits

`ledgerline chain-info` before the deploy (11:46 UTC): `max_weights_limit` 65535, `min_allowed_weights` 1, so the 40% pool is not clipped. The block 8632021 read below is from after the switch to `v4-syn-llr`; it gives the same two values:

```text
netuid 697 block 8632021 Hyper(tempo=360, max_weights_limit=65535, min_allowed_weights=1, weights_version=0, commit_reveal_period=2, commit_reveal_enabled=True)
```

Other live facts for this subnet: tempo 360, `commit_reveal_period` 2.

## Upgrade round

Round 35 is the first `ll-round/3` round, still under `v1-syn`. Its `pre_state_hash` equals the `state_hash` of round 34 (the last `ll-round/2` round), so the chain of state hashes continues across the upgrade:

```text
round 34 version ll-round/2 state_hash c76c89cbbe71adeb4480989978fd3777cc161389b24c73ceacbfc425bb0a48be
round 35 version ll-round/3 pre_state_hash c76c89cbbe71adeb4480989978fd3777cc161389b24c73ceacbfc425bb0a48be
```

Recompute of round 35 from the validator's data directory (`recompute --public data`; heartbeat: `last_round 35 at 12:47:44`). All checks are `ok` with signatures verified (72 responses); the chain checks are skipped because there is no `--chain`; `u16` is skipped because no vector was planned that round (`not_due`):

```text
round 35 formula v1-syn
  ok   hash_chain
  skip chain_validator: no chain read (ledgerline recompute --chain)
  skip chain_anchor: no chain read (ledgerline recompute --chain)
  skip chain_round: no chain read (ledgerline recompute --chain)
  skip chain_link: no chain read (ledgerline recompute --chain)
  skip chain_log_hash: no chain read (ledgerline recompute --chain)
  ok   drand_round
  ok   drand_randomness: sha256(signature)
  ok   seed
  ok   prev_log_hash
  ok   missed
  ok   ground_truth: 8 documents
  skip images: not re-rendered (needs the logged Chromium build)
  ok   signatures: verified, 72 responses
  ok   rescore: 72 responses
  ok   baseline
  ok   pre_state_hash
  ok   formula
  ok   aggregate_error
  ok   skills
  ok   mechanism_params
  ok   mechanism_error
  ok   clusters
  ok   payout
  ok   post_state
  ok   state_hash
  skip u16: no vector planned this round (not_due)
MATCH
exit=0
```

This shows the shape of every recompute below: each check is `ok` or `skip`, and the verdict is `MATCH` with exit 0 when the log is reproduced from its own inputs. Later blocks have the same shape; only the extra checks and the cluster lines differ.

The grep for `error|formula|window` over the last 50 lines of the validator's error log printed nothing.

Full output of the uid and limit read (`upgrade-and-limits`):

```text
netuid 697 block 8632021 Hyper(tempo=360, max_weights_limit=65535, min_allowed_weights=1, weights_version=0, commit_reveal_period=2, commit_reveal_enabled=True)
uid   0 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV axon=None permit=True stake=12821.1441
uid   1 5DPDpVmqoHo2jBR1nZSw6Xs4AU59iBrkgcQzYZ5AZNp6Hjm5 axon=None permit=False stake=0.0000
uid   2 5FRAKMocuC66E1BGnwRcQCmjm3X5GkAvvXkv9UrNvFDPPAy8 axon=None permit=False stake=0.0000
uid   7 5CkcW2mGcJwZco8MnZBbMJga2UqoDFnWkwLYLsPDcBjpjt2Z axon=None permit=False stake=0.0000
uid  11 5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau axon=77.216.230.5:8091 permit=False stake=0.6524
uid  12 5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C axon=77.216.230.5:8092 permit=False stake=5.8346
round 34 version ll-round/2 state_hash c76c89cbbe71adeb4480989978fd3777cc161389b24c73ceacbfc425bb0a48be
round 35 version ll-round/3 pre_state_hash c76c89cbbe71adeb4480989978fd3777cc161389b24c73ceacbfc425bb0a48be
hyper {'commit_reveal_enabled': True, 'commit_reveal_period': 2, 'max_weights_limit': 65535, 'min_allowed_weights': 1, 'tempo': 360, 'weights_version': 0}
```

## Chain-read probes

The first probe reads uid 0's revealed weights row and the validator's latest commitment straight from the chain (`BittensorChain.weights_row(0)` and `BittensorChain.commitment(hotkey)`). Both parsed without error. The row holds uids 2, 7, 8, 9 and 10 (the miners that were paid under `v1-syn` at that time):

```text
{2: 65535, 7: 63514, 8: 65535, 9: 65535, 10: 65535}
Commitment(block=8630364, fields=(('Sha256', b'\xf6\xde\x04\x0e\xed8T%\xdf\xf9B,\xc1V\xa8\xcd\xaea\x91\xe1o`\xd6\xdb\xbc9-\xbd#6]\xc0'), ('Raw', b"ll1;\x00\x00\x00\x00\x02\x11-,\x00\x00\x02X\x00\x00'\x10\x00\x00\x00#"), ('Sha256', b'\x8c\xa26\xa6]\x94\xb9\xcahK\x90,\x8e\xc3\xee\xf0%M\xce\x9cd\x8b\x0f\x13\xe3\xe2\x94?\xd0\x81\xa7\xd1')))
```

The commitment is at block 8630364. Its three fields are the anchor `s_0` (Sha256), the schedule (`Raw`, prefix `ll1;`) and `sha256(prev_log_hash + state_hash)` (Sha256).

Then the latest round (35) against the chain, `recompute --public data --chain --round 35`. `chain_validator`, `chain_anchor`, `chain_round`, `chain_link` and `chain_log_hash` are all `ok`:

```text
round 35 formula v1-syn
  ok   hash_chain
  ok   chain_validator: log: uid 0 = 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV; chain: uid 0 = 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV
  ok   chain_anchor: latest commitment: round 35, block 8630364
  ok   chain_round: latest commitment: round 35, block 8630364
  ok   chain_link: H^i(s_i) = the committed s_0
  ok   chain_log_hash: round 35: sha256(prev_log_hash + state_hash)
  ok   drand_round
  ok   drand_randomness: sha256(signature)
  ok   seed
  ok   prev_log_hash
  ok   missed
  ok   ground_truth: 8 documents
  skip images: not re-rendered (needs the logged Chromium build)
  ok   signatures: verified, 72 responses
  ok   rescore: 72 responses
  ok   baseline
  ok   pre_state_hash
  ok   formula
  ok   aggregate_error
  ok   skills
  ok   mechanism_params
  ok   mechanism_error
  ok   clusters
  ok   payout
  ok   post_state
  ok   state_hash
  skip u16: no vector planned this round (not_due)
MATCH
exit=0
```

## Coldkeys (D1)

A shared coldkey is a hard link, so `vlm` and `vlm-b` moved to their own coldkeys before the formula switch (the Task 11 Step 2 what-if on round 27 shows every miner in one cluster, see Preview). The mnemonics are in `chmod 600` files on the VPS and were never printed; only public addresses appear here.

| Miner | Coldkey (public) | Hotkey `default` (public) | uid | Burn | Fee | Registration block hash | Extrinsic |
|---|---|---|---|---|---|---|---|
| vlm | `ll-vlm` 5D8CrQsw3fhomjbHNimwUkuJc5QK7ELkBzitE1mFB7YHCFgC | 5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau | 11 | τ0.000500000 | τ0.001202935 | 0x1d74df47d3d386a1b9001634df6904123bc8f64bba7f2f4ac0bcad424889fbd3 | 8630446-0007 |
| vlm-b | `ll-vlmb` 5EcecqYp4YraMGpRvD13dnecJWuLKUFKW4p9XJPMryjAPsHr | 5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C | 12 | τ0.000514639 | τ0.001202935 | 0xe83a9f4438bd7e6d8a229326e01bc7012ad3bbf9dff55eba134e17c949b0856c | 8630554-0007 |

Registration times: `ll-vlmb` at 13:24:39 UTC, scheduled at least 25 minutes after `ll-vlm` (README section 6); the two registration extrinsics are 108 blocks apart (8630446 and 8630554); the `ll-vlm` time is not recorded. Funding amounts: not recorded (the ledger records only the balances: `ll-vlm` free τ0.048797065 after registering, `ll-vlmb` free 1.0505 at 13:13 UTC). The ledger records a `burn-cost` of 0.000574361 for the ll-vlmb registration and the burn paid at 13:24:39 was τ0.000514639; the two reads differ because the burn changes over time.

Serve-axon on 77.216.230.5 (fee τ0.000000000 for both): `ll-vlm` port 8091, block 0x270d4ac086572c157b8745a4cc598b24e795806414266a5488d668ffc2991858, extrinsic 8630452-0006; `ll-vlmb` port 8092, block 0x34a8a28bed1238ff984a6f26f8744358e50e04abf19f5f404e8f1a4ce146f3fd, extrinsic 8630555-0006. The btcli output (`step6-register`):

```text
Fees
  Inner transaction fee (estimated)  τ0.001089641
  Shield carrier fee (estimated)     τ0.000113294
  Total transaction fee (estimated)  τ0.001202935

Signer
  signer                             ll-vlm (5D8CrQsw3fhomjbHNimwUkuJc5QK7ELkBzitE1mFB7YHCFgC)
  mev shield                         on — encrypted in the mempool until executed

Transaction
  operation                          burned_register
  cost                               τ0.000500000 burned
  netuid                             697
  hotkey                             ll-vlm/default (5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau)
✓ register ll-vlm/default (5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau) on 
netuid 697 (burned/collateral) — burn τ0.000500000 · lock none [MEV-shielded]

Result
  fee                     τ0.001202935
  block                   0x1d74df47d3d386a1b9001634df6904123bc8f64bba7f2f4ac0bcad424889fbd3
  extrinsic               8630446-0007
  shielded                True
  inner extrinsic hash    0x47861e22102a15748538b31952cc157e44da6ea7e92ecff2f80f755369e0a6b4
  shield carrier fee rao  113294
  shield inner fee rao    1089641
  operation      serve_axon
  netuid         697
  ip             77.216.230.5
  port           8091
  protocol       4
  version        1
✓ serve axon 77.216.230.5:8091 on netuid 697

Result
  fee        τ0.000000000
  block      0x270d4ac086572c157b8745a4cc598b24e795806414266a5488d668ffc2991858
  extrinsic  8630452-0006
ll-vlm free_tao "free_tao": 0.048797065
ll-vlmb free_tao "free_tao": 0.0
Thu Dec 10 13:24:39 UTC 2026
burn_cost tao 0.000514639
  cost                               τ0.000514639 burned
  netuid                             697
  hotkey                             ll-vlmb/default (5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C)
✓ register ll-vlmb/default (5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C) on
netuid 697 (burned/collateral) — burn τ0.000514639 · lock none [MEV-shielded]

Result
  fee                     τ0.001202935
  block                   0xe83a9f4438bd7e6d8a229326e01bc7012ad3bbf9dff55eba134e17c949b0856c
  extrinsic               8630554-0007
  shielded                True
  inner extrinsic hash    0x15c7aa3d76b9e8fee51ed15c32767b4bbfa692284325de1943b567101172b4d5
  shield carrier fee rao  113294
  shield inner fee rao    1089641
✓ serve axon 77.216.230.5:8092 on netuid 697

Result
  fee        τ0.000000000
  block      0x34a8a28bed1238ff984a6f26f8744358e50e04abf19f5f404e8f1a4ce146f3fd
  extrinsic  8630555-0006
```

The old hotkeys, now excluded from scoring through `LEDGERLINE_EXCLUDE_HOTKEYS` (`vali` was already excluded before), and their axons reset:

| uid | Role | Hotkey | Reset-axon block hash | Extrinsic |
|---|---|---|---|---|
| 2 | old `vlm` (`ledgerline`/`m-vlm`) | 5FRAKMocuC66E1BGnwRcQCmjm3X5GkAvvXkv9UrNvFDPPAy8 | 0x624edd2d4fd096699080eba56cabf80ad2de4d4429d534647f1dbea782dd8376 | 8630669-0006 |
| 7 | old `vlm-b` (`ledgerline`/`m-vlm-b`) | 5CkcW2mGcJwZco8MnZBbMJga2UqoDFnWkwLYLsPDcBjpjt2Z | 0x77fa7eb5c6a4b453744a87ed923873798e96f3770a1d626617de5cba58fd590f | 8630670-0010 |
| 1 | `vali` (already excluded) | 5DPDpVmqoHo2jBR1nZSw6Xs4AU59iBrkgcQzYZ5AZNp6Hjm5 | not applicable | not applicable |

Step 7 (the repoint of five miners, the validator's exclusion list and `roles.json`, then the restart after round 37 at 13:46:55), as printed. The edited env files were never printed:

```text
last_round 37 at 13:46:55
uid  11 5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau axon=77.216.230.5:8091 permit=False stake=0.0000
uid  12 5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C axon=77.216.230.5:8092 permit=False stake=0.0000
[13:46:59] backups written
roles.json: ['baseline', 'copy', 'oversize', 'perturb', 'prior', 'random', 'vlm', 'vlm-b'] 9 hotkeys
[13:46:59] edits applied
  vlm: wallet hotkey 5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau
  vlm-b: wallet hotkey 5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C
  copy: wallet hotkey 5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD upstream=5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau
  copy: wallet hotkey 5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np upstream=5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau
  perturb: wallet hotkey 5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo upstream=5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau
  validator: wallet hotkey 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV exclude=['5CkcW2mGcJwZco8MnZBbMJga2UqoDFnWkwLYLsPDcBjpjt2Z', '5DPDpVmqoHo2jBR1nZSw6Xs4AU59iBrkgcQzYZ5AZNp6Hjm5', '5FRAKMocuC66E1BGnwRcQCmjm3X5GkAvvXkv9UrNvFDPPAy8']
[13:47:12] verify ok
miner-vlm: stopped
miner-vlm-b: stopped
miner-vlm: started
miner-vlm-b: started
miner-copy-1: stopped
miner-copy-2: stopped
miner-perturb: stopped
validator: stopped
miner-copy-1: started
miner-copy-2: started
miner-perturb: started
validator: started
miner-baseline                   RUNNING   pid 2256273, uptime 8:20:34
miner-copy-1                     RUNNING   pid 3524218, uptime 0:00:35
miner-copy-2                     RUNNING   pid 3524226, uptime 0:00:34
miner-oversize                   RUNNING   pid 2256276, uptime 8:20:34
miner-perturb                    RUNNING   pid 3524241, uptime 0:00:33
miner-prior                      RUNNING   pid 2256278, uptime 8:20:34
miner-random                     RUNNING   pid 2256279, uptime 8:20:34
miner-vlm                        RUNNING   pid 3524184, uptime 0:00:44
miner-vlm-b                      RUNNING   pid 3524199, uptime 0:00:42
public                           RUNNING   pid 3273681, uptime 1:29:03
validator                        RUNNING   pid 3524264, uptime 0:00:32
[13:47:56] all 11 RUNNING
✓ reset axon on netuid 697

Result
  fee        τ0.000000000
  block      0x624edd2d4fd096699080eba56cabf80ad2de4d4429d534647f1dbea782dd8376
  extrinsic  8630669-0006
✓ reset axon on netuid 697

Result
  fee        τ0.000000000
  block      0x77fa7eb5c6a4b453744a87ed923873798e96f3770a1d626617de5cba58fd590f
  extrinsic  8630670-0010
uid   2 5FRAKMocuC66E1BGnwRcQCmjm3X5GkAvvXkv9UrNvFDPPAy8 axon=None permit=False stake=0.0000
uid   7 5CkcW2mGcJwZco8MnZBbMJga2UqoDFnWkwLYLsPDcBjpjt2Z axon=None permit=False stake=0.0000
uid  11 5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau axon=77.216.230.5:8091 permit=False stake=0.0000
uid  12 5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C axon=77.216.230.5:8092 permit=False stake=0.0000
[13:48:31] step 7 done
ssh exit=0
```

Checks after the repoint, still under `v1-syn`. Round 38 recomputes `MATCH` (signatures verified, 72 responses). All nine miners were queried and `ll-vlm` (uid 11) and `ll-vlmb` (uid 12) answered 8/8:

```text
round 38 formula v1-syn
  ok   hash_chain
  skip chain_validator: no chain read (ledgerline recompute --chain)
  skip chain_anchor: no chain read (ledgerline recompute --chain)
  skip chain_round: no chain read (ledgerline recompute --chain)
  skip chain_link: no chain read (ledgerline recompute --chain)
  skip chain_log_hash: no chain read (ledgerline recompute --chain)
  ok   drand_round
  ok   drand_randomness: sha256(signature)
  ok   seed
  ok   prev_log_hash
  ok   missed
  ok   ground_truth: 8 documents
  skip images: not re-rendered (needs the logged Chromium build)
  ok   signatures: verified, 72 responses
  ok   rescore: 72 responses
  ok   baseline
  ok   pre_state_hash
  ok   formula
  ok   aggregate_error
  ok   skills
  ok   mechanism_params
  ok   mechanism_error
  ok   clusters
  ok   payout
  ok   post_state
  ok   state_hash
  skip u16: no vector planned this round (not_due)
MATCH
exit=0
```

```text
data/rounds/round-000038.json.gz ll-round/3 formula v1-syn
  uid 3 5Dc6CjMq axon=77.216.230.5:8093 valid 7/8
  uid 4 5Ey8Hz3N axon=77.216.230.5:8094 valid 8/8
  uid 5 5FgVxE61 axon=77.216.230.5:8095 valid 8/8
  uid 6 5ChfdCuG axon=77.216.230.5:8096 valid 0/8
  uid 8 5H3sCUWo axon=77.216.230.5:8097 valid 8/8
  uid 9 5H6vz2JZ axon=77.216.230.5:8098 valid 8/8
  uid 10 5HVrRuvh axon=77.216.230.5:8099 valid 8/8
  uid 11 5Fc21cpq axon=77.216.230.5:8091 valid 8/8
  uid 12 5HEKPcmb axon=77.216.230.5:8092 valid 8/8
  skills: None
```

check_ordering on rounds 38 and 40. The only violation is E4 "not evaluated: formula v1-syn has no clusters". That is expected before the switch (`v1-syn` has no clusters). The two `NOTE` lines are the old hotkeys, which are in the log but no longer in `roles.json`. The low `vlm` skill at round 38 and its rise by round 40 are explained in "Operational lesson" below.

```text
round 38 (end block 8630803)
formula v1-syn
  baseline  5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq  skill=0.0000
  copy      5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD  skill=0.9552
  copy      5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np  skill=0.9552
  oversize  5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W  skill=0.0000
  perturb   5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo  skill=0.9552
  prior     5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ  skill=0.0000
  random    5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef  skill=0.0000
  vlm       5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau  skill=0.0000
  vlm-b     5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C  skill=0.2242
NOTE hotkey 5CkcW2mGcJwZco8MnZBbMJga2UqoDFnWkwLYLsPDcBjpjt2Z is in the log but not in roles
NOTE hotkey 5FRAKMocuC66E1BGnwRcQCmjm3X5GkAvvXkv9UrNvFDPPAy8 is in the log but not in roles
VIOLATION E4: not evaluated: formula v1-syn has no clusters
1 violation(s)
```

```text
round 40 (end block 8631103)
formula v1-syn
  baseline  5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq  skill=0.0000
  copy      5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD  skill=0.9615
  copy      5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np  skill=0.9615
  oversize  5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W  skill=0.0000
  perturb   5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo  skill=0.9615
  prior     5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ  skill=0.0000
  random    5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef  skill=0.0000
  vlm       5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau  skill=0.3823
  vlm-b     5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C  skill=0.6024
NOTE hotkey 5CkcW2mGcJwZco8MnZBbMJga2UqoDFnWkwLYLsPDcBjpjt2Z is in the log but not in roles
NOTE hotkey 5FRAKMocuC66E1BGnwRcQCmjm3X5GkAvvXkv9UrNvFDPPAy8 is in the log but not in roles
VIOLATION E4: not evaluated: formula v1-syn has no clusters
1 violation(s)
```

## Preview (before the switch to v3-syn-hard)

Both previews use `ledgerline recompute --what-if v3-syn-hard`, which recomputes a logged round under another formula and does not compare it with the log (`computed, not compared`).

**Before D1 (round 27, deploy preflight).** The recompute under the logged formula `v1-syn` is `MATCH`, with u16 `{"10": 65535, "2": 65535, "7": 62325, "8": 65535, "9": 65535}`:

```text
round 27 formula v1-syn
  ok   hash_chain
  skip chain_validator: no chain read (ledgerline recompute --chain)
  skip chain_anchor: no chain read (ledgerline recompute --chain)
  skip chain_round: no chain read (ledgerline recompute --chain)
  skip chain_link: no chain read (ledgerline recompute --chain)
  skip chain_log_hash: no chain read (ledgerline recompute --chain)
  ok   drand_round
  ok   drand_randomness: sha256(signature)
  ok   seed
  ok   prev_log_hash
  ok   missed
  ok   ground_truth: 8 documents
  skip images: not re-rendered (needs the logged Chromium build)
  skip signatures: not verified: outcome taken from the log (--skip-signatures)
  ok   rescore: 72 responses
  ok   baseline
  ok   pre_state_hash
  ok   formula
  skip registered: ll-round/2: forget set taken from post_state
  ok   aggregate_error
  ok   skills
  ok   mechanism_error
  ok   post_state
  ok   state_hash
  ok   u16: status set
  u16 {"10": 65535, "2": 65535, "7": 62325, "8": 65535, "9": 65535}
MATCH
exit=0
```

The same round under `v3-syn-hard` shows D1's problem. The shared coldkey and the copies' identity link merge all nine miners into one cluster (the winner pool), and every miner, including `random` and `oversize`, would get u16 65535. This is why D1 had to come before the switch:

```text
round 27 formula v3-syn-hard
  ok   hash_chain
  skip chain_validator: no chain read (ledgerline recompute --chain)
  skip chain_anchor: no chain read (ledgerline recompute --chain)
  skip chain_round: no chain read (ledgerline recompute --chain)
  skip chain_link: no chain read (ledgerline recompute --chain)
  skip chain_log_hash: no chain read (ledgerline recompute --chain)
  ok   drand_round
  ok   drand_randomness: sha256(signature)
  ok   seed
  ok   prev_log_hash
  ok   missed
  ok   ground_truth: 8 documents
  skip images: not re-rendered (needs the logged Chromium build)
  skip signatures: not verified: outcome taken from the log (--skip-signatures)
  ok   rescore: 72 responses
  ok   baseline
  ok   pre_state_hash
  skip registered: ll-round/2: forget set taken from post_state
  ok   aggregate_error
  ok   window: 12 earlier round(s) 15..26
  cluster ['5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W', '5CkcW2mGcJwZco8MnZBbMJga2UqoDFnWkwLYLsPDcBjpjt2Z', '5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq', '5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef', '5FRAKMocuC66E1BGnwRcQCmjm3X5GkAvvXkv9UrNvFDPPAy8', '5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ', '5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD', '5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np', '5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo']  <- winner pool
  u16 {"10": 65535, "2": 65535, "3": 65535, "4": 65535, "5": 65535, "6": 65535, "7": 65535, "8": 65535, "9": 65535}
MATCH
(what-if v3-syn-hard: computed, not compared)
exit=0
```

**After D1 (round 40, after the repoint).** The what-if shows the three expected clusters: the floor miners {baseline, oversize, prior, random}; the winner pool {vlm 5Fc21cpq, copy, copy, perturb}; and {vlm-b 5HEKPcmb} alone. `vlm` and `vlm-b` were not in one cluster in any round shown here. The window is 25 earlier rounds, 15..39:

```text
round 40 formula v3-syn-hard
  ok   hash_chain
  skip chain_validator: no chain read (ledgerline recompute --chain)
  skip chain_anchor: no chain read (ledgerline recompute --chain)
  skip chain_round: no chain read (ledgerline recompute --chain)
  skip chain_link: no chain read (ledgerline recompute --chain)
  skip chain_log_hash: no chain read (ledgerline recompute --chain)
  ok   drand_round
  ok   drand_randomness: sha256(signature)
  ok   seed
  ok   prev_log_hash
  ok   missed
  ok   ground_truth: 8 documents
  skip images: not re-rendered (needs the logged Chromium build)
  ok   signatures: verified, 72 responses
  ok   rescore: 72 responses
  ok   baseline
  ok   pre_state_hash
  ok   aggregate_error
  ok   window: 25 earlier round(s) 15..39
  cluster ['5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W', '5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq', '5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef', '5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ']
  cluster ['5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau', '5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD', '5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np', '5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo']  <- winner pool
  cluster ['5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C']
  u16 {"10": 65535, "11": 65535, "12": 35206, "8": 65535, "9": 65535}
MATCH
(what-if v3-syn-hard: computed, not compared)
exit=0
```

## Switch round (v3-syn-hard)

The switch edited one line of `env/validator.env` (backup `env/validator.env.pre-step8`) and restarted the validator after round 41 ended (15:46:55). Preflight read formula `v3-syn-hard`, validator wallet 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV, 3 excluded hotkeys. The validator was RUNNING at 15:47:44 (pid 3848110), and the first round under the new formula, **round 42**, ended at block 8631403 (`last_round 42 at 16:17:48`).

| Item | Value |
|---|---|
| Round | 42 (end block 8631403) |
| `formula_change` | `{'from': 'v1-syn', 'to': 'v3-syn-hard'}` |
| Window | 27 earlier rounds, 15..41 |
| Clusters | {baseline, oversize, prior, random}; {copy, copy, perturb, vlm} (winner pool); {vlm-b} |
| Incumbent / representative | `copy` (the representative is picked by skill) |
| Weights status | `set` |
| u16 | `{"10": 65535, "11": 65535, "12": 58984, "8": 65535, "9": 65535}` |
| Float weights | vlm, copy, copy, perturb 0.204080 each; vlm-b 0.183681; floor miners 0.000000 |

The switch log, then the recompute of round 42, which is `MATCH` with `formula_change`, `window` and `u16` all `ok`:

```text
[15:42:55] round 40 finished 1576s ago: waiting for round 41
last_round 41 at 15:46:55
  preflight: formula=v3-syn-hard wallet=5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV exclude=3
validator: stopped
validator: started
validator                        RUNNING   pid 3848110, uptime 0:00:47
[15:47:44] validator RUNNING with v3-syn-hard; switch round = 42
last_round 42 at 16:17:48
```

```text
round 42 formula v3-syn-hard
  ok   hash_chain
  skip chain_validator: no chain read (ledgerline recompute --chain)
  skip chain_anchor: no chain read (ledgerline recompute --chain)
  skip chain_round: no chain read (ledgerline recompute --chain)
  skip chain_link: no chain read (ledgerline recompute --chain)
  skip chain_log_hash: no chain read (ledgerline recompute --chain)
  ok   drand_round
  ok   drand_randomness: sha256(signature)
  ok   seed
  ok   prev_log_hash
  ok   missed
  ok   ground_truth: 8 documents
  skip images: not re-rendered (needs the logged Chromium build)
  ok   signatures: verified, 72 responses
  ok   rescore: 72 responses
  ok   baseline
  ok   pre_state_hash
  ok   formula_change: {'from': 'v1-syn', 'to': 'v3-syn-hard'}
  ok   formula
  ok   aggregate_error
  ok   skills
  ok   mechanism_params
  ok   window: 27 earlier round(s) 15..41
  ok   mechanism_error
  ok   clusters
  ok   payout
  ok   post_state
  ok   state_hash
  ok   u16: status set
  cluster ['5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W', '5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq', '5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef', '5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ']
  cluster ['5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau', '5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD', '5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np', '5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo']  <- winner pool
  cluster ['5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C']
  u16 {"10": 65535, "11": 65535, "12": 58984, "8": 65535, "9": 65535}
MATCH
exit=0
```

The payout of round 42 as the validator logged it:

```text
formula v3-syn-hard formula_change {'from': 'v1-syn', 'to': 'v3-syn-hard'}
  cluster ['baseline', 'oversize', 'prior', 'random']
  cluster ['copy', 'copy', 'perturb', 'vlm']
  cluster ['vlm-b']
  top ['copy', 'copy', 'perturb', 'vlm'] incumbent copy
  vlm       5Fc21cpq weight=0.204080
  copy      5H3sCUWo weight=0.204080
  copy      5H6vz2JZ weight=0.204080
  perturb   5HVrRuvh weight=0.204080
  vlm-b     5HEKPcmb weight=0.183681
  oversize  5ChfdCuG weight=0.000000
  baseline  5Dc6CjMq weight=0.000000
  random    5Ey8Hz3N weight=0.000000
  prior     5FgVxE61 weight=0.000000
  weights.status set u16 {'10': 65535, '11': 65535, '12': 58984, '8': 65535, '9': 65535}
[16:18:24] step 8 done
```

## Ordering

check_ordering on the validator's data directory for round 42 (`check_ordering.py data roles.json`). It ends `OK`: E1 to E5 hold. E4: the two copies, the perturb copy and `vlm` are in one cluster with an equal weight of 0.204080. E5: `vlm` (cluster #2) and `vlm-b` (cluster #3) are apart. The `public` run of check_ordering is in the `Chain verification` section.

```text
round 42 (end block 8631403)
formula v3-syn-hard
  baseline  5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq  skill=0.0000  cluster=#1 weight=0.000000
  copy      5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD  skill=0.9642  cluster=#2 weight=0.204080
  copy      5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np  skill=0.9642  cluster=#2 weight=0.204080
  oversize  5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W  skill=0.0000  cluster=#1 weight=0.000000
  perturb   5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo  skill=0.9642  cluster=#2 weight=0.204080
  prior     5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ  skill=0.0000  cluster=#1 weight=0.000000
  random    5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef  skill=0.0000  cluster=#1 weight=0.000000
  vlm       5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau  skill=0.5566  cluster=#2 weight=0.204080
  vlm-b     5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C  skill=0.7340  cluster=#3 weight=0.183681
NOTE hotkey 5CkcW2mGcJwZco8MnZBbMJga2UqoDFnWkwLYLsPDcBjpjt2Z is in the log but not in roles
NOTE hotkey 5FRAKMocuC66E1BGnwRcQCmjm3X5GkAvvXkv9UrNvFDPPAy8 is in the log but not in roles
OK
```

## Recompute

Recomputes of the live rounds from the data directory, without `--chain`, and their verdicts:

| Round | Formula | Verdict | Where |
|---|---|---|---|
| 27 | v1-syn | MATCH, exit 0, `--skip-signatures` | Preview |
| 35 | v1-syn | MATCH, exit 0 | Upgrade round |
| 38 | v1-syn | MATCH, exit 0 | Coldkeys (D1) |
| 36 | v1-syn | MATCH, exit 0, `--skip-signatures` | v4-syn-llr, Preview |
| 41 | v1-syn | MATCH, exit 0, `--skip-signatures` | v4-syn-llr, Preview |
| 42 | v3-syn-hard | MATCH, exit 0 | Switch round |
| 44 | v3-syn-hard | MATCH, exit 0 | v4-syn-llr, Preview |
| 46 | v4-syn-llr | MATCH, exit 0 | v4-syn-llr, Switch round |

The `--chain` attempts and the per-round list of every Plan 3 round are in the `Chain verification` section.

## Leaderboard

The leaderboard is public: **http://77.216.230.5:8100/**. It was bound publicly to 0.0.0.0:8100 in Plan 2 (user-approved). The path `/leaderboard` returns 404 (`leaderboard http 404`, checked right after the `f53fc05` deploy); the page is served at `/` and `/index.html` (HTTP 200).

Snapshot taken after round 48 was published (the fetch finished at 21:48:10 UTC, http 200), headed "As of published round 48", formula `v4-syn-llr`, weights `set` (submitted on chain): [evidence/plan3/leaderboard-r48.html](evidence/plan3/leaderboard-r48.html). Hotkeys are shortened to 8 characters here; the page shows the full address:

| UID | Hotkey | Cluster | Skill | Submitted u16 |
|---|---|---|---|---|
| 8 | 5H3sCUWo | #2 (4 members, winner pool) | 0.9620 | 55670 |
| 9 | 5H6vz2JZ | #2 (4 members, winner pool) | 0.9620 | 55670 |
| 10 | 5HVrRuvh | #2 (4 members, winner pool) | 0.9620 | 55670 |
| 12 | 5HEKPcmb | #3 (1 member) | 0.8160 | 65535 |
| 11 | 5Fc21cpq | #2 (4 members, winner pool) | 0.7509 | 55670 |
| 3 | 5Dc6CjMq | #1 (4 members) | 0.0000 | 0 |
| 4 | 5Ey8Hz3N | #1 (4 members) | 0.0000 | 0 |
| 5 | 5FgVxE61 | #1 (4 members) | 0.0000 | 0 |
| 6 | 5ChfdCuG | #1 (4 members) | 0.0000 | 0 |

All nine miners show 8/8 valid documents except uid 6 (`oversize`, 0/8; Reasons: body_too_large×3, cap×5). The Cluster column shows `#2 (4 members, winner pool)` for `vlm` and its copies, and `vlm-b` alone as `#3 (1 member)`.

An earlier snapshot, taken at 20:50:39 UTC after round 46, is [evidence/plan3/leaderboard-r46.html](evidence/plan3/leaderboard-r46.html). Round 46 was `not_due`, so that page shows the vector last set (round 45's: 64050 for the cluster members, 65535 for `vlm-b`).

## Operational lesson

Rounds 36 and 37 queried the new uid 11 (and, in round 37, uid 12; the ledger records this) at ports 8091 and 8092 while those processes still signed as the old hotkeys (`m-vlm`, `m-vlm-b`). Each query got `http_401` and a score of 0. With the EMA weight alpha = 1/n, those zeros stay in the new hotkeys' EMA: after round 38, `ll-vlm` had n=3 and EMA 0.3200126262626263, `ll-vlmb` n=2 and EMA 0.4876466836734694 ([evidence/plan3/rounds38-39-skill.txt](evidence/plan3/rounds38-39-skill.txt)). No state was edited, because the EMA is the spec's rule and the chain of state hashes must stay intact.

**Lesson: serve the new axon only after the miner is repointed.** The cluster share is unaffected, because cluster skill is the maximum of its members' skills: `vlm`'s own lag does not change its cluster's share (the two copies and the perturb copy, with skill about 0.96, set the cluster's skill). What it costs is a lower individual `vlm`/`vlm-b` skill for some rounds, visible in the check_ordering lines above (round 38 `vlm` 0.0000, round 40 0.3823, round 42 0.5566).

Why round 38 shows `vlm` skill=0.0000: skill is baseline-relative, max(0, (ema - ref)/(1 - ref)). At round 38 `ll-vlm`'s EMA, 0.3200126262626263, is below the baseline EMA, 0.3395760576812215, so its skill is 0.0 (source: [evidence/plan3/rounds38-39-skill.txt](evidence/plan3/rounds38-39-skill.txt)).

Round 39 (still `v1-syn`) shows the lag in the payout. Weights set, receipt 8630962-0006, u16 `{8: 65535, 9: 65535, 10: 65535, 11: 909, 12: 8129}`. The 909 for uid 11 is mostly `ll-vlm`'s own `http_401` lag, not evidence about copies: `ll-vlm` had n=4, EMA 0.4875355113636364 and skill 0.23028773314929504, against the copies at 0.95848299469375 (and `ll-vlmb` n=3, EMA 0.6524636350752422, skill 0.4780067513144215). Source: [evidence/plan3/rounds38-39-skill.txt](evidence/plan3/rounds38-39-skill.txt). The copy evidence is round 36, at the top of this file. (The probe that printed those values is [evidence/plan3/skill_probe.py](evidence/plan3/skill_probe.py).)

## v4-syn-llr

The second formula switch, `v3-syn-hard` to `v4-syn-llr`, adds statistical links: a pair of miners whose documents share too many rare errors is linked even if they sign with different hotkeys and coldkeys. The code went out first with the formula unchanged, and the switch was a separate gated step.

### Code

| Item | Value |
|---|---|
| Commit | f53fc05eee76b2675a35c51005845a9fdbfa0cc7 |
| Tests at that commit (HEAD, before the deploy) | 905 passed, 11 skipped (494.86s); ruff: All checks passed; tree clean |
| Previous `DEPLOYED_SHA` on the VPS | 73e1b34a8f4733aa6b0d2d70b920f27ef17c547d |
| Deploy | right after round 43 ended (16:47:39); `deployed f53fc05eee76b2675a35c51005845a9fdbfa0cc7`; `validator` and `public` RUNNING at 16:49:03 |
| Formula during the deploy | `v3-syn-hard` (unchanged) |

The deploy log ([evidence/plan3/task15-step2.txt](evidence/plan3/task15-step2.txt), deploy part):

```text
[16:20:09] live DEPLOYED_SHA 73e1b34a8f4733aa6b0d2d70b920f27ef17c547d
[16:20:27] last_round 42: waiting for round 43 to end
[16:47:39] round 43 ended: deploying f53fc05eee76b2675a35c51005845a9fdbfa0cc7
deployed f53fc05eee76b2675a35c51005845a9fdbfa0cc7
validator: stopped
public: stopped
validator: started
public: started
validator                        RUNNING   pid 4012362, uptime 0:00:54
public                           RUNNING   pid 4012532, uptime 0:00:53
[16:49:03] deployed: f53fc05eee76b2675a35c51005845a9fdbfa0cc7, validator + public RUNNING
leaderboard http 404
[16:49:06] waiting for round 44
```

### Preview

The deciding check comes before the switch. With only a few hard-link groups live, rarity estimates are coarse, so the preview must show no statistical link on the live fleet. It was run three times, each with HEAD code. Besides the what-if, each run prints an LLR preview with the coldkey links turned off, which stops on any `llr` link between miners that are not real copies. **No LLR link appeared in any run**, so the stop rule did not trigger. The highest pair LLR is 2.303, the IP bonus alone, with 0 informative values (shared rare wrong values, counted per field), far below `tau` 6.907756.

**1. Latest published round (36, before D1; run with `--skip-signatures`).** The old `m-vlm` and `m-vlm-b` are still in the rounds then, on the shared coldkey, so the what-if shows one big coldkey cluster; the new `ll-vlm` (5Fc21cpq) is alone:

```text
round 36 formula v1-syn
  ok   hash_chain
  skip chain_validator: no chain read (ledgerline recompute --chain)
  skip chain_anchor: no chain read (ledgerline recompute --chain)
  skip chain_round: no chain read (ledgerline recompute --chain)
  skip chain_link: no chain read (ledgerline recompute --chain)
  skip chain_log_hash: no chain read (ledgerline recompute --chain)
  ok   drand_round
  ok   drand_randomness: sha256(signature) (self-consistency only; the pulse itself: chain_drand)
  skip chain_drand: no chain read (ledgerline recompute --chain)
  ok   seed
  ok   prev_log_hash
  ok   missed
  ok   ground_truth: 8 documents
  skip images: not re-rendered (needs the logged Chromium build)
  ok   completeness: 10 miners x 8 documents, each once; queried = the registered hotkeys but uid 0, the validator and the excluded
  skip signatures: not verified: outcome taken from the log (--skip-signatures)
  ok   rescore: 80 responses
  ok   baseline
  ok   pre_state_hash
  ok   formula
  ok   aggregate_error
  ok   skills
  ok   mechanism_params
  ok   mechanism_error
  ok   clusters
  ok   payout
  ok   post_state
  ok   state_hash
  ok   u16: status set
  ok   weights_status: recomputed vector: 5 uid(s), min_allowed_weights 1: set; logged set
  u16 {"10": 65535, "2": 65535, "7": 62927, "8": 65535, "9": 65535}
MATCH
exit=0
```

```text
round 36 formula v4-syn-llr
  ok   hash_chain
  skip chain_validator: no chain read (ledgerline recompute --chain)
  skip chain_anchor: no chain read (ledgerline recompute --chain)
  skip chain_round: no chain read (ledgerline recompute --chain)
  skip chain_link: no chain read (ledgerline recompute --chain)
  skip chain_log_hash: no chain read (ledgerline recompute --chain)
  ok   drand_round
  ok   drand_randomness: sha256(signature) (self-consistency only; the pulse itself: chain_drand)
  skip chain_drand: no chain read (ledgerline recompute --chain)
  ok   seed
  ok   prev_log_hash
  ok   missed
  ok   ground_truth: 8 documents
  skip images: not re-rendered (needs the logged Chromium build)
  ok   completeness: 10 miners x 8 documents, each once; queried = the registered hotkeys but uid 0, the validator and the excluded
  skip signatures: not verified: outcome taken from the log (--skip-signatures)
  ok   rescore: 80 responses
  ok   baseline
  ok   pre_state_hash
  ok   aggregate_error
  ok   window: 21 earlier round(s) 15..35
  cluster ['5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W', '5CkcW2mGcJwZco8MnZBbMJga2UqoDFnWkwLYLsPDcBjpjt2Z', '5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq', '5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef', '5FRAKMocuC66E1BGnwRcQCmjm3X5GkAvvXkv9UrNvFDPPAy8', '5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ', '5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD', '5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np', '5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo']  <- winner pool
  cluster ['5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau']
  u16 {"10": 65535, "2": 65535, "3": 65535, "4": 65535, "5": 65535, "6": 65535, "7": 65535, "8": 65535, "9": 65535}
WHAT-IF v4-syn-llr: computed from the logged inputs, not compared
exit=0
```

```text
rounds 15..36, 176 documents, tau 6.907756, min informative 10
coldkeys: {6: '5GCFE4A9', 7: '5GCFE4A9', 3: '5GCFE4A9', 4: '5GCFE4A9', 2: '5GCFE4A9', 11: '5D8CrQsw', 5: '5GCFE4A9', 8: '5DFxvsaF', 9: '5ELffsZ4', 10: '5DLsTcZT'}
identity groups: [[2, 8, 9, 10]]

shipped rule (HEAD):
  uid 6-7 docs 0 informative 0 llr 2.303 linked False same coldkey True
  uid 6-3 docs 0 informative 0 llr 2.303 linked False same coldkey True
  uid 6-4 docs 0 informative 0 llr 2.303 linked False same coldkey True
  uid 6-2 docs 0 informative 0 llr 2.303 linked False same coldkey True
  uid 6-11 docs 0 informative 0 llr 2.303 linked False same coldkey False
  uid 6-5 docs 0 informative 0 llr 2.303 linked False same coldkey True
  llr links: []
  clusters (coldkey links off): [[2, 8, 9, 10]]
exit=0
```

**2. Latest private round (41, after D1, logged under `v1-syn`; run with `--skip-signatures`).** The what-if under `v4-syn-llr` shows the same three clusters as `v3-syn-hard`: {baseline, oversize, prior, random}; the winner pool {vlm 5Fc21cpq, copy, copy, perturb}; and {vlm-b 5HEKPcmb}. The window is 26 earlier rounds, 15..40:

```text
round 41 formula v1-syn
  ok   hash_chain
  skip chain_validator: no chain read (ledgerline recompute --chain)
  skip chain_anchor: no chain read (ledgerline recompute --chain)
  skip chain_round: no chain read (ledgerline recompute --chain)
  skip chain_link: no chain read (ledgerline recompute --chain)
  skip chain_log_hash: no chain read (ledgerline recompute --chain)
  ok   drand_round
  ok   drand_randomness: sha256(signature) (self-consistency only; the pulse itself: chain_drand)
  skip chain_drand: no chain read (ledgerline recompute --chain)
  ok   seed
  ok   prev_log_hash
  ok   missed
  ok   ground_truth: 8 documents
  skip images: not re-rendered (needs the logged Chromium build)
  ok   completeness: 9 miners x 8 documents, each once; queried = the registered hotkeys but uid 0, the validator and the excluded
  skip signatures: not verified: outcome taken from the log (--skip-signatures)
  ok   rescore: 72 responses
  ok   baseline
  ok   pre_state_hash
  ok   formula
  ok   aggregate_error
  ok   skills
  ok   mechanism_params
  ok   mechanism_error
  ok   clusters
  ok   payout
  ok   post_state
  ok   state_hash
  skip u16: no vector planned this round (not_due)
MATCH
exit=0
```

```text
round 41 formula v4-syn-llr
  ok   hash_chain
  skip chain_validator: no chain read (ledgerline recompute --chain)
  skip chain_anchor: no chain read (ledgerline recompute --chain)
  skip chain_round: no chain read (ledgerline recompute --chain)
  skip chain_link: no chain read (ledgerline recompute --chain)
  skip chain_log_hash: no chain read (ledgerline recompute --chain)
  ok   drand_round
  ok   drand_randomness: sha256(signature) (self-consistency only; the pulse itself: chain_drand)
  skip chain_drand: no chain read (ledgerline recompute --chain)
  ok   seed
  ok   prev_log_hash
  ok   missed
  ok   ground_truth: 8 documents
  skip images: not re-rendered (needs the logged Chromium build)
  ok   completeness: 9 miners x 8 documents, each once; queried = the registered hotkeys but uid 0, the validator and the excluded
  skip signatures: not verified: outcome taken from the log (--skip-signatures)
  ok   rescore: 72 responses
  ok   baseline
  ok   pre_state_hash
  ok   aggregate_error
  ok   window: 26 earlier round(s) 15..40
  cluster ['5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W', '5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq', '5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef', '5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ']
  cluster ['5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau', '5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD', '5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np', '5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo']  <- winner pool
  cluster ['5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C']
  u16 {"10": 65535, "11": 65535, "12": 48674, "8": 65535, "9": 65535}
WHAT-IF v4-syn-llr: computed from the logged inputs, not compared
exit=0
```

```text
rounds 15..41, 216 documents, tau 6.907756, min informative 10
coldkeys: {6: '5GCFE4A9', 3: '5GCFE4A9', 4: '5GCFE4A9', 11: '5D8CrQsw', 5: '5GCFE4A9', 8: '5DFxvsaF', 9: '5ELffsZ4', 12: '5EcecqYp', 10: '5DLsTcZT'}
identity groups: [[8, 9, 10, 11]]

shipped rule (HEAD):
  uid 6-3 docs 0 informative 0 llr 2.303 linked False same coldkey True
  uid 6-4 docs 0 informative 0 llr 2.303 linked False same coldkey True
  uid 6-11 docs 0 informative 0 llr 2.303 linked False same coldkey False
  uid 6-5 docs 0 informative 0 llr 2.303 linked False same coldkey True
  uid 6-8 docs 0 informative 0 llr 2.303 linked False same coldkey False
  uid 6-9 docs 0 informative 0 llr 2.303 linked False same coldkey False
  llr links: []
  clusters (coldkey links off): [[8, 9, 10, 11]]
exit=0
```

**3. Round 44 (after the `f53fc05` deploy, under `v3-syn-hard`, HEAD code on the VPS).** The recompute is `MATCH` with the new checks (`completeness`, `mechanism_params`, `signatures` verified); the what-if shows the same three clusters, and no LLR link over 240 documents:

```text
round 44 formula v3-syn-hard
  ok   hash_chain
  skip chain_validator: no chain read (ledgerline recompute --chain)
  skip chain_anchor: no chain read (ledgerline recompute --chain)
  skip chain_round: no chain read (ledgerline recompute --chain)
  skip chain_link: no chain read (ledgerline recompute --chain)
  skip chain_log_hash: no chain read (ledgerline recompute --chain)
  ok   drand_round
  ok   drand_randomness: sha256(signature) (self-consistency only; the pulse itself: chain_drand)
  skip chain_drand: no chain read (ledgerline recompute --chain)
  ok   seed
  ok   prev_log_hash
  ok   missed
  ok   ground_truth: 8 documents
  skip images: not re-rendered (needs the logged Chromium build)
  ok   completeness: 9 miners x 8 documents, each once; queried = the registered hotkeys but uid 0, the validator and the excluded
  ok   signatures: verified, 72 responses
  ok   rescore: 72 responses
  ok   baseline
  ok   pre_state_hash
  ok   formula
  ok   aggregate_error
  ok   skills
  ok   mechanism_params
  ok   window: 29 earlier round(s) 15..43
  ok   mechanism_error
  ok   clusters
  ok   payout
  ok   post_state
  ok   state_hash
  skip u16: no vector planned this round (not_due)
  cluster ['5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W', '5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq', '5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef', '5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ']
  cluster ['5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau', '5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD', '5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np', '5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo']  <- winner pool
  cluster ['5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C']
MATCH
exit=0
```

```text
round 44 formula v4-syn-llr
  ok   hash_chain
  skip chain_validator: no chain read (ledgerline recompute --chain)
  skip chain_anchor: no chain read (ledgerline recompute --chain)
  skip chain_round: no chain read (ledgerline recompute --chain)
  skip chain_link: no chain read (ledgerline recompute --chain)
  skip chain_log_hash: no chain read (ledgerline recompute --chain)
  ok   drand_round
  ok   drand_randomness: sha256(signature) (self-consistency only; the pulse itself: chain_drand)
  skip chain_drand: no chain read (ledgerline recompute --chain)
  ok   seed
  ok   prev_log_hash
  ok   missed
  ok   ground_truth: 8 documents
  skip images: not re-rendered (needs the logged Chromium build)
  ok   completeness: 9 miners x 8 documents, each once; queried = the registered hotkeys but uid 0, the validator and the excluded
  ok   signatures: verified, 72 responses
  ok   rescore: 72 responses
  ok   baseline
  ok   pre_state_hash
  ok   aggregate_error
  ok   window: 29 earlier round(s) 15..43
  cluster ['5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W', '5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq', '5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef', '5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ']
  cluster ['5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau', '5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD', '5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np', '5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo']  <- winner pool
  cluster ['5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C']
  u16 {"10": 65535, "11": 65535, "12": 63679, "8": 65535, "9": 65535}
WHAT-IF v4-syn-llr: computed from the logged inputs, not compared
exit=0
```

```text
rounds 15..44, 240 documents, tau 6.907756, min informative 10
coldkeys: {6: '5GCFE4A9', 3: '5GCFE4A9', 4: '5GCFE4A9', 11: '5D8CrQsw', 5: '5GCFE4A9', 8: '5DFxvsaF', 9: '5ELffsZ4', 12: '5EcecqYp', 10: '5DLsTcZT'}
identity groups: [[8, 9, 10, 11]]

shipped rule (HEAD):
  uid 6-3 docs 0 informative 0 llr 2.303 linked False same coldkey True
  uid 6-4 docs 0 informative 0 llr 2.303 linked False same coldkey True
  uid 6-11 docs 0 informative 0 llr 2.303 linked False same coldkey False
  uid 6-5 docs 0 informative 0 llr 2.303 linked False same coldkey True
  uid 6-8 docs 0 informative 0 llr 2.303 linked False same coldkey False
  uid 6-9 docs 0 informative 0 llr 2.303 linked False same coldkey False
  llr links: []
  clusters (coldkey links off): [[8, 9, 10, 11]]
exit=0
```

check_ordering on round 44 (the last `v3-syn-hard` round before the switch), `OK`. The copies and `vlm` share 0.201139; `vlm-b` has 0.195442:

```text
round 44 (end block 8631703)
formula v3-syn-hard
  baseline  5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq  skill=0.0000  cluster=#1 weight=0.000000
  copy      5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD  skill=0.9612  cluster=#2 weight=0.201139
  copy      5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np  skill=0.9612  cluster=#2 weight=0.201139
  oversize  5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W  skill=0.0000  cluster=#1 weight=0.000000
  perturb   5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo  skill=0.9612  cluster=#2 weight=0.201139
  prior     5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ  skill=0.0000  cluster=#1 weight=0.000000
  random    5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef  skill=0.0000  cluster=#1 weight=0.000000
  vlm       5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau  skill=0.6476  cluster=#2 weight=0.201139
  vlm-b     5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C  skill=0.7542  cluster=#3 weight=0.195442
NOTE hotkey 5CkcW2mGcJwZco8MnZBbMJga2UqoDFnWkwLYLsPDcBjpjt2Z is in the log but not in roles
NOTE hotkey 5FRAKMocuC66E1BGnwRcQCmjm3X5GkAvvXkv9UrNvFDPPAy8 is in the log but not in roles
OK
[17:18:05] step 2 done
```

### Switch round

The switch edited one line of `env/validator.env` (backup `env/validator.env.pre-step15`) and restarted the validator after round 45 ended (17:47:31). Preflight read formula `v4-syn-llr`, wallet 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV, 3 excluded hotkeys, `llr_tau` 6.907756. The validator was RUNNING at 17:48:20 (pid 4189416).

| Item | Value |
|---|---|
| Round | 46 (end block 8632003; `last_round 46 at 18:16:31`) |
| `formula_change` | `{'from': 'v3-syn-hard', 'to': 'v4-syn-llr'}` |
| Window | 31 earlier rounds, 15..45 |
| Clusters | {baseline, oversize, prior, random}; {copy, copy, perturb, vlm} (winner pool); {vlm-b} |
| Links by kind | `{'coldkey': 6, 'identity': 6}`; `llr links: []` |
| Incumbent | `copy` |
| Weights status | `not_due` (no vector was planned in this round; `u16` is `skip`, the payout is the float weights below) |
| Float weights | vlm-b 0.213173; vlm, copy, copy, perturb 0.196707 each; floor miners 0.000000 |

```text
[17:25:30] round 44 finished 502s ago: waiting for round 45
last_round 45 at 17:47:31
  preflight: formula=v4-syn-llr wallet=5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV exclude=3 llr_tau=6.907756
validator: stopped
validator: started
validator                        RUNNING   pid 4189416, uptime 0:00:47
[17:48:20] validator RUNNING with v4-syn-llr; switch round = 46
last_round 46 at 18:16:31
```

```text
round 46 formula v4-syn-llr
  ok   hash_chain
  skip chain_validator: no chain read (ledgerline recompute --chain)
  skip chain_anchor: no chain read (ledgerline recompute --chain)
  skip chain_round: no chain read (ledgerline recompute --chain)
  skip chain_link: no chain read (ledgerline recompute --chain)
  skip chain_log_hash: no chain read (ledgerline recompute --chain)
  ok   drand_round
  ok   drand_randomness: sha256(signature) (self-consistency only; the pulse itself: chain_drand)
  skip chain_drand: no chain read (ledgerline recompute --chain)
  ok   seed
  ok   prev_log_hash
  ok   missed
  ok   ground_truth: 8 documents
  skip images: not re-rendered (needs the logged Chromium build)
  ok   completeness: 9 miners x 8 documents, each once; queried = the registered hotkeys but uid 0, the validator and the excluded
  ok   signatures: verified, 72 responses
  ok   rescore: 72 responses
  ok   baseline
  ok   pre_state_hash
  ok   formula_change: {'from': 'v3-syn-hard', 'to': 'v4-syn-llr'}
  ok   formula
  ok   aggregate_error
  ok   skills
  ok   mechanism_params
  ok   window: 31 earlier round(s) 15..45
  ok   mechanism_error
  ok   clusters
  ok   payout
  ok   post_state
  ok   state_hash
  skip u16: no vector planned this round (not_due)
  cluster ['5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W', '5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq', '5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef', '5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ']
  cluster ['5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau', '5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD', '5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np', '5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo']  <- winner pool
  cluster ['5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C']
MATCH
exit=0
```

The payout of round 46 as the validator logged it:

```text
formula v4-syn-llr formula_change {'from': 'v3-syn-hard', 'to': 'v4-syn-llr'}
  cluster ['baseline', 'oversize', 'prior', 'random']
  cluster ['copy', 'copy', 'perturb', 'vlm']
  cluster ['vlm-b']
  links by kind: {'coldkey': 6, 'identity': 6}
  llr links: []
  top ['copy', 'copy', 'perturb', 'vlm'] incumbent copy
  vlm-b     5HEKPcmb weight=0.213173
  vlm       5Fc21cpq weight=0.196707
  copy      5H3sCUWo weight=0.196707
  copy      5H6vz2JZ weight=0.196707
  perturb   5HVrRuvh weight=0.196707
  oversize  5ChfdCuG weight=0.000000
  baseline  5Dc6CjMq weight=0.000000
  random    5Ey8Hz3N weight=0.000000
  prior     5FgVxE61 weight=0.000000
  weights.status not_due u16 {}
[18:16:56] step 8 done
```

### Ordering

check_ordering on the validator's data directory for round 46 (`check_ordering.py data roles.json`), `OK`: E1 to E5 hold. `vlm-b` (cluster #3) has 0.213173, above each member of the winner pool (cluster #2, 0.196707). The `public` run is in the `Chain verification` section.

```text
round 46 (end block 8632003)
formula v4-syn-llr
  baseline  5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq  skill=0.0000  cluster=#1 weight=0.000000
  copy      5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD  skill=0.9616  cluster=#2 weight=0.196707
  copy      5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np  skill=0.9616  cluster=#2 weight=0.196707
  oversize  5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W  skill=0.0000  cluster=#1 weight=0.000000
  perturb   5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo  skill=0.9616  cluster=#2 weight=0.196707
  prior     5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ  skill=0.0000  cluster=#1 weight=0.000000
  random    5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef  skill=0.0000  cluster=#1 weight=0.000000
  vlm       5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau  skill=0.7033  cluster=#2 weight=0.196707
  vlm-b     5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C  skill=0.7884  cluster=#3 weight=0.213173
NOTE hotkey 5CkcW2mGcJwZco8MnZBbMJga2UqoDFnWkwLYLsPDcBjpjt2Z is in the log but not in roles
NOTE hotkey 5FRAKMocuC66E1BGnwRcQCmjm3X5GkAvvXkv9UrNvFDPPAy8 is in the log but not in roles
OK
```

### Recompute

`recompute` without `--chain`: round 44 and round 46 are `MATCH` with exit 0 (above). The `--chain` attempts, the check_ordering run on `public` and the per-round `MATCH` list for every published Plan 3 round from round 35 are in the `Chain verification` section.

### Simulator

[docs/sim/results.md](sim/results.md) (generated by `ledgerline sim experiments`) holds the simulator tables for the same three formulas. The simulator runs the production code: a world is a set of miners answering K = 8 documents a round, 8 fields each, and every round goes through the production EMA and `run_mechanism`. One entry per table, with its setup (from Plan 3's simulator task) and numbers copied from it:

- **Operator share vs k:** six honest miners (error 0.04 to 0.3) plus one operator better than all of them (0.03), running k hotkeys under `exact`, `perturb` or `partition`, each on its own coldkey and all on one IP; it reports the operator's total weight (mean of the last 10 of 60 rounds). One operator running k = 8 hotkeys as `exact` copies takes 0.735 of the weight under `v1-syn` and 0.421 under `v3-syn-hard` and `v4-syn-llr` (the same as k = 1 there; simulator, source error 0.03); `perturb` copies take 0.680 under `v3-syn-hard` and 0.421 under `v4-syn-llr`; `partition` at k = 8 takes 0.048 under `v3-syn-hard` and 0.011 under `v4-syn-llr`.
- **Rank swaps vs delta (equal leaders):** two equal leaders, with the incumbent set from round 1; it reports winner-pool changes per 100 rounds after the window fills, and the first round the challenger holds the pool, for five delta rules. The spec rule (0.01 / 2 SE) gives 0.3 swaps per 100 rounds, against 2.4 with no hysteresis.
- **A better challenger (error 0.04 vs 0.06):** the same setup with a better challenger. Under the spec rule the challenger holds the pool from round 6.0 with 0.0 swaps per 100 rounds.
- **Identity false links between independent honest miners:** two independent honest miners with the same per-field error rate; the table is the share of windows in which they are identity-linked. It is 1.00 at per-field error rates 0.002 and 0.005, 0.20 at 0.01, and 0.00 at 0.02 and 0.05. Plan 3 reads this as follows: two independent near-perfect miners (per-field error up to 0.005) are identity-linked in every window, and this is a spec limit. The live fleet does not show it: over rounds 15..44 (240 documents) the identity groups were `[[8, 9, 10, 11]]` ([evidence/plan3/task15-step2.txt](evidence/plan3/task15-step2.txt)), so `ll-vlm` (uid 11) and `ll-vlmb` (uid 12), two different models, were not identity-linked.

## Chain verification

All runs in this section are read-only. They ran on the VPS after rounds 42 and 46 were published, and the complete output is in [evidence/plan3/task15-chain.txt](evidence/plan3/task15-chain.txt); the judge-style run is in [evidence/plan3/task15-judge.txt](evidence/plan3/task15-judge.txt). Times are UTC.

### What `--chain` adds

The plain `recompute` proves that a log reproduces from its own inputs. `--chain` also reads the chain and ties the log to it:

- `chain_validator`: the log's uid 0 hotkey equals the chain's uid 0 hotkey.
- `chain_anchor` and `chain_round`: the validator's latest commitment was found on the chain (its round and block are printed).
- `chain_link`: `H^i(s_i) = the committed s_0`, so the round's secret is bound to the committed anchor.
- `chain_drand`: the drand pulse in the log, signature and randomness, equals the chain's pulse.
- `skip chain_log_hash` is expected for an older round. The tool's own text: "the latest commitment is round 47; it speaks about round 42 only while it is round 42, or round 43 with that round published". The commitment holds only the newest round's hashes, so older rounds are bound through `chain_link` and `prev_log_hash` instead.
- `skip images: not re-rendered (needs the logged Chromium build)`: document images are not re-rendered in any run in this file.

### Round 42 (v3-syn-hard switch)

`recompute --chain --round 42 --public` ended `MATCH`, exit 0. The non-`ok` lines and the `chain_*` lines, as printed (the other lines are `ok`):

```text
round 42 formula v3-syn-hard
  ok   chain_validator: log: uid 0 = 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV; chain: uid 0 = 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV
  ok   chain_anchor: latest commitment: round 47, block 8632162
  ok   chain_round: latest commitment: round 47, block 8632162
  ok   chain_link: H^i(s_i) = the committed s_0
  skip chain_log_hash: the latest commitment is round 47; it speaks about round 42 only while it is round 42, or round 43 with that round published
  ok   chain_drand: drand round 34705308: signature and randomness = the chain's pulse
  skip images: not re-rendered (needs the logged Chromium build)
  cluster ['5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W', '5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq', '5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef', '5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ']
  cluster ['5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau', '5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD', '5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np', '5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo']  <- winner pool
  cluster ['5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C']
  u16 {"10": 65535, "11": 65535, "12": 58984, "8": 65535, "9": 65535}
MATCH
exit=0
```

check_ordering on `public` for round 42 printed `OK` (E1 to E5 hold). Its per-miner lines are the same as the data-directory run in "Ordering" above (cluster #2 weight 0.204080 each, `vlm-b` 0.183681), so they are not repeated.

### Round 46 (v4-syn-llr switch)

`recompute --chain --round 46 --public` ended `MATCH`, exit 0. `u16` is `skip` because round 46's weights status is `not_due` (no vector was planned). The non-`ok` lines and the `chain_*` lines:

```text
round 46 formula v4-syn-llr
  ok   chain_validator: log: uid 0 = 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV; chain: uid 0 = 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV
  ok   chain_anchor: latest commitment: round 51, block 8632762
  ok   chain_round: latest commitment: round 51, block 8632762
  ok   chain_link: H^i(s_i) = the committed s_0
  skip chain_log_hash: the latest commitment is round 51; it speaks about round 46 only while it is round 46, or round 47 with that round published
  ok   chain_drand: drand round 34707708: signature and randomness = the chain's pulse
  skip images: not re-rendered (needs the logged Chromium build)
  skip u16: no vector planned this round (not_due)
  cluster ['5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W', '5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq', '5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef', '5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ']
  cluster ['5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau', '5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD', '5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np', '5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo']  <- winner pool
  cluster ['5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C']
MATCH
exit=0
```

check_ordering on `public` for round 46 printed `OK`. Its per-miner lines are the same as the data-directory run in "Ordering" for round 46 (`vlm-b` 0.213173, each cluster member 0.196707).

### The latest on-chain row

A bare `recompute --chain` (no `--round`) reads the weights vector the chain holds now, finds the round that submitted it, and recomputes that round against the chain. Two runs:

1. At 18:47:46 the chain held round 42's row: `on-chain row = round 42's submitted u16 (set)`, `MATCH`, exit 0, u16 `{"10": 65535, "11": 65535, "12": 58984, "8": 65535, "9": 65535}`.
2. At 20:49:13 the latest row the chain held was round 45's (a `v3-syn-hard` round). The row was reproduced from the chain: `MATCH`, exit 0. The `vlm-b` uid 12 has 65535 and each of the four cluster members (uids 8, 9, 10, 11) has 64050:

```text
--- recompute --chain attempt 1 at 20:49:13
on-chain row = round 45's submitted u16 (set)
round 45 formula v3-syn-hard
  ok   chain_validator: log: uid 0 = 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV; chain: uid 0 = 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV
  ok   chain_anchor: latest commitment: round 51, block 8632762
  ok   chain_round: latest commitment: round 51, block 8632762
  ok   chain_link: H^i(s_i) = the committed s_0
  skip chain_log_hash: the latest commitment is round 51; it speaks about round 45 only while it is round 45, or round 46 with that round published
  ok   chain_drand: drand round 34707108: signature and randomness = the chain's pulse
  skip images: not re-rendered (needs the logged Chromium build)
  cluster ['5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W', '5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq', '5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef', '5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ']
  cluster ['5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau', '5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD', '5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np', '5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo']  <- winner pool
  cluster ['5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C']
  u16 {"10": 64050, "11": 64050, "12": 65535, "8": 64050, "9": 64050}
MATCH
exit=0
```

(The 18:47:46 run printed the same checks for round 42; its non-`ok` lines are in [evidence/plan3/task15-chain.txt](evidence/plan3/task15-chain.txt).)

### Round 48: the first v4-syn-llr vector on chain

Rounds 46 and 47 planned no vector: round 46 above, and round 47 in [evidence/plan3/task15-r47.txt](evidence/plan3/task15-r47.txt) (`MATCH`, exit 0, `skip u16: no vector planned this round (not_due)`). So round 48 is the first `v4-syn-llr` round whose weights were set on chain. The read-only run that waited for it (round 48 was published at 21:47:45 UTC) is [evidence/plan3/task15-chain48.txt](evidence/plan3/task15-chain48.txt):

- `recompute --chain --round 48 --public`: `ok u16: status set`, `MATCH`, exit 0, u16 `{"10": 55670, "11": 55670, "12": 65535, "8": 55670, "9": 55670}`. The three clusters are the same as in round 46.
- Bare `recompute --chain` at 21:47:57: `on-chain row = round 48's submitted u16 (set)`, `MATCH`, exit 0. At 20:49:13 the latest row had been round 45's; at 21:47:57 it was round 48's.
- Judge-style run for round 48, the command in "Judge-style run" below with `--round 48` ([evidence/plan3/task15-judge48.txt](evidence/plan3/task15-judge48.txt)): 29 `ok` lines, `MATCH`, exit 0. The commitment it found was round 53, block 8633058.
- check_ordering on `public` for round 48: `OK`. `vlm-b` (cluster #3, skill 0.8160) has weight 0.227383; each cluster #2 member (the two copies, the perturb copy and `vlm`) has 0.193154. Skills: copies 0.9620, `vlm` 0.7509.

```text
--- recompute --chain --round 48 --public (key lines)
round 48 formula v4-syn-llr
  ok   chain_validator: log: uid 0 = 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV; chain: uid 0 = 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV
  ok   chain_anchor: latest commitment: round 53, block 8633058
  ok   chain_round: latest commitment: round 53, block 8633058
  ok   chain_link: H^i(s_i) = the committed s_0
  skip chain_log_hash: the latest commitment is round 53; it speaks about round 48 only while it is round 48, or round 49 with that round published
  ok   chain_drand: drand round 34708908: signature and randomness = the chain's pulse
  skip images: not re-rendered (needs the logged Chromium build)
  ok   u16: status set
  u16 {"10": 55670, "11": 55670, "12": 65535, "8": 55670, "9": 55670}
MATCH
exit=0

--- bare recompute --chain
--- recompute --chain attempt 1 at 21:47:57
on-chain row = round 48's submitted u16 (set)

--- judge-style run, --round 48 (chain_anchor, chain_drand, chain_log_hash, verdict)
  ok   chain_anchor: latest commitment: round 53, block 8633058
  skip chain_log_hash: the latest commitment is round 53; it speaks about round 48 only while it is round 48, or round 49 with that round published
  ok   chain_drand: drand round 34708908: signature and randomness = the chain's pulse
MATCH
```

### Judge-style run

What a judge runs from a checkout of the public directory: an empty environment, no wallet and no env file, only the public round logs and a chain read:

```text
env -i HOME=<any dir> PATH=/usr/bin:/bin .venv/bin/ledgerline recompute --chain --network test --netuid 697 --public /root/ledgerline/public --round 46
```

(`/root/ledgerline/public` is where the run happened; a judge passes their own copy of the public directory.) The result is 28 `ok` lines, `MATCH`, exit 0. The non-`ok` lines and the `chain_*` lines (the commitment it found was round 51, block 8632762):

```text
round 46 formula v4-syn-llr
  ok   chain_validator: log: uid 0 = 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV; chain: uid 0 = 5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV
  ok   chain_anchor: latest commitment: round 51, block 8632762
  ok   chain_round: latest commitment: round 51, block 8632762
  ok   chain_link: H^i(s_i) = the committed s_0
  skip chain_log_hash: the latest commitment is round 51; it speaks about round 46 only while it is round 46, or round 47 with that round published
  ok   chain_drand: drand round 34707708: signature and randomness = the chain's pulse
  skip images: not re-rendered (needs the logged Chromium build)
  skip u16: no vector planned this round (not_due)
  cluster ['5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W', '5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq', '5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef', '5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ']
  cluster ['5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau', '5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD', '5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np', '5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo']  <- winner pool
  cluster ['5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C']
MATCH
```

### Every Plan 3 round

`recompute --chain --round i --public` for each published round from the first `ll-round/3` round: every line is `MATCH`. Rounds 35 to 46 come from the loop in [evidence/plan3/task15-chain.txt](evidence/plan3/task15-chain.txt); round 47 comes from [evidence/plan3/task15-r47.txt](evidence/plan3/task15-r47.txt) and round 48 from [evidence/plan3/task15-chain48.txt](evidence/plan3/task15-chain48.txt).

| Rounds | Source | Result |
|---|---|---|
| 35, 36, 37, 38, 39, 40 | loop run | MATCH |
| 41, 42, 43, 44, 45, 46 | loop run | MATCH |
| 47 | `task15-r47.txt` | MATCH |
| 48 | `task15-chain48.txt` | MATCH |

That is 14 rounds, 35 to 48, with no round missed and no mismatch. (`chain_log_hash` is skipped for these older rounds, see above.)

