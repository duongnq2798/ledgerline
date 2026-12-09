# Bittensor testnet read-only probe (SDK 11.3.8, network "test")

Run 2026-12-09 on ledgerline-vps. All values below are quoted from real run output. Read-only: no wallet loaded, no extrinsic submitted.

## 0. Cache-redirect guarantee
SDK source: every on-disk path derives from `Path.home()/".bittensor"` (`config.py:12-18`, `_transport/runtime.py:61`, `protected_account.py:22`, ...). Overrides exist: `BITTENSOR_RUNTIME_CACHE_DIR`, `BTCLI_CONFIG`, `BTCLI_TOKEN_SYMBOLS_CACHE`, `BTCLI_SUBNET_NAMES_CACHE`, `BTCLI_PROXIES_PATH`, `BTCLI_ADDRESSES_PATH`, `BTCLI_MULTISIGS_PATH`, `BTCLI_MULTISIG_CACHE`. Probes ran with `HOME=~/ledgerline/.cache/home`, `TMPDIR`, all the env vars above, `PYTHONDONTWRITEBYTECODE=1`, and a guard that asserted `Path.home()` before connecting:
```
HOME /root/ledgerline/.cache/home | tokcache /root/ledgerline/.cache/home/ts.json | rtc /root/ledgerline/.cache/home/rtc
```
After the runs, `find /root/.bittensor -newer <probe start>` returned nothing; files created were only `.cache/home/{rtc/md1-8f9cf856bf558a14-499.bin,ts.json,sn.json}` (runtime spec_version 499).

## 1. Drand (`bt.storage.Drand`)
```
last 34670760 <class 'int'>
oldest 34454761 <class 'int'>
retained last-oldest 215999
pulse {'round': 34670760, 'randomness': '0x0ab102a94fa60f90cb6790659820b40ac21c1d0b9d49d7e9e6ccca6bc7b07f89', 'signature': '0xa8f0dbf8ca8b78a2024d623fdf44060438d3b0349bedb1545515cdb9041d2b24a3ea6de3057ba6e2fb8d0e035d709d3a'} <class 'dict'>
 field round int 34670760
 field randomness str '0x0ab1...7f89' len 66     (0x + 64 hex = 32 bytes)
 field signature str '0xa8f0...9d3a' len 98      (0x + 96 hex = 48 bytes)
newer None
oldest pulse type <class 'dict'>
older-than-oldest None
current_round 34670768 last 34670760 lag 8
```
- `Pulses[round]` decodes to a `dict` with keys `round` (int), `randomness` (0x-hex **str**, 32 bytes), `signature` (0x-hex **str**, 48 bytes). Not `bytes`.
- Retention: 215999 rounds below last (216000 rounds incl. both ends) = 216000 x 3 s = 7.5 days at quicknet's 3 s period.
- Round newer than last: `None`. Round older than oldest: `None`.
- Lag: `bt.timelock.current_round()` (local clock) was 8 rounds (~24 s) ahead of `LastStoredRound` in this single sample. A timelock reveal_round must therefore be treated as readable on chain only after roughly 8+ extra rounds; one sample only, lag not characterised over time.

## 2. Commitments read shape
`client.subnets.commitments(n)` over n=1..60 returned non-empty for many netuids (counts: 1:3, 2:6, 8:11, 11:1, 14:2, 16:4, 17:3, 18:7, 28:10, 52:8 ...). My first "hash-like" hit (netuid 14) was a FALSE POSITIVE: the text "sha256:" was inside a revealed JSON string (`"digest": "sha256:c13008b2..."`). Also, `CommitmentOf[1, hk]` returned `None` for a hotkey listed by `subnets.commitments(1)` because that entry had uid=None (deregistered) and only `revealed=[...]` history.

Reliable method: `client.query_map(bt.storage.Commitments.CommitmentOf)` returned 1450 rows; keys are tuples `(netuid, hotkey_ss58)`, values are dicts. Field variants seen across all 1450 entries: `{'Raw*': 1197, 'ResetBondsFlag': 36, 'Sha256': 300, 'BigRaw': 45, 'None': 4, 'TimelockRevealFailed': 1}`. Max fields in any existing entry: 3.

