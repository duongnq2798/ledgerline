# Ledgerline: protocol mechanisms behind the anti-gaming design (verified 2026-12-09)

This file checks, against source code, the protocol features that `DESIGN_DRAFT.md` §3 relies on. It does not repeat what `BITTENSOR_ARCHITECTURE.md` §0–§1 already covers; where it corrects that file, it says so.

**Sources**

- `GH:` means `https://github.com/RaoFoundation/subtensor/blob/3efc1d78/` (main at commit `3efc1d78cd9f`, 2026-12-04).
- `SDK:` means the installed `bittensor==11.3.8` on `ledgerline-vps` (`.venv/lib/python3.12/site-packages/bittensor/`). Its `http_auth.py`, `metagraph.py` and `intents/weights.py` match the repo.
- **Live** means a read-only query against testnet (`test.finney`), block ≈ 8,621,923. Newest subnets: netuids 693 and 695.

**Labels**

- **[C] CONFIRMED** means it was read in the code or docs, or measured live.
- **[I] INFERRED** means it is my reasoning and has not been checked directly.

---

## 1. On-chain commitments: can a validator publish `sha256(seed)` each round? Yes [C]

### What exists

There are two ways to publish a commitment.

| Call | Signed by | Fee | Who may call | Source |
|---|---|---|---|---|
| `Commitments.set_commitment(netuid, info)` (call_index 0, the "legacy" path) | the **hotkey** | `Pays::No`, so **0 fee** (fee snapshot = 0) | any hotkey **registered on that netuid**. Miners can call it too; no validator permit is needed. | `GH:pallets/commitments/src/lib.rs` L534-664; `GH:runtime/src/lib.rs` L913-926 (`AllowCommitments`: subnet exists + hotkey registered); `GH:runtime/tests/snapshots/...@commitments_set_commitment.snap` = 0 |
| `Commitments.set_commitment_to(netuid, mecid, channel, hotkey, info, max_burn)` ("channel commitments", 256 channels per mechanism) | the **coldkey** that owns the hotkey | `Pays::Yes`, plus an optional owner-configured floating burn | owner of a registered hotkey | `GH:pallets/commitments/src/lib.rs` L677-745; `GH:docs/guides/channel-commitments.mdx` L12-149 |

### Field types and limits (`GH:pallets/commitments/src/types.rs`)

- **Field types:**
  - `Raw` holds ≤128 bytes (L46).
  - `BigRaw` holds ≤512 bytes (L67, L422).
  - `BlakeTwo256`, **`Sha256`**, `Keccak256` and `ShaThree256` each hold 32 bytes (L49-58).
  - `TimelockEncrypted{encrypted ≤1024 B, reveal_round}` (L60, L421).
  - `ResetBondsFlag`.
- **Fields per commitment:** `MaxFields` = 3 (`GH:runtime/src/lib.rs` L898).
- **Deposits:** 0 (L899-900).
- **Rate limit:** the old per-block `RateLimit` storage was removed (`GH:pallets/subtensor/src/migrations/migrate_remove_commitments_rate_limit.rs`). What remains is a byte budget:
  - `MaxSpace` = **3100 "bytes" per (netuid, hotkey) per subnet epoch**. The epoch index comes from tempo.
  - Each call is charged `max(Σ field bytes, 100)`.
  - Exceeding the budget raises `SpaceLimitExceeded` (`lib.rs` L520-524, L566-603).
  - **In practice this allows ≤31 writes per tempo per hotkey.** Live `Commitments.MaxSpace` = 3100. Root-only `set_max_space` can change it.
- **Storage is overwrite-only.** `CommitmentOf[netuid][hotkey]` holds only the **latest** record `{info, block, deposit}` (L606-621). There is no on-chain history: you get it from `Commitment` events, an archive node, or your own log.
- **Timelocked fields are revealed by the chain.** The chain auto-decrypts at the drand round in `on_initialize`. It appends the result to `RevealedCommitments` and **keeps the last 10 reveals** (`lib.rs` L1279-1281). Terminal failures become `TimelockRevealFailed` (`GH:docs/guides/timelock.mdx` L111-121). Live: drand `LastStoredRound` was 8 rounds (~24 s) behind wall-clock, so testnet is ingesting pulses.
- **Do not include `ResetBondsFlag`.** When that field is present, the chain resets bonds held *on* the committing hotkey (`lib.rs` L587-594 → `ResetBondsOnCommit`, `GH:runtime/src/lib.rs` L945-957). This applies when `bonds_reset_enabled` is on.

