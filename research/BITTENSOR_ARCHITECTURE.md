# Bittensor architecture and the Bittensor 11 SDK: research for Track 1 (Dec 2026)

Researched 2026-12-09. Sources are the `RaoFoundation/subtensor` monorepo at `main` (docs under `docs/`, SDK under `sdk/python/`), the rendered docs at https://bittensor.com/docs, and live read-only JSON-RPC queries against testnet and mainnet.

Legend:
- **[C] Confirmed** means the claim was read in source or docs, or measured live.
- **[I] Inferred** means it is my reasoning or extrapolation and has not been verified directly.

Short links used below:
- `GH:` = `https://github.com/RaoFoundation/subtensor/blob/main/`
- `DOCS:` = `https://bittensor.com/docs/`

Line numbers refer to the files as fetched today.

> **The docs domain has moved.** `https://docs.learnbittensor.org/*` now returns **301 → https://bittensor.com/docs** [C] (checked with WebFetch on `/questions-and-answers` and `/subnets/create-a-subnet`). The old pages still exist as source in `latent-to/developer-docs` (pushed 2026-12-04), but they describe the v9/v10 tooling. Treat them as legacy.

---

## 0. Track 1 feasibility facts (read this first)

### Live testnet state
These values were read on 2026-12-09 from `wss://test.finney.opentensor.ai:443` (testnet block 8,621,626, runtime `node-subtensor` spec 499). Mainnet runs the same spec.