Raw `CommitmentOf` values (verbatim):
```
Sha256   (521, '5E4xBuNtHrzBAGVCs7KTj6c8mrsV9owTQzcG8z288eP3zpDo'):
  {'deposit': 0, 'block': 8083024, 'info': {'fields': [{'Sha256': '0x4adf0e5081289507cbd6f3227ae1cfbeb9f1989dea1c07bbca846e39b7f46be4'}]}}
Raw67    (256, '5CFwgc3X...'):
  {'deposit': 0, 'block': 5791177, 'info': {'fields': [{'Raw67': '0x6a616d6573626f6b65722f736e39362d...'}]}}
BigRaw   (561, '5H6iMgmn...'):
  {'deposit': 0, 'block': 7977447, 'info': {'fields': [{'BigRaw': 'bn1:{"H":10,"c":"28706a3f...",...}'}]}}   <-- value was a plain str here, NOT 0x-hex
unit variants: {'fields': ['ResetBondsFlag']} ; {'fields': ['None', {'BigRaw': '0x0200c900...'}, 'None']}
TimelockRevealFailed: {'fields': [{'Raw4': '0xdeadbeef'}, {'TimelockRevealFailed': {'encrypted': '0xdeadbeef', 'reveal_round': 5286000}}]}
```
- `fields` is a flat list of one-key dicts (payload variants) or bare strings (unit variants such as `'None'`, `'ResetBondsFlag'`). Variant name encodes length for Raw: `Raw<N>`.
- Sha256 value: 0x-hex **str** (66 chars), Python type `str`.
- Raw/BigRaw: usually 0x-hex str; the BigRaw example above shows a decoded plain text str, so decoders must handle both (check for `0x` prefix and fall back).
- Entries cleaned up: `deposit` is `0` (int) in raw; SDK wrappers show `τ0.000000000`.
- Wrapper outputs for the Sha256 hotkey:
```
c.read("commitment", netuid=521, hotkey_ss58=hk) -> Commitment(block=8083024, deposit=τ0.000000000, data='', fields=[{'Sha256': '0x4adf...6be4'}])
c.subnets.commitments(521)[hk] -> NeuronCommitment(hotkey='5E4x...', netuid=521, uid=56, block=8083024, queried_block=8622772, deposit=τ0.000000000, data='sha256:0x4adf...6be4', encrypted=False, reveal_round=None, revealed=[])
```
  `Commitment.data` is `''` for a hash-only commitment (hash is only in `.fields`); `NeuronCommitment.data` is `'sha256:0x...'`.

## 3. Commitment write encoding, offline (no signing, no submit)
Pure encode path exists: `client.compose(call)` (`client.py:612`, `sync.py:497`, `_substrate.py:641` -> `raw.compose_call`; `codec.py:234 compose_call` returns `CallBytes(data, spec_version)`). It needs a connection only to fetch runtime metadata; nothing is signed or sent. Also `client.plan(intent, wallet)` and `estimate_fee` exist but need a wallet; not used.

Constants (via `bt.constants.Commitments`, `client.constant`):
```
CONST FieldDeposit 0
CONST InitialDeposit 0
CONST MaxFields 3
```
Results of `c.compose(bt.calls.Commitments.set_commitment(netuid=1, info=...))` with h = b"\x11"*32:
```
OK   {"fields":[{"Sha256":h}]}              -> 1200010004831111...11   (Sha256 bytes)
OK   {"fields":[[{"Sha256":h}]]}            -> 1200010004831111...11   (nested list form IDENTICAL bytes to flat)
OK   {"fields":[{"Sha256":"0x"+hex}]}       -> 1200010004831111...11   (0x-hex str also accepted, same bytes)
OK   {"fields":[{"Raw32":h}]}               -> 12000100042111...11
OK   {"fields":[{"Raw5":b"hello"}]}         -> 12000100040668656c6c6f
FAIL {"fields":[{"Raw6":b"hello"}]}         -> ValueError expected 6 bytes, got 5
OK   {"fields":[{"Raw32":"0x"+hex}]}        -> 12000100042111...11
OK   {"fields":[{"BigRaw":b"a"*200}]}       -> 120001000488210361616161...
FAIL {"fields":[{"Sha256":h[:31]}]}         -> ValueError expected 32 bytes, got 31
OK   {"fields":[{"Raw32":h},{"Sha256":h}]}  -> 12000100082111...1183 1111...11 (2 fields)
OK   {"fields":[]}                          -> 1200010000
```
Decoding the bytes: `12 00` = pallet 18 / call 0 (`set_commitment`), `0100` = netuid 1 (u16 LE), compact length of fields (04 = 1, 08 = 2), then variant index byte: `0x83` = Sha256 (131), `0x21` = Raw32 (None=0, Raw0=1 ... Raw<N> = N+1), `0x06` = Raw5. BigRaw(200 bytes) = variant byte `0x88` then SCALE compact(200) = `21 03`, then the payload (from the output `12000100048821036161...`).
Notes: encoding is validated against metadata (lengths must match RawN/Sha256 exactly) but `MaxFields` (3) is NOT enforced at compose time (the 2-field case passed; a 4-field case was not tested). Compose does not prove the chain will accept it (rate limits, `AccountNotAllowedCommit`, `SpaceLimitExceeded` are runtime errors).