### Readable by anyone [C]

The storage is public. Ways to read it:

- the SDK reads `client.identity.commitment(netuid, hotkey)`, `.commitments(netuid)`, `.revealed_commitment(...)` and `.channel_commitment(...)` (`SDK:reads/identity.py` L100-126, L245, L328);
- `metagraph.neurons[i].commitment` (`SDK:metagraph.py` L46-125);
- `btcli query commitments --netuid N --json`.

Live: testnet holds 1,450 `CommitmentOf` entries. Example: netuid 256 stores a `Raw67` dataset id.

### SDK v11 names [C]

- **No dedicated intent for the free hotkey path.** Use the raw call, exactly as `GH:docs/guides/timelock.mdx` L84-105 does:
  ```python
  call = bt.calls.Commitments.set_commitment(netuid=N, info={"fields": [[{"Sha256": digest32}]]})   # or TimelockEncrypted
  await client.submit_call(call, wallet, signer="hotkey")      # SDK:client.py L527-535
  ```
  [I] The `Sha256` dict encoding is my inference from the type registry. Only the `TimelockEncrypted` and `Raw` shapes are shown in the docs. Test it on localnet.
- **Coldkey-paid channel path:** `bt.SetChannelCommitment(...)` / `btcli commitments commit` (`SDK:intents/commitments.py` L111-213). Its raw payload is limited to 512 B.
- **Standalone timelock helpers:** `bt.timelock.encrypt(data, reveal_in="1h")`, `.encrypted` and `.reveal_round` (`GH:docs/guides/timelock.mdx` L19-61).

### Verdict for Ledgerline

- **[C]** Committing `sha256(seed)` every round from the validator hotkey is feasible, free, and publicly readable. At 32 B per field, with a 100 B minimum charge per call, the budget allows up to 31 rounds per tempo.
- **[I] A stronger variant needs no trust in the validator to reveal the seed.** Commit `TimelockEncrypted(seed)` with `reveal_round` set after the response deadline. The chain itself publishes the seed, so the validator cannot withhold it or pick it selectively.
- **[I] Residual risk: seed grinding.** A hash commitment proves the seed was fixed before block *b*. It does not stop the validator from *choosing* a favourable seed before committing. Fix: set `round_seed = H(secret ‖ drand_randomness(round r))`, where *r* is a drand round after the commit block. The drand pulses are on chain in pallet `Drand` (`Pulses`, `LastStoredRound`).

---

## 2. Commit-reveal for weights (current runtime) [C]

### Version and mechanism

- On chain, `CommitRevealWeightsVersion` = **4** (`GH:pallets/subtensor/src/lib.rs` L1538-1540; live = 4).
- The SDK uses `DEFAULT_COMMIT_REVEAL_VERSION = 4` (`SDK:intents/weights.py` L34).
- The code calls it "v4" (`run_epoch.rs` L908). The docs and pallet comments still say "CRv3".
- **Mechanism:**
  - weights are **timelock-encrypted to a drand quicknet round** (3 s rounds) and auto-decrypted by the chain;
  - there is no reveal transaction (`GH:pallets/subtensor/src/subnets/weights.rs` L448-640; `GH:pallets/subtensor/src/coinbase/reveal_commits.rs`).
- **The payload embeds the committer hotkey.** A reveal is rejected when the hotkey does not match, so a copied ciphertext cannot be replayed as your own (`reveal_commits.rs` L144-155). A legacy payload without a hotkey is still accepted as a fallback (L159-179).

### Hyperparameters