| Fact | Value | Status / source |
|---|---|---|
| **Subnet creation cost on testnet** | **1.0 testnet TAO.** The runtime API `SubnetRegistrationRuntimeApi_get_network_registration_cost` returned 1.0. `NetworkMinLockCost` = 1.0 and `NetworkLastLockCost` = 1.0. | [C] live query (script `scratchpad/scripts/q_light.py`) |
| Lock-cost decay interval on testnet | `NetworkLockReductionInterval` = **100 blocks**. After a doubling, the cost returns to 1 tTAO within about 20 minutes. | [C] live |
| **Subnet creation rate limit on testnet** | `NetworkRateLimit` = **720 blocks (about 2.4 h)**. The limit is **network-wide**: one subnet registration per 720 blocks across the whole chain, not per coldkey. At query time the last registration was 1,055 blocks earlier, so the window was open. | [C] live, plus `GH:pallets/subtensor/src/utils/rate_limiting.rs` L29, L89 (`RegisterNetwork → NetworkRateLimit`, global `get_network_last_lock_block`) |
| Subnets on testnet | **696** (`TotalNetworks` = 696, 696 `NetworksAdded` keys, highest netuid 695). `SubnetLimit` = 1024. 4 subnets were created in the last 24 h, 33 in the last 7 days and 84 in the last 30 days. 498 have had `start_call` (have a `FirstEmissionBlockNumber`). | [C] live (`scratchpad/scripts/q2.py`) |
| Subnet immunity on testnet | `NetworkImmunityPeriod` = 864,000 blocks (about 120 days). There are 328 free slots before price-based pruning starts. | [C] live |
| Activation delay (`start_call`) | `StartCallDelay` storage is unset, so the runtime default `InitialStartCallDelay = 0` applies. **`start_call` can be called right after registration.** | [C] live, plus `GH:runtime/src/lib.rs` L1071, and `GH:pallets/subtensor/src/subnets/subnet.rs` L643 checks `reg_block + StartCallDelay` |
| **Neuron (UID) registration cost on testnet** | `Burn` across all 696 testnet subnets: min about 0, **median 0.0005 tTAO**, max 1.0 tTAO. A new subnet starts at `InitialBurn` = 0.1 TAO, clamped between `min_burn` 0.0005 and `max_burn` 100. The price decays per block and rises ×1.26 per registration. | [C] live; `GH:runtime/src/lib.rs` L1036-1040; `GH:docs/guides/subnets.mdx` L160-162 |
| Minimum stake to set weights on testnet | `StakeThreshold` is unset, so the default is **0** (`GH:pallets/subtensor/src/lib.rs` L1437-1439). For comparison, mainnet's is 1,000 TAO-equivalent. The subnet owner's UID always gets a validator permit. | [C] live; `GH:docs/guides/validating.mdx` L44-55 |
| **How to get testnet TAO** | **No faucet exists for the public testnet.** The `faucet` extrinsic is compiled only with the `pow-faucet` feature for localnet. The only documented route is the legacy docs: *"Inquire in Discord to obtain TAO on Bittensor test network"*, linking to Discord channel `799672011265015819/1107738550373454028`, thread `1331693251589312553`. The current bittensor.com/docs never explains how to obtain test TAO. The Bittensor Discord invite is https://discord.gg/bittensor (from the monorepo README). | [C] `latent-to/developer-docs` `docs/subnets/create-a-subnet.md` L70; `GH:docs/guides/local-development.mdx` L69-73; `GH:README.md` L14. The claim that the faucet is absent on testnet is [I]: it is only documented as "disabled on mainnet". |
| Recommended dev path | A local devnet is documented as the fastest path. Docker image `ghcr.io/raofoundation/subtensor-localnet:devnet` (also `:testnet`, `:main`). It runs 0.25 s fast blocks, pre-funds Alice with 1,000,000 TAO, ships with subnets 0 and 1, and the page includes a full owner/validator/miner loop. | [C] `GH:docs/guides/local-development.mdx` L10-151 (DOCS:guides/local-development) |
| **End-to-end "subnet on testnet" doc** | There is no single testnet walkthrough in the v11 docs. The closest pages: **DOCS:guides/subnets** (create, activate, hyperparameters, bootstrap), **DOCS:guides/local-development** (full lifecycle on localnet, then switch `--network test`), DOCS:guides/mining, DOCS:guides/validating, DOCS:guides/signed-requests. The legacy testnet walkthrough is `latent-to/developer-docs/docs/subnets/create-a-subnet.md`, which uses old btcli v9 commands. | [C] |
| **Official subnet template** | **None is current.** `bittensor-subnet-template` is archived (RaoFoundation org, last push 2026-07-10), and the monorepo contains no template or example subnet (no path matches in the 4,838-file tree). The closest official building blocks are the FastAPI miner recipe and the httpx validator recipe in `GH:docs/guides/signed-requests.mdx` (sections "Serving: FastAPI" and "Querying: httpx"). | [C] `gh api orgs/RaoFoundation/repos`; repo tree search |
| **Transport in v11** | **Axon, Dendrite and Synapse have been removed from the SDK.** Miners and validators talk over plain HTTP that you write yourself, authenticated with hotkey-signed `btauth/1` headers via `bt.http_auth.sign/verify`. The chain still stores the endpoint through `ServeAxon` (ip:port). | [C] `GH:sdk/python/README.md` ("does not implement the neuron networking layer (axon/dendrite/synapse)"); `GH:docs/migration.mdx` L455-480 |
| Platform | Mining and validating are **not supported on Windows**. Use WSL2 or Linux. No Windows wheels are published; pip falls back to a Rust source build. | [C] `GH:docs/guides/mining/index.mdx` L23-24; `GH:docs/migration.mdx` L79-82. Observed: `pip install bittensor==11.3.8` on native Windows/Py3.14 started compiling with cargo and had not finished when this file was written. |

### Mainnet comparison
These values were read from `wss://entrypoint-finney.opentensor.ai:443` (block 9,683,142, spec 499).

| Fact | Value |
|---|---|
| Subnet registration cost **now** | **≈ 225 TAO** (runtime API 224.97). `NetworkLastLockCost` = 171.18 and `NetworkMinLockCost` = **1.0** TAO. [C] live |
| Rate limit / decay | `NetworkRateLimit` = 10,800 blocks (about 36 h, network-wide). `NetworkLockReductionInterval` = 28,800 blocks (about 4 days). [C] live |
| Count / limit | `TotalNetworks` = 136, `SubnetLimit` = 160. Immunity for new subnets is `NetworkImmunityPeriod` = 432,000 blocks (about 60 days). [C] live |
| Stake threshold | `StakeThreshold` = 1,000 TAO (raw 1e12). [C] live |