## 4. Hyperparameters (testnet, spec 499, block ~8622775)
`c.read("subnet_hyperparameters", netuid=1)` returns a flat `dict`. Exact keys (identical set for netuids 1, 14, 521):
```
epoch_consensus, kappa, immunity_period, min_allowed_weights, max_weights_limit, tempo, weights_version,
weights_rate_limit, activity_cutoff, activity_cutoff_factor, registration_allowed, target_regs_per_interval,
min_burn, max_burn, burn_half_life, burn_increase_mult, bonds_moving_avg, max_regs_per_block, serving_rate_limit,
max_validators, commit_reveal_period, commit_reveal_weights_enabled, alpha_high, alpha_low, liquid_alpha_enabled,
alpha_sigmoid_steepness, yuma_version, subnet_is_active, transfers_enabled, bonds_reset_enabled,
user_liquidity_enabled, owner_cut_enabled, owner_emission, validator_emission, miner_emission,
owner_cut_auto_lock_enabled, min_childkey_take, collateral_lock_share, collateral_drain_ratio, gamma_enabled
```
Full dict, netuid 1:
```
{"epoch_consensus": 0, "kappa": 32767, "immunity_period": 0, "min_allowed_weights": 1, "max_weights_limit": 65535, "tempo": 99, "weights_version": 0, "weights_rate_limit": 100, "activity_cutoff": 4950, "activity_cutoff_factor": 50000, "registration_allowed": true, "target_regs_per_interval": 2, "min_burn": 500000, "max_burn": 100000000000, "burn_half_life": 360, "burn_increase_mult": 23242897532874035200, "bonds_moving_avg": 900000, "max_regs_per_block": 1, "serving_rate_limit": 50, "max_validators": 128, "commit_reveal_period": 1, "commit_reveal_weights_enabled": true, "alpha_high": 58982, "alpha_low": 45875, "liquid_alpha_enabled": false, "alpha_sigmoid_steepness": 1000, "yuma_version": 2, "subnet_is_active": true, "transfers_enabled": true, "bonds_reset_enabled": false, "user_liquidity_enabled": false, "owner_cut_enabled": true, "owner_emission": 3320329489486196244, "validator_emission": 7563207292111677685, "miner_emission": 7563207292111677686, "owner_cut_auto_lock_enabled": false, "min_childkey_take": 0, "collateral_lock_share": 0, "collateral_drain_ratio": 18446744073709551616, "gamma_enabled": false}
```
Differences, netuid 14: immunity_period 5000, target_regs_per_interval 1, max_validators 64 (rest same as 1). Netuid 521: immunity_period 50000, tempo 360, weights_version 1, activity_cutoff 5000, activity_cutoff_factor 13889, target_regs_per_interval 2, burn_half_life 1, max_validators 64, liquid_alpha_enabled true, yuma_version 3.

Storage queries (`bt.storage.SubtensorModule.X`, param `[netuid]`):
| item | netuid 1 | netuid 14 | netuid 521 |
|---|---|---|---|
| Tempo | 99 | 99 | 360 |
| WeightsSetRateLimit | 100 | 100 | 100 |
| MaxWeightsLimit | 65535 | 65535 | 65535 |
| MinAllowedWeights | 1 | 1 | 1 |
| RevealPeriodEpochs | 1 | 1 | 1 |
| CommitRevealWeightsEnabled | True | True | True |

Costs:
```
STORAGE NetworkLastLockCost 1000000000        (rao = 1 TAO)
STORAGE NetworkMinLockCost 1000000000
STORAGE NetworkLockReductionInterval 100
STORAGE SubnetLimit 1024
STORAGE TotalNetworks 696
btcli -n test subnets create-cost  ->  create_cost  τ1.000000000 / tao 1.0
c.subnets.burn(n) for n in 1,14,521   -> τ0.000500000   (= min_burn 500000 rao)
btcli -n test subnets burn-cost 14 ->  burn_cost  τ0.000500000 / tao 0.0005
```
(`NetworkLastRegistered` does not exist in `bt.storage.SubtensorModule`: AttributeError.) Note: Rao values for min_burn (500000) = 0.0005 TAO; max_burn 1e11 = 100 TAO.

## 5. Metagraph sample (netuid 14, name "palaidn")
```
mg 14 block 8622779 tempo 99 last_step 8622776 blocks_since_last_step 3 num_uids 45 max_uids 256 name palaidn
uid 0 hk 5FX6qWyP ck 5HnQHeXM axon '4.231.175.63:57293' vp False total_stake Balance 0.000000000ξ rao 0 alpha 0.0 unit ξ commitment None
uid 1 hk 5DDGwrWX ck 5C7RyuGu axon None vp False total_stake Balance 0.000000000ξ rao 0 alpha 0.0 unit ξ commitment None
```
GOTCHA: `neuron.total_stake` is a subnet-alpha `Balance`; `.tao` RAISES:
`bittensor.balance.UnitMismatchError: This balance is subnet-14 alpha, not TAO. Use .alpha for the alpha amount, or value it in TAO via a price/swap quote.` Use `.rao` or `.alpha`. `axon` is `str "ip:port"` or `None`; `validator_permit` is `bool`.

## 6. Block time
```
block0 8622779 block1 8622781 advanced 2 elapsed 24.0s
```
2 blocks in 24.0 s = 12 s/block. (A second sample: block 8622775 at p4 run vs 8622777 ~ 2 s later metagraph snapshot; consistent.)

## Misc
- Total probe run time small; no errors other than the noted `UnitMismatchError` (my script bug) and `AttributeError` for the nonexistent `NetworkLastRegistered`.
- `bt.timelock.current_round()` is local math; lag figure above is from one sample.