| Parameter | Default | Who can set it | Source |
|---|---|---|---|
| `commit_reveal_weights_enabled` | **true** (live: true) | owner | `lib.rs` L1532-1534 |
| `commit_reveal_period` (`RevealPeriodEpochs`) | **1 epoch**, range 1–100. The reveal is valid only in `commit_epoch + period`. | owner | `lib.rs` L1443-1445; `weights.rs` L1632-1690; `GH:docs/hyperparameters/commit-reveal-period.mdx` |
| `MaxTimelockedCommitsPerHotkey` | 10 per hotkey, mechanism and epoch | root | `lib.rs` L94, L1312 |
| Commit rate limit | the commit counts toward `weights_rate_limit` (100 blocks) | — | `weights.rs` L563-571 |

### How `bt.set_weights` handles it

1. It reads `CommitRevealWeightsEnabled`.
2. If enabled, it calls `_build_timelocked`. That function reads `Tempo`, `RevealPeriodEpochs`, `LastEpochBlock`, `PendingEpochAt`, `SubnetEpochIndex` and `BlocksSinceLastStep` at one pinned block, plus the measured block time.
3. It computes the drand round and calls `get_encrypted_commit_v2`.
4. It submits `commit_timelocked_mechanism_weights` (`SDK:intents/weights.py` L365-433, L499-540).

Validators do nothing else (`GH:docs/guides/validating.mdx` L71-91, L169-206).

### What an observer sees before reveal [C from code; interpretation I]

- **`TimelockedWeightCommits[netuid_index][epoch]`** holds `(hotkey, commit_block, ciphertext, reveal_round)` (`weights.rs` L607-626).
- **The event `TimelockedWeightsCommitted(hotkey, netuid, blake2(ciphertext), reveal_round)`** is emitted.
- **`LastUpdate` for the UID** is bumped at commit time (L636).
- **SDK read:** `timelocked_weight_commits`.
- **Hidden until the drand round:** the weight *values*.
- **[I] Leaked even before the reveal:** that a commit happened, when it happened, the reveal round, and the ciphertext length. The length roughly reveals how many UIDs were weighted.
- **Docs caveat:** revealed weights are stale by the reveal period, and new miners must survive `immunity_period > period × tempo` (`validating.mdx` L190-201). On testnet: immunity 5,000 blocks > 1 × 360, so this is satisfied.

---

## 3. Yuma Consensus today, and what actually penalizes a weight copier

### Correction to `BITTENSOR_ARCHITECTURE.md` §1.3 [C]

- **New subnets are created with Yuma3 ON.** The registration code calls `set_yuma3_enabled(netuid, true)`. The same block also sets `max_validators = 64` and `immunity_period = 5000` explicitly (`GH:pallets/subtensor/src/subnets/subnet.rs` L567-574).
- The storage default and the docs page (`yuma3-enabled.mdx`, `subnets.mdx`) still say `false`, `128` and `4096`. Those are stale for new subnets.
- **Live check:** netuids 693 and 695 both report `yuma_version 3`, `max_validators 64`, `immunity_period 5000`.

### Epoch pipeline (sparse path, `GH:pallets/subtensor/src/epoch/run_epoch.rs` `epoch_mechanism` L660+)

1. **Filters.** Weights are dropped when they are self-weights (the owner UID is exempt), come from a validator without a permit, or are outdated against the target's registration block (L865-880).
2. **Commit-reveal column mask.** On commit-reveal subnets, weights onto UIDs registered after the validator's pending commit are masked (L882-929).
3. **Consensus.** Per miner, consensus is the stake-weighted median at **kappa = 0.5** (32767). Kappa is **root-only** (`GH:docs/hyperparameters/kappa.mdx`; `admin-utils` `sudo_set_kappa` L764 `ensure_root`).
4. **Clipping.** Weights above consensus are clipped (L1004-1012).
5. **Incentive.** Incentive = normalized Σ stake × clipped weight (L1022-1026).
6. **Bonds input.** `weights_for_bonds = (1−β)·W + β·clip(W)`, with **β = `bonds_penalty` = 1.0** by default. So only the consensus-clipped part builds bonds (L1034-1039; `GH:runtime/src/lib.rs` L1025).
7. **Bond update and dividends.**
   - **Yuma3:** bonds are fixed-proportion EMAs. Bonds on newly registered UIDs are masked. The EMA α = 1 − `bonds_moving_avg` = **0.1**, or per-pair α in [0.7, 0.9] if `liquid_alpha_enabled` (default false). Dividends = Σ_j normB_ij·I_j × active_stake_i, renormalized (L1043-1083, L1586-1612, L1810-1820).
   - **Classic path:** L1084-1132.