> ⚠️ The **docs disagree with live chain state**. `GH:docs/guides/subnets.mdx` L22-28 and L265-270 give a 1,000 TAO floor, 7,200-block rate limit, 100,800-block decay, 128-subnet limit and 1,296,000-block immunity. The legacy docs give 14,400 blocks. **Trust the live storage values.** Those docs values are runtime *defaults* (`GH:runtime/src/lib.rs` L1054-1059) that governance has since overridden.

### Time to first testnet subnet [I]

1. **Get testnet TAO.** Post a request on Discord and ask for about 10–20 tTAO. This is the main schedule risk because it depends on a human responding. Plan for **hours to 2 days**.
2. Set up WSL2 or Linux, install `bittensor==11.3.8`, and create 3 wallets (owner, validator, miner). About 30 min.
3. Register the subnet with `btcli tx register-subnet -n test -w owner`. This costs about 1 tTAO. If someone else registered within the last 720 blocks, wait up to about 2.4 h.
4. Run `btcli tx start-call --netuid N -n test -w owner` immediately (the delay is 0).
5. Register the validator and miner UIDs with `btcli tx burned-register --netuid N -n test`. This costs about 0.1 tTAO or less each.
6. The miner runs `serve-axon`.
7. The validator scores the miner and calls `bt.set_weights(...)`. Commit-reveal is on by default and is revealed automatically after 1 tempo of 360 blocks (about 72 min).
8. Emissions or incentive become visible in the metagraph after roughly 1–2 tempos. About 1.5–3 h.

**Total:** once tTAO is in hand, the chain-side setup fits in **a single day**. Developing the incentive mechanism first on localnet (fast blocks) is the documented and cheapest loop.

**Recommended hackathon hyperparameters [I]:**
- Keep `commit_reveal_weights_enabled` on. It is the default, and it is a judging-relevant anti-copy feature.
- Set `immunity_period > commit_reveal_period × tempo`. The docs warn about this in `GH:docs/guides/validating.mdx` L195-197.
- Consider `epoch_consensus = Null` if only one validator exists (see §1.6).

---

## 1. Architecture as of today

### 1.1 Chain, subnets, roles [C]

- **Chain.** Subtensor is a Substrate chain with 12 s blocks.
- **Networks.** `finney` is mainnet. `test` is the public testnet at `wss://test.finney.opentensor.ai:443`. `devnet` is at `wss://dev.chain.opentensor.ai:443`. `local` is `ws://127.0.0.1:9944`. (`GH:docs/concepts/network.mdx` L17-33)
- **Endpoint rate limits.** Public endpoints allow about 1 request/s per IP, so run your own node for serious workloads. (`GH:docs/guides/local-development.mdx` L158-163)
- **Subnet membership.** Each subnet has a netuid, an owner coldkey, miners, validators, and a TAO↔alpha pool. Netuid 0 is root. (`GH:docs/concepts/network.mdx` L35-54)
- **UIDs.** The default is `max_allowed_uids` = 256 (floor 64). Under Yuma, `max_allowed_uids × mechanism_count ≤ 256`. Registering on a full subnet evicts the lowest-emission non-immune UID; ties evict the older registration. If every UID is immune, the lowest-scoring immune UID is pruned anyway. The owner hotkey is permanently immune (limit 1 by default, maximum 10). (`GH:docs/guides/mining/index.mdx` L86-107; `GH:docs/guides/subnets.mdx` L163, L177)
- **Immunity period.** The default is 4,096 blocks (about 13.7 h). It is owner-settable. (`GH:docs/guides/subnets.mdx` L159; `GH:runtime/src/lib.rs` L1020)
- **Keys.** The coldkey holds funds, registration and ownership. The hotkey handles weights and serving. (`GH:docs/concepts/network.mdx` L104-113)
- **Subnet registration is a two-step commitment.** First `register-subnet`, then `start-call`. The full lock becomes the pool's initial TAO reserve; it is not refundable and nothing is recycled. (`GH:docs/guides/subnets.mdx` L11-42)
- **Subnet deregistration.** When the subnet limit is reached, the non-immune subnet with the lowest EMA price is pruned. (`GH:docs/guides/subnets.mdx` L263-270)
- **Registration queueing.** On a full chain the registration can queue (`NetworkRegistrationQueued`). The SDK waits for `NetworkAdded`. (`GH:docs/migration.mdx` §"Registration, hyperparameters")