8. **Permits.** Permits go to the top-K by stake (`is_topk_nonzero`, L809). Live `StakeThreshold` is 0 on testnet. **The owner UID always gets a permit** (L787-816).

### What concretely penalizes a copier [I, derived from the code above and the official write-ups]

- **Nothing detects copying.** The penalty is purely economic:
  - (a) Under commit-reveal, a copier can only see weights that are at least one reveal period old.
  - (b) Where rankings moved in the meantime, the copier's weights sit away from the stake-weighted median.
  - (c) The part above consensus is clipped and earns no bonds (β = 1).
  - (d) Under Yuma3, bonds track the copier's *own* (stale) weights through the EMA, so its dividends lag those of validators who scored the current state.
- **With a single validator** (the hackathon setup), consensus equals that validator's weights. Clipping and copy penalties are then **inert**: there is nobody to copy from and nobody to be clipped against.

### Official research [C]

- Opentensor, "Weight Copying in Bittensor": blog https://blog.bittensor.com/weight-copying-in-bittensor-422585ab8fa5 and paper https://github.com/latent-to/developer-docs/blob/main/static/papers/BT_Weight_Copier-29May2024.pdf.
- Doc page: `latent-to/developer-docs` `docs/learn/weight-copying-in-bittensor.md` L10-98.
- **Conclusions:**
  - Optimized copiers submit the stake-weighted median of revealed weights. They historically earned **higher** dividends per stake than honest validators (L56-65).
  - Commit-reveal fixes this **only if miner performance changes within the concealment window**. "If the ground truth about miner rankings is overly static … nothing can prevent weight copying" (L94-98).
  - The same caveat appears in `GH:docs/guides/validating.mdx` L190-194.
- **Yuma3 background:** `latent-to/developer-docs` `docs/learn/yc3-blog.md`. It covers per-pair bond EMA, fixes for Yuma2 bond freezing, and rewards for early recognition.

### Implication for draft §3.3 [I]

The draft says "fresh tasks + EMA make stale copied weights diverge". That claim is **weak**:

- Fresh *tasks* do not change *rankings* if miner quality is stable.
- An EMA with α = 0.1, plus p = 4 sharpening, makes Ledgerline's weights **more** stable, which helps copiers.

Options:

- keep commit-reveal, and say honestly that it matters only with more than one validator; or
- add deliberate weight volatility, for example a per-round difficulty or family mix chosen by the committed seed, so that per-round weights carry seed-dependent signal; or
- raise `commit_reveal_period`.

---

## 4. Miner-side request authentication in v11 [C]

### Recipe

There is no `blacklist_fn` or helper class. The official recipe is `bt.http_auth.verify(...)` plus your own metagraph policy (`GH:docs/guides/signed-requests.mdx` L175-232):

```python
bt.http_auth.configure_verifier(MY_HOTKEY, trusted_sender_schemes={vali_hk: bt.CRYPTO_SR25519, ...})  # from metagraph, refreshed
caller = bt.http_auth.verify(request.headers, raw_body, method=request.method,
                             path=raw_path_plus_query, self_hotkey_ss58=MY_HOTKEY)   # 401 on AuthError
n = mg.by_hotkey(caller.hotkey_ss58)
allowed = n is not None and n.validator_permit and n.total_stake >= FLOOR            # 403 otherwise
```

### What `verify` checks (`SDK:http_auth.py` L350-470)

1. **Header shape.**
2. **Trusted scheme.**
   - The scheme must come from `configure_verifier` or `expected_crypto_type`.
   - It **fails closed** with `BadSignature("no trusted signature scheme configured for sender")` (L412-416).
   - **Gotcha:** if the miner forgets to configure validators' schemes, every request is rejected.
3. **Receiver binding.**
   - `X-Bittensor-Receiver` must equal the miner's own hotkey, and it is required by default.
   - "Signing the receiver means a malicious miner cannot proxy a validator's request to another miner" (`signed-requests.mdx` L140-142).
4. **Freshness.** `max_age` 10 s, `allowed_skew` 2 s (L76-77).
5. **sr25519 signature.** It covers `btauth/1`, the scheme, method, path and query, sha256(body), nonce, sender and receiver.
6. **Replay.** The `(hotkey, nonce)` store is in-memory per process. Multi-worker servers need a shared store such as Redis `SET NX EX` (`signed-requests.mdx` L165-170).

### What stops non-validators using miners as a free API

- **Nothing on chain.** It is entirely the miner's policy.
- **[I] Caveat on testnet:**
  - `StakeThreshold` is 0 and permits go to the top-64 by stake among nonzero-stake UIDs.
  - On a small subnet, **any hotkey that stakes a little gets a permit**, including a rival miner, which can then query other miners.
- **[I] Mitigations:**
  - a stake floor;
  - an explicit allowlist of the owner validator hotkey (it always holds a permit);
  - or `epoch_consensus = Null`, which grants exactly **one** permit to the highest-stake UID (`GH:docs/guides/null-consensus.mdx` L13-18).

---

## 5. Owner-controlled hyperparameters relevant to anti-gaming

### How changes are made

- **Commands:** `btcli sudo set|get --netuid N --name X --value V`. `btcli hparams …` is an alias; both groups exist in 11.3.8.
- **Owner limits:**
  - `OwnerHyperparamRateLimit` = 2 tempos per parameter (live: 2);
  - an admin freeze window near the epoch boundary.
- **Sources:**
  - origins from `GH:pallets/admin-utils/src/lib.rs`;
  - defaults from `GH:pallets/subtensor/src/subnets/subnet.rs` L567-574 and `GH:runtime/src/lib.rs` L1007-1040;
  - "Live" values from `subnet_hyperparameters` for netuid 695.

| Name | Live testnet value (new subnet) | Who can set it | Anti-gaming relevance |
|---|---|---|---|
| `immunity_period` | **5000** blocks (~16.7 h) | owner (L644) | Sybil churn and pruning. Must exceed `commit_reveal_period × tempo`. |
| `min_burn` / `max_burn` | 0.0005 τ / 100 τ | owner (L988 / L1027) | Raise `min_burn` to price Sybil UIDs. |
| `burn_increase_mult` / `burn_half_life` | 1.26 / 360 | owner | Registration pressure. |
| `max_regs_per_block` | 1 | root | — |
| `registration_allowed` / `network_pow_registration_allowed` | true / false | owner (L874) | Close registration during the demo. |
| `max_validators` | **64** | **root only** (L1105) | Permits = top-64 by stake. |
| `weights_rate_limit` | 100 | **root only** (L564) | — |
| `max_weights_limit` | 65535 (= 1.0) | **root only** | No per-miner weight cap. |
| `kappa` | 32767 (0.5) | **root only** (L764) | — |
| `tempo` | 360 | owner (range 360–50,400) | Epoch length. |
| `adjustment_interval` / `target_regs_per_interval` | legacy, inactive | root | — |
| `activity_cutoff_factor` | 13,889 ‰ (5,000 blocks) | owner | — |
| `commit_reveal_weights_enabled` / `commit_reveal_period` | true / 1 | owner (L1675) | Weight copying. |
| `yuma3_enabled` / `liquid_alpha_enabled` / `bonds_penalty` / `bonds_moving_avg` | **true (yuma_version 3)** / false / 65535 / 900,000 | owner | Bond economics. |
| `epoch_consensus` | 0 = Yuma (1 = **Null**) | owner (L1601) | Single-permit mode. |
| `bonds_reset_enabled` | false | owner | — |
| `collateral_lock_share` / `collateral_drain_ratio` | 0 (off) / 1.0 | owner | **Native anti-Sybil collateral** (§8). |
| `max_allowed_uids` / `owner_immune_neuron_limit` | 256 / 1 | owner | — |
| `serving_rate_limit` | 50 | owner | — |
| `recycle_or_burn` | burn (unset) | owner (own extrinsic, L1800) | — |
| `transfers_enabled` | true | owner | — |