### 1.2 Dynamic TAO: alpha tokens, pools, emissions [C]

- **TAO emission.** Base TAO emission halves on total-issuance thresholds. The first halving was in December 2025, so emission is now 0.5 TAO/block (about 3,600 TAO/day). (`GH:docs/concepts/emissions.mdx` L14-32)
- **Alpha tokens.** Each subnet has its own alpha token with a 21M cap. Per block the subnet mints `alpha_out` (≤1, for participants) plus `alpha_in` (pool injection). (L48-68)
- **Cross-subnet emission split.** Shares follow each subnet's **EMA alpha price** (`price_ema_i / Σ`), scaled by `1 − MinerBurned`, then passed through a sigmoid **emission gate** (`theta` = the 32nd-highest share, h = 3). The EMA starts near zero for new subnets, with `halving_blocks` = 201,600. (L72-127)
- **Pools.** Pools are Balancer-style weighted pools, starting 0.5/0.5, and protocol-owned by default. (L131-143)
- **Per-tempo split.** The default is **18% owner / 41% miners / 41% validators+stakers**. Since "Etao" the owner can set it with `btcli subnets emission` within these bounds: owner ≤33%, validator ≤50%, miner ≥33%, at most once per week. Root's baseline share comes off the top of the validator slot. (L145-181; `GH:docs/guides/subnets.mdx` L123-128)
- **Owner cut can be auto-locked** into conviction via `owner_cut_auto_lock_enabled` (default false in the v11 docs). The legacy docs say it is locked automatically. Check the live hyperparameter before relying on either. (`GH:docs/guides/subnets.mdx` L129-132 vs legacy `create-a-subnet.md` L129-131)
- **Do not mine on the owner hotkey.** Miner emission sent to owner hotkeys is burned or recycled. (`GH:docs/guides/subnets.mdx` L134-140)
- **Stake weight.** Stake weight = `alpha_stake + tao_stake × TaoWeight`, with TaoWeight = 0.18 on mainnet. (`GH:docs/concepts/network.mdx` L66-71)

### 1.3 Yuma Consensus [C]