Other live values: `StakeThreshold` = 0, `min_allowed_weights` = 1, `weights_version` = 0.

---

## 6. Emission split and routing miner emission [C]

### Default split

- The per-subnet vector is `[burn, recycle, owner, validator, miner]`. The default is `[0, 0, 0.18, 0.41, 0.41]`.
- Live netuid 695 shares: owner 0.17999 / validator 0.41000 / miner 0.41000 (`GH:docs/concepts/emission-weights.mdx` L6-34).

### Owner-settable bounds (`btcli subnets emission show|set|set-value`)

- `owner` ≤ 0.33;
- `validator` ≤ 0.50, and strictly above root's baseline share;
- `miner` ≥ 0.33;
- `burn` + `recycle` ≤ 0.33 combined.

### Correction to `BITTENSOR_ARCHITECTURE.md` §1.2

- **The rate limit is now 360 blocks, not one week.** It has been a storage value since runtime 494 (`emission-weights.mdx` L139-142; live `SubnetEmissionWeightsRateLimit` = 360).
- The `subnets.mdx` L126 text still says "once a week". That is stale.

### Testnet quirk [C live]

- Root's baseline share is **0.36–0.39** of each block's alpha on these subnets.
- So alpha validators keep only **2–5%** of emission: `validator_share_after_root`.

### Routing miner emission to the owner or UID 0

Validator weight placed on **any hotkey owned by the owner coldkey** (or on the owner hotkey) is withheld from miners and **burned** or **recycled** (`recycle_or_burn`). It is never paid out (`GH:pallets/subtensor/src/coinbase/run_coinbase.rs` L748-780, L817-851).

The withheld fraction is stored as `MinerBurned`. It then **reduces the subnet's share of network TAO emission**: `share × (1 − MinerBurned)`, renormalized (`run_coinbase.rs` L886-893; `GH:docs/concepts/emissions.mdx` L81-91).

So "burn to UID 0" is a supported pattern, but it is **costly** to the subnet's own emission. The explicit `burn`/`recycle` slots are the sanctioned alternative.

### Other notes

- If total miner incentive in a tempo is 0, the miner half goes to validators (`emissions.mdx` L173-174).
- [I] For a non-emission economy: Services with gamma or x402 payments (`GH:docs/guides/services.mdx`, covered in prior research §1.7) are the on-protocol revenue path. Emission slots can only redistribute alpha. They cannot bring in outside revenue.

---

## 7. Coldkey per UID: yes, field `coldkey` [C]

- **Per neuron:** `MetagraphNeuron.coldkey: str` (`SDK:metagraph.py` L139).
- **All neurons:** `Metagraph.coldkeys` property (L203-204), filled from the runtime metagraph `coldkeys` column (L315, L352).
- **Related reads:** `hotkey_owner` and `owned_hotkeys`.
- **Coldkey swaps:**
  - they write the lineage `ColdkeyRoot` / `ColdkeySuccessor`, and hotkeys get `HotkeyRoot` / `HotkeySuccessor`;
  - the docs advise scoring by hotkey root, not by UID, so a miner cannot launder its history by re-registering (`GH:docs/guides/mining/collateral.mdx` L249-259).
- **[I] Limit:** coldkeys cost nothing to create, so grouping by shared coldkey only catches naive Sybils. Keep error fingerprinting as the primary signal.

---

## 8. Relay mining, miner copying and duplicate miners

### Built-in protocol mechanisms [C]