- **Two variants.** Per subnet, `yuma3_enabled` (default **false**) selects **Yuma 2** (classic) or **Yuma 3**. `yuma_version` is a derived reading (2 or 3). (`GH:docs/hyperparameters/yuma-version.mdx`; `GH:docs/guides/subnets.mdx` L172)
- **Epoch pipeline.**
  - Filtering: self-weights are dropped (except the owner's), as are weights from non-permit validators and stale weights.
  - Consensus is the stake-weighted median at kappa ≈ 0.5, and weights above consensus are clipped.
  - Incentive comes from normalized rank.
  - Bonds use an EMA (`bonds_moving_avg` 900,000, so alpha = 0.1).
  - Dividends = bonds × incentive.
  - The trust and rank vectors are deprecated, so the metagraph returns them empty.
  - With no valid weights, emission falls back to stake. (`GH:docs/concepts/emissions.mdx` L210-284)
- **Liquid alpha.** `liquid_alpha_enabled` (default false) gives a dynamic per-pair bond EMA between `alpha_low` 0.7 and `alpha_high` 0.9. **It only takes effect with Yuma3 on.** (L264-278; `GH:docs/guides/validating.mdx` L225-238)
- **Permits and activity.** Validator permits go to the top-K by stake weight (K = 128 by default). `activity_cutoff_factor` 13,889 ‰ of tempo gives about 5,000 blocks at tempo 360. (`GH:docs/guides/validating.mdx` L37-69)
- **Tempo.** The default is 360 blocks (about 72 min). The owner can set it within 360–50,400. (`GH:docs/guides/subnets.mdx` L158)

### 1.4 Weight setting and commit-reveal [C]

- **One entry point.** Use `bt.set_weights(netuid, {uid: w}, wallet=..., hotkey=...)` or the intent `bt.SetWeights`. It clips, normalizes and quantizes to u16, then **automatically picks plain or timelocked commit** depending on the subnet. (`GH:docs/guides/validating.mdx` L71-122)
- **Rate limit.** `WeightsSetRateLimit` defaults to 100 blocks. There is also a version-key gate (`IncorrectWeightVersionKey`). (L146-156)
- **Commit-reveal is on by default for new subnets.** (`GH:docs/hyperparameters/commit-reveal-weights-enabled.mdx`)
- **Current form (CRv3).** Weights are **timelock-encrypted to a drand *quicknet* round** (3 s rounds), and the chain auto-decrypts at reveal. There is **no manual reveal**. `commit_reveal_period` defaults to 1 tempo (range 1–100). (`GH:docs/guides/validating.mdx` L169-215; `GH:docs/hyperparameters/commit-reveal-period.mdx`; `GH:docs/guides/timelock.mdx` L6-16)
- **Legacy hash flow.** The salted-hash commit/reveal (`bt.RevealWeights`) remains only for legacy use.
- **Mechanisms.** A subnet can run several scoring mechanisms ("subsubnets"). The default limit is 2, the hard maximum 16. Each runs its own Yuma, with `mechid` on SetWeights. (`GH:docs/guides/subnets.mdx` L226-261)

### 1.5 Metagraph and UIDs [C]

- **Access.** `client.subnets.metagraph(netuid)` returns a typed object iterable per neuron, with fields such as `n.axon` (`"ip:port"` or None), stake, validator_permit, incentive and emission. The v10 NumPy arrays (`S`, `W`, `B`, `I`, ...) and `sync()` / `save()` are gone. (`GH:docs/migration.mdx` L290-327; `GH:docs/concepts/client.mdx` L77-115)
- **CLI.** `btcli query metagraph --netuid N --json`.
- **Emission field.** The metagraph emission field is the per-tempo payout in rao of alpha. (`GH:docs/concepts/emissions.mdx` L198-206)

### 1.6 Null consensus (new, relevant for small subnets) [C]

- **Selection.** The owner can set `epoch_consensus = Null` (`btcli hparams set --name epoch_consensus --value Null`).
- **How it works.** Exactly one validator holds the permit: the highest stake weight. Its weights directly determine miner rewards. Dividends are pro-rata to all positive stake. There are no bonds. Capacity rises to ≤2,500 UIDs. (`GH:docs/guides/null-consensus.mdx` L1-46; `GH:docs/hyperparameters/epoch-consensus.mdx`)
- **[I] Why it matters here.** For a hackathon subnet with one owner-run validator, Null makes the payout path deterministic and easy to demonstrate. Yuma is still the "canonical" choice for showing mechanism robustness to judges.

### 1.7 Axon / Dendrite / Synapse status in v11 [C]

- **Removed from the SDK.** v11 has **no** miner/validator networking stack: `bt.Axon`, `bt.Dendrite`, `bt.Synapse`, `bt.StreamingSynapse`, `bt.SubnetsAPI` and `bt.Tensor` are gone. (`GH:docs/migration.mdx` L455-462; `GH:sdk/python/README.md` "does not implement the neuron networking layer")
- **Replacements:**

  | Old (v10) | v11 replacement |
  |---|---|
  | Axon server | your own HTTP server (FastAPI recipe) |
  | Dendrite client | your own client (httpx recipe) |
  | Synapse | your own pydantic/JSON models |
  | hotkey signing | **`bt.http_auth.sign/verify`** using the **btauth/1** wire format (`X-Bittensor-*` headers, sr25519 signature over method + path + body-hash + nonce + sender + receiver) |
  | `blacklist_fn` | a metagraph check (registered, validator_permit, minimum stake) |

  Sources: `GH:docs/migration.mdx` L463-471; `GH:docs/guides/signed-requests.mdx` L1-140 and the FastAPI/httpx recipes.
- **Still on chain.** `bt.ServeAxon(netuid, ip, port)` / `serve-axon-tls` publishes the endpoint; it does not start a server. (`GH:docs/guides/mining/index.mdx` L114-126)
- **Legacy compatibility.** A v10-header verification recipe exists for transition. (`signed-requests.mdx` §"Accepting legacy (v10 SDK) callers")
- **Also new: "Services".**
  - Validators or owners publish a JSON service document URL (`set-service`) describing OpenAPI/MCP endpoints and payments.
  - Payment is either **gamma** spent at the hotkey (via btauth/1) or x402.
  - This is the new official app-facing interface. (`GH:docs/guides/services.mdx` L1-106)

---

## 2. Bittensor 11 SDK for subnet builders [C]

Sources: `GH:sdk/python/README.md`; `GH:docs/sdk.mdx`; `GH:docs/concepts/client.mdx`; `GH:docs/migration.mdx`.

### Install and CLI
- One package: `pip install bittensor` (11.x). It includes the CLI (`btcli`) and the wallet (`bittensor.wallet`), and supersedes `bittensor-cli` and `bittensor-wallet`.
- Supported on Python 3.10–3.14, Linux and macOS.
- The CLI is generated from the SDK registries:
  - every read is a `btcli query <name>`,
  - every mutation is a `btcli tx <name>`,
  - `--dry-run`, `--json`, `-n test` and `-y` work on every command.

### Connection: `bt.Subtensor`
- A single class: blocking when used directly, async when awaited (`async with bt.Subtensor("test") as client:`).
- **`AsyncSubtensor` is gone.** `mock=True` and `config=` are gone; test against localnet instead.
- Reads use typed namespaces, for example:
  - `client.subnets.metagraph(netuid)`
  - `client.subnets.subnet_registration_cost()`
  - `client.subnets.burn(netuid)`
  - `client.neurons.all(netuid)`
  - `client.weights.weights(netuid)` / `.bonds()`
  - `client.balances.get(ss58)`
- Generic access: `client.read(name, **kw)`, `client.query(bt.storage...)`, `client.runtime(bt.runtime_api...)`.
- Timing helpers: `client.wait_for_epoch(netuid)` and `client.at(block)` snapshots.

### Writes: intent dataclasses
- Every write is an intent dataclass passed to `client.plan(intent, wallet)` (preview) and then `client.execute(intent, wallet)`, which returns an `ExtrinsicResult` with `error.code` and `error.remediation`.
- Builder-relevant intents: `RegisterSubnet`, `StartCall`, `BurnedRegister`, `PowRegister`, `ServeAxon`, `ServeAxonTls`, `SetWeights`, `CommitWeights`, `RevealWeights` (legacy), `SetHyperparameter`, `SetSubnetIdentity`, `SetMechanismCount`, `SetChildren`, `AddStake`, `SetService`.
- Shortcut: `bt.set_weights(...)` is blocking, preflighted, retries, and raises on failure.

### Wallet and safety
- Wallet: `bt.Wallet("coldkey/hotkey")` or `from bittensor.wallet import Wallet`. Keyfiles are compatible with v10.
- Non-interactive unlock: `BT_WALLET_PASSWORD` or `BT_WALLET_PASSWORD_FILE`.
- On localnet a raw `Keypair.create_from_uri("//Alice")` is accepted wherever a wallet is.
- `bt.Policy(max_spend_tao=..., allowed_netuids=[...])` is a spend guard. It blocks `RegisterSubnet` and `BurnedRegister` until raised, because their prices float.
- `Balance` is unit-tagged as TAO or alpha(netuid) and will not mix units.

### Breaking changes v10 → v11 (`GH:docs/migration.mdx`)
1. The `Subtensor` methods (about 165) were replaced by namespaces plus intents.
2. `AsyncSubtensor` was removed.
3. The metagraph is a typed object (no NumPy, no `sync`).
4. **Axon, Dendrite and Synapse were removed.**
5. `bt.config`, argparse plumbing, `bt.logging` and `weight_utils` were removed.
6. Environment variables were renamed (`BT_SUBTENSOR_NETWORK→BT_NETWORK`, `BT_WALLET_NAME→BT_WALLET`). The CLI flags changed (`--wallet.name→-w`, `--no-prompt→--yes`).
7. Results are `ExtrinsicResult` with error codes.
8. Stake operations have 5% slippage protection by default.
9. Runtime changes include owner tempo set via AdminUtils, queued subnet registration, and timelock auto-reveal.

### Template or example status [C]
- There is no current official subnet template.
- `RaoFoundation/bittensor-subnet-template` is **archived** and is built on the v10 Axon/Dendrite.
- The monorepo has no example subnet.
- Usable official references are the FastAPI miner and httpx validator snippets in `docs/guides/signed-requests.mdx`, plus the localnet lifecycle in `docs/guides/local-development.mdx`.
- **[I]** Any community or archived template has to be ported, replacing Axon/Dendrite with HTTP + `bt.http_auth`. The team's own minimal template would be a differentiator.

---

## 3. Testnet practicalities (detail)

### Measured values and budget
- **Live values:** see §0. Cost **1 tTAO**. Rate limit **720 blocks, network-wide**. **696** subnets exist. Neuron burn has a median of **0.0005 tTAO** and a new-subnet default of 0.1.
- **Budget [I]:**

  | Item | tTAO |
  |---|---|
  | Subnet lock | 1 |
  | 2–4 UID registrations at ≤0.1 each | up to 0.4 |
  | Optional validator stake | a few |
  | Transaction fees | small |
  | **Total** | **≈ 3–5** |

  Ask for 10–20 tTAO to have margin, including possible doubling (1→2) if someone registers just before you.

### Getting tTAO and choosing a network
- **Getting tTAO:** ask on Discord (legacy official instruction, §0). There is no public faucet and the current docs say nothing on the subject. **[I]** Ask early: the lead time is the critical path.
- **Localnet:** this is the documented development path. Docker `ghcr.io/raofoundation/subtensor-localnet:devnet` (or `:testnet` to match testnet code). Append `False` for real 12 s blocks when testing timing. In fast-blocks mode every block-based clock runs 48× faster. (`GH:docs/guides/local-development.mdx`)

### Testnet command sequence (v11 CLI)
From the localnet loop with `--network test` substituted. [C] for commands, [I] for the order on testnet:

```bash
btcli config set network test
btcli query subnet-registration-cost --json
btcli tx register-subnet -w owner --dry-run && btcli tx register-subnet -w owner
btcli tx start-call --netuid N -w owner
btcli tx burned-register --netuid N -w validator
btcli tx burned-register --netuid N -w miner
btcli tx serve-axon --netuid N --ip <ip> --port 8091 -w miner -H default
btcli query metagraph --netuid N --json
```

---

## 4. Mainnet subnet registration cost (for GTM / roadmap)

- **Measured 2026-12-09: ≈ 225 TAO** (live runtime API). The last lock was 171 TAO, the minimum lock is 1 TAO, and the price doubles after each registration then decays over about 4 days. At most one registration happens about every 36 h, and the subnet limit is 160 (136 used). [C]
- **Order of magnitude: 10²–10³ TAO** [I]. It can spike after a cluster of registrations.
- **Other costs:**
  - The lock becomes the subnet's pool TAO reserve and is not refunded.
  - New-subnet immunity on mainnet is 432,000 blocks (about 60 days, live). After that the subnet is exposed to price-ranked pruning once the limit is full. [C live; docs still say about 6 months]
- **Alternatives:**
  - Crowdloan plus lease (`create-crowdloan`, `register-leased-network`). The contributor share is a percentage of the 18% owner cut. (`GH:docs/guides/subnets.mdx` L302-330) [C]
  - On mainnet, validators need stake: the threshold is 1,000 TAO-equivalent, and the practical bar is about 20k. Bootstrap by asking a root validator to parent your validator as a childkey (`set-children`). (`GH:docs/guides/validating.mdx` L30-35; `GH:docs/guides/subnets.mdx` L332-339) [C]

---

## 5. Official guidance on incentive-design pitfalls [C]

- **Weight copying.** Copiers submitting the stake-weighted median historically earned better vtrust than honest validators. Commit-reveal (timelocked, drand) is the official defense.
  - It only works if miner rankings **change** within the concealment window. If performance is static, copying still pays.
  - Owners must keep `immunity_period > commit_reveal_period × tempo`.
  - On-chain scores lag by the reveal period.

  Source: `GH:docs/guides/validating.mdx` L169-206.
- **Validator collusion / cabals.**
  - Yuma is resilient when the majority of stake is honest (≥ kappa).
  - Weights above consensus are clipped, and the bonds penalty reduces cabal rewards.
  - Lowering kappa lets smaller cabals manipulate rewards.
  - Higher bonds penalty sends more emission to the honest majority.

  Source: `GH:docs/internals/consensus.mdx` L26-55, L266, L288.
- **Sybil / UID squatting.**
  - The dynamic registration burn rises ×1.26 per registration and decays, so registration rushes get expensive.
  - The owner can opt into **miner collateral**. Sybils and squatters never earn, so their lock is never released; cheaters lose it through validators' off-chain blacklisting.

  Source: `GH:docs/guides/mining/collateral.mdx` L8-20; `GH:docs/guides/mining/burn.mdx`; `GH:docs/guides/subnets.mdx` L160-162, L183-193.
- **Owner self-dealing.** Miner emission directed at owner hotkeys is burned or recycled, *and* it reduces the subnet's TAO emission share through `MinerBurned`. (`GH:docs/concepts/emissions.mdx` L84-92)
- **Request privacy.** Requests carry no confidentiality guarantee in either direction, so subnets are not a channel for private data. Timelock can hide payloads from colluding validators until a round. (`GH:docs/guides/mining/index.mdx` L132-135; `GH:docs/guides/signed-requests.mdx` §"Composing with timelock")
- **Discovery lag.** New miners score zero until validators refresh the metagraph. Immunity is the runway for this. (`GH:docs/guides/mining/index.mdx` L146-156)

---

## Appendix: how the live numbers were obtained

These are read-only JSON-RPC queries (`state_call`, `state_getStorage`, `state_getKeysPaged`, `state_queryStorageAt`). No keys or wallets were used.

The scripts are in `C:\Users\eric\AppData\Local\Temp\claude\s\223279979235\scratchpad\scripts\` (`q_light.py`, `q2.py`), with raw outputs in `...\scratchpad\testnet_light.txt`, `testnet_subnets.txt` and `mainnet_query.txt`.

Storage layouts come from `GH:pallets/subtensor/src/lib.rs`: `NetworkMinLockCost` L2570, `NetworkRateLimit` L2631, `StartCallDelay` L2566, `Burn` L3004 (Identity-hashed, keyed by u16 netuid), and `RateLimitKey::NetworkLastRegistered` index 2 at L4617.

To re-check with the SDK on WSL or Linux:

```python
bt.Subtensor("test").subnets.subnet_registration_cost()
```