1. **btauth/1 receiver binding** (above). A validator's request cannot be replayed to another miner. A relay must re-sign as itself, and only if the target miner accepts it.
2. **Timelocked responses.** This is a documented pattern: the miner returns `timelock.encrypt(answer, reveal_in=…)`. The validator holds the response but cannot read it, or leak it to another miner, before the round opens (`signed-requests.mdx` L278-294). The same doc describes **synchronized challenges**: a timelocked challenge fanned out early so nobody gets a head start.
3. **Registration collateral** (`collateral_lock_share`):
   - Part of the registration price is locked as alpha on the hotkey.
   - It is released only as the hotkey earns emission (k × emission).
   - Enforcement is off-chain: validators simply stop scoring cheaters, so the lock strands.
   - "Forgetting is never cheaper than T", the registration price (`collateral.mdx` L1-58, L228-259).
   - This directly prices Sybil hotkeys and complements error fingerprinting.
4. **Nothing on-chain detects duplicate outputs.** That is the subnet's job.

### Examples from established subnets [C unless noted]

- **SN9 pretraining** (`macrocosm-os/pretraining`, `pretrain/validation.py` L39-73 `iswin`, L212-250; `docs/validator.md` L42-51):
  - copies are allowed;
  - an earlier on-chain commit block earns an ε loss advantage, so a copier loses to the original until it is ε better.
  - **Analog for Ledgerline:** break ties in favour of the first or earliest identical answer.
- **SN13 Data Universe** (`macrocosm-os/data-universe`, `docs/s3_validation.md` L93-128): a duplicate-rate cap (≤10% duplicate URIs) fails the miner's validation.
- **SN64 Chutes** (`rayonlabs/chutes-miner`, `README.md` L7, L106-113, L161):
  - uniqueness comes from hardware: Intel TDX + NVIDIA attestation, which replaced GraVal;
  - each node must have a unique static IP.
- **SN8 Taoshi PTN, plagiarism detector:** it flags miners whose orders follow a "victim" within a time window, using follow-percentage and cosine similarity.
  - [I] The official `taoshi-tao/proprietary-trading-network` returns 404 on GitHub now.
  - The code was seen only in an unofficial copy (`npm-dragonju54/proprietary-trading-network`, `vali_objects/utils/plagiarism_definitions.py`).
  - Cite with care. It is the closest analog to Ledgerline's error fingerprinting.
- **SN1 Apex** (`macrocosm-os/apex`) is now a code-submission competition. It has artifact dedup in `shared/common/.../artifact.py`. I did not verify the details.
- **SN19:** `rayonlabs/nineteen` and `namoray/nineteen` both return 404, so this is **not verified**.

---

## Delta vs DESIGN_DRAFT.md §3

| Draft item | Status |
|---|---|
| "Unverified whether v11 has an on-chain commitments pallet" | **Resolved: yes.** The free hotkey `set_commitment` supports `Sha256` and `TimelockEncrypted`. Prefer a timelocked seed (the chain reveals it) and mix in drand to stop seed grinding. |
| #3 weight copying: commit-reveal, fresh tasks, EMA, clipping | Commit-reveal is on by default (CR version 4, auto-reveal). The "fresh tasks + EMA" reasoning is weak (§3). Clipping is inert with one validator. Yuma3 is ON for new subnets. |
| #4 Sybil: "UID burn rises ×1.26" | Confirmed (`burn_increase_mult` 1.26, decay half-life 360). On testnet `min_burn` is 0.0005 τ, which is negligible. Add `collateral_lock_share` and coldkey grouping as secondary signals. |
| #5 private signed channels | Receiver binding is confirmed. The miner must `configure_verifier` (fail-closed) and enforce a permit + stake policy. On testnet, cheap staking gives permits. Consider timelocked responses. |
| #7 validator favoritism: hash committed before the round | Feasible on chain at zero fee. Grinding is still possible without drand mixing. |
| Prior research §1.2 / §1.3 | Emission-split rate limit is now 360 blocks, not weekly. Yuma3, `max_validators` 64 and immunity 5000 are the new-subnet defaults, not false / 128 / 4096. |
