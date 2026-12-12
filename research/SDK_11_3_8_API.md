# bittensor 11.3.8 SDK API reference (source-verified)

Source: `~/ledgerline/.venv/lib/python3.12/site-packages/` on `ledgerline-vps` (python3.12, `bittensor==11.3.8`, `bittensor_core==0.1.15`).
Citation root: `B/` = `site-packages/bittensor/`. Format `B/file.py:line`.
Items marked **[RUN]** were also executed offline on the VPS with a throwaway `//Alice` dev keypair (no network, no wallet files).
Items marked **[INFERRED]** are not directly in source; **NOT FOUND** means absent from the installed package.

Key v11 facts up front:
- `bt.Keypair` is REMOVED (raises AttributeError). Low-level type is `bt.sp_core.Keypair` (native, from `bittensor_core`). `bt.sp_core is bittensor.sp_core` [RUN].
- Axon/Dendrite/Metagraph(old) are gone. Identity layer is `bt.http_auth` (btauth/1). Chain endpoints are published by the `ServeAxon` intent.
- Writes go through "intents" (`client.execute(intent, wallet)`) or raw calls (`client.submit_call(call, wallet, signer=...)`).
- `ExtrinsicResult` has NO extrinsic hash field (only `block_hash`, `extrinsic_id`). See Q7.

---------------------------------------------------------------------------------------------------

## 1. btauth HTTP signing: `bt.http_auth`  (`B/http_auth.py`)

Import: `import bittensor as bt; bt.http_auth.sign / verify / configure_verifier` (`B/__init__.py:39` imports module `http_auth`).
Constants: `bt.CRYPTO_SR25519 == 1`, `bt.CRYPTO_ED25519 == 0`, `bt.DEFAULT_CRYPTO_TYPE == 1` [RUN] (exported `B/__init__.py:102-104`, defined `B/sp_core.py:8-9`).
Scheme names: `{ED25519:"ed25519", SR25519:"sr25519", ...}` `B/wallets.py:50-61`.

### Signatures (verbatim)
```python
# B/http_auth.py:290
def sign(
    wallet: WalletLike, *, method: str, path: str, body: bytes = b"",
    receiver_ss58: Optional[str] = None, nonce_ns: Optional[int] = None,
) -> dict[str, str]

# B/http_auth.py:178
def configure_verifier(self_hotkey_ss58: str, *, trusted_sender_schemes: Mapping[str, int]) -> None

# B/http_auth.py:350
def verify(
    headers: Mapping[str, str], body: bytes, *, method: str, path: str,
    self_hotkey_ss58: str, expected_crypto_type: Optional[int] = None,
    max_age: float = DEFAULT_MAX_AGE, allowed_skew: float = DEFAULT_ALLOWED_SKEW,
    require_receiver: bool = True, nonce_store: Optional[NonceStore] = None,
    now_ns: Optional[int] = None,
) -> Caller

# B/http_auth.py:203
def clear_verifier(self_hotkey_ss58: str) -> None

# B/http_auth.py:216  (keyword-only; returns the exact signed bytes)
def build_payload(*, scheme: str, method: str, path: str, body: bytes, nonce_ns: int,
                  sender_ss58: str, receiver_ss58: Optional[str]) -> bytes

# B/http_auth.py:115
@dataclass(frozen=True)
class Caller:  hotkey_ss58: str; nonce_ns: int; crypto_type: int
```
`wallet` accepts anything `resolve_signer` accepts: a `bt.Wallet`, a raw `sp_core.Keypair`, a custom Signer, or a wallet-name str (`B/signing.py:270-309`). Hotkey role is used (`http_auth.py:315`).

### Headers (names exact) `B/http_auth.py:69-74`
```
X-Bittensor-Version    "1"                (always; verify requires == "1")
X-Bittensor-Hotkey     sender ss58
X-Bittensor-Nonce      decimal int, nanoseconds (time.time_ns())
X-Bittensor-Signature  "0x" + hex(64-byte sig)
X-Bittensor-Receiver   receiver ss58  (only emitted if receiver_ss58 given)
X-Bittensor-Crypto     scheme name   (ONLY emitted for non-sr25519; absent == sr25519)
```
Produced by `sign` (`http_auth.py:337-347`); consumed by `verify` (case-insensitive header lookup, `:390`). Signature `0x` prefix optional on verify (`:423`).

### Signed payload (`http_auth.py:234-244`)
```python
lines = (PROTOCOL,          # "btauth/1"
         scheme,            # "sr25519"
         method.upper(),
         path,              # request target incl. "?query" exactly as sent
         hashlib.sha256(body).hexdigest(),
         str(nonce_ns), sender_ss58, receiver_ss58 or "-")
return "\n".join(lines).encode()
```

### Freshness / replay `http_auth.py:76-77, 436-440, 459-468`
- `DEFAULT_MAX_AGE = 10.0` s back; `DEFAULT_ALLOWED_SKEW = 2.0` s forward.
```python
now = time.time_ns() if now_ns is None else now_ns
if now - nonce > max_age * 1e9:  raise StaleRequest(...)
if nonce - now > allowed_skew * 1e9: raise StaleRequest(...)
```
- Replay: `InMemoryNonceStore(retention=60.0)` default (process-local, `:134-162`); keyed `(hotkey_ss58, nonce_ns)`; written only AFTER signature verifies (`:459-468`). Custom store: Protocol `NonceStore.check_and_store(hotkey_ss58, nonce_ns) -> bool`. If `store.retention < max_age+allowed_skew` verify raises `ValueError` (`:461-466`).
- Each retry must sign a fresh nonce (docstring `:304`).

### verify check order and exceptions (all subclass `AuthError(BittensorError)`; `http_auth.py:86-111`)
1. headers: `MalformedAuth` (missing/unparseable version, hotkey, nonce, crypto, signature; bad ss58/sig length from core)
2. receiver: `WrongReceiver` (header missing and `require_receiver=True`, or != `self_hotkey_ss58`)
3. freshness: `StaleRequest`
4. scheme/signature: `BadSignature` (no trusted scheme for sender, declared scheme != trusted scheme, or sig invalid). No implicit sr25519 fallback.
5. replay: `ReplayedRequest`
Returns `Caller(hotkey_ss58, nonce_ns, crypto_type)`. Plain `ValueError` for invalid `expected_crypto_type`/nonce-store retention. Order note: scheme/trust check (`:412-418`) runs BEFORE the receiver and freshness checks.

### Trusted-scheme rule (important)
Server MUST supply sender scheme from trusted config, never the request header:
```python
bt.http_auth.configure_verifier(my_hotkey, trusted_sender_schemes={sender_ss58: bt.CRYPTO_SR25519, ...})  # :178
# or per call: verify(..., expected_crypto_type=bt.CRYPTO_SR25519)
```
Unknown sender with no `expected_crypto_type` -> `BadSignature("no trusted signature scheme configured for sender")` (`:415-416`). `_validate_trusted_crypto_type` rejects PQ types (`:167-175`).

### httpx helper
NOT FOUND. Module is transport-agnostic (docstring `:7-8`: "no server, no client"). Use `headers = sign(...)` and pass `content=body, headers=headers` yourself. The signed `path` must equal the target sent (including query string).

### [RUN] round trip
```python
k = bt.sp_core.Keypair.create_from_uri("//Alice")
h = bt.http_auth.sign(k, method="post", path="/x?a=1", body=b"{}", receiver_ss58=k.ss58_address)
bt.http_auth.configure_verifier(k.ss58_address, trusted_sender_schemes={k.ss58_address: bt.CRYPTO_SR25519})
bt.http_auth.verify(h, b"{}", method="POST", path="/x?a=1", self_hotkey_ss58=k.ss58_address)
# -> Caller(hotkey_ss58='5Grw...', nonce_ns=..., crypto_type=1)
# 2nd identical verify -> ReplayedRequest
```
`h` keys: `X-Bittensor-Version, -Hotkey, -Nonce, -Signature, -Receiver` (no `-Crypto` for sr25519).

---------------------------------------------------------------------------------------------------

## 2. Client / connection

Network table `B/settings.py:34-40`:
```python
NETWORKS = {"finney": "wss://entrypoint-finney.opentensor.ai:443",
            "test":   "wss://test.finney.opentensor.ai:443",
            "archive": "wss://archive.chain.opentensor.ai:443",
            "devnet": "wss://dev.chain.opentensor.ai:443",
            "local":  os.getenv("BT_CHAIN_ENDPOINT") or "ws://127.0.0.1:9944"}
DEFAULT_NETWORK = "finney"
```
`resolve_endpoint(network)` (`settings.py:94-108`): a string starting `ws://`/`wss://` is taken as a direct endpoint; unknown names -> `ValueError`. `test` has no fallback endpoints (`settings.py:53-65`).

Three classes, all take the same constructor args:

| Class | Import | Use |
|---|---|---|
| `Subtensor` | `bt.Subtensor` (`B/_subtensor.py:44`) | sync when used directly; `await`/`async with` yields async `Client` |
| `SyncClient` | `bt.SyncClient` (`B/sync.py:191`) | blocking; `with SyncClient(...) as c` (`sync.py:305`) |
| `Client` | `bt.Client` (`B/client.py:143`) | async only; `async with Client(...) as c` (`client.py:736`) |

```python
# B/client.py:144 (SyncClient.__init__ sync.py:209 has the identical signature)
def __init__(self, network: str = DEFAULT_NETWORK, *, policy: Optional[Policy] = None,
             fallback_endpoints: Optional[list[str]] = None,
             archive_endpoints: Optional[list[str]] = None,
             retry_forever: bool = False, substrate: Optional[Substrate] = None)
```
Usage (from docstrings `_subtensor.py:1-25`):
```python
with bt.Subtensor("test") as client: ...              # blocking; connects lazily
sub = bt.Subtensor("wss://host:443")                  # custom endpoint
async with bt.Subtensor("test") as client: ...        # client is bt.Client
```
Behaviour: `Subtensor` construction is cold (no socket); first blocking call locks it into blocking mode, first `await` into async mode; mixing raises `BittensorError` (`_subtensor.py:71-78, 91-100`). `Client.connect()` also loads/caches token symbols on disk (`client.py:689-709`). Blocking properties on `SyncClient`: `.block` (`sync.py:328`), `.finalized_block` (`:333`), `.spec_version` (`:344`). Async: `await client.block()` -> int (`client.py:714`).
Namespaces on a client: `balances, chain, collateral, delegation, epochs, gamma, hyperparameters, identity, leasing, locks, neurons, prices, staking, subnets, weights, limit_orders` (`client.py:193-208`). Generic: `query`, `query_map`, `query_batch`, `runtime`, `constant`, `read(name, **params)` (`client.py:215-295`).
CLI equivalent: `btcli --network test` / `-n ws://...` (env `BT_NETWORK`).

---------------------------------------------------------------------------------------------------

## 3. Wallet

```python
# B/wallet.py:143   import: bt.Wallet  (alias bt.wallet; B/__init__.py:100,125)
class Wallet:
    def __init__(self, name: str = "default", hotkey: str = "default",
                 path: str = DEFAULT_WALLET_PATH) -> None
# DEFAULT_WALLET_PATH = str(Path.home() / ".bittensor" / "wallets")  wallet.py:27
```
- `Wallet("cold/hot")` shorthand; slash-name combined with explicit hotkey -> `ValueError` (`wallet.py:149-161`).
- Paths: `Path(path).expanduser() / name / {coldkey, coldkeypub.txt, hotkeys/<hotkey>, hotkeys/<hotkey>pub.txt}` (`wallet.py:172-179`).
```python
w = bt.Wallet("ledgerline", "<hotkey_name>", path="~/ledgerline/wallets")   # expanduser applied
hk = w.hotkey                 # property -> sp_core.Keypair (lazy load, wallet.py:184-188)
hk.ss58_address               # str ss58 [RUN attribute exists]
hk.public_key                 # bytes, len 32 [RUN]
w.hotkeypub                   # public-only keypair (hotkeypub.txt, no secret)
w.coldkey / w.coldkeypub      # same pattern; coldkey may prompt for password
w.get_hotkey(password=None)   # wallet.py:229
```
CLI flags: `--wallet/-w`, `--wallet-hotkey/-H`, `--wallet-path` (env `BT_WALLET`, `BT_WALLET_HOTKEY`, `BT_WALLET_PATH`).

### Sign / verify (native `bittensor_core.Keypair`, re-exported `B/sp_core.py:100`)
```python
Keypair.sign(self, message: bytes) -> bytes        # "Sign a message; returns the raw 64-byte signature." [RUN: bytes, len 64]
Keypair.verify(self, message, signature)           # "Matches btwallet's <Bytes> wrapping fallback"  [RUN: True/False]
# module-level, verify with ONLY an ss58 address (no secret):
bt.sp_core.verify(message, signature, ss58_address, crypto_type=...) -> bool   # sp_core.py:104; default crypto = sr25519 [RUN]
bt.sp_core.verify_strict(message, signature, ss58_address, crypto_type=...)    # exact bytes, no <Bytes> wrapper retry; needs bittensor-core>=0.1.10 (sp_core.py:150-171)
bt.sp_core.ss58_decode(ss58_address) -> 32 bytes ; bt.sp_core.ss58_encode(public_key, ss58_format=...) -> str
```
[RUN] results: inputs MUST be `bytes` (str message or hex-str signature -> `TypeError: argument 'message': 'str' object cannot be converted to 'PyBytes'`). Convert hex first: `bytes.fromhex(sig_hex.removeprefix("0x"))`. Bad address -> `ValueError: invalid ss58 address: Length is bad`; wrong-length signature -> `ValueError: invalid sr25519 signature length`. Wrong message -> returns `False`.
Watch-only keypair from ss58 [RUN]: `bt.sp_core.Keypair(ss58_address=addr, crypto_type=bt.CRYPTO_SR25519).verify(msg, sig)` (pattern at `wallets.py:~129`).
Gotcha: the lenient `verify` also accepts a signature over `b"<Bytes>"+msg+b"</Bytes>"`; use `verify_strict` if that matters.
`bt.Keypair` raises AttributeError (removed in v11, `__init__.py:272`).
Create dev keypair: `bt.sp_core.Keypair.create_from_uri("//Alice")` / `create_from_mnemonic(mnemonic, crypto_type=..., password=None, account_type=None)` / `create_from_seed`.

---------------------------------------------------------------------------------------------------

## 4. Metagraph

```python
# B/namespaces.py:171  (async client; sync wrapper identical, blocking)
async def metagraph(self, netuid: int, block: Optional[int] = None, *, commitments: bool = True) -> Optional[Metagraph]
```
Call: `mg = client.subnets.metagraph(netuid)` (sync) / `await client.subnets.metagraph(netuid)`. Returns `None` if the subnet does not exist (`metagraph.py:238`). One runtime-API call `SubnetInfoRuntimeApi.get_metagraph` + 2 storage-map reads for commitments, pinned to one block (`metagraph.py:238-255`). Weights/bonds omitted (use `client.neurons.all(netuid, lite=False)`).
Also: `client.subnets.commitments(netuid, block=None) -> dict[hotkey, NeuronCommitment]` (`namespaces.py:187`), `client.neurons.all(netuid, block=None, *, lite=True)` (`namespaces.py:213`).

```python
# B/metagraph.py:128
@dataclass
class MetagraphNeuron:
    uid: int; hotkey: str; coldkey: str; active: bool; validator_permit: bool
    last_update: int; block_at_registration: int
    rank: float; trust: float; consensus: float; incentive: float; dividends: float; pruning_score: float  # 0..1
    emission: Balance; alpha_stake: Balance; tao_stake: Balance; total_stake: Balance
    axon: Optional[str]          # "ip:port" or "[ipv6]:port"; None when not served
    identity: Optional[dict]; commitment: Optional[NeuronCommitment]
    collateral_locked/collateral_min/collateral_earned: Optional[Balance] = None

# B/metagraph.py:165
@dataclass
class Metagraph:
    netuid: int; mechid: int; name: str; symbol: str; block: int; tempo: int; last_step: int
    blocks_since_last_step: int; owner_hotkey: str; owner_coldkey: str; network_registered_at: int
    num_uids: int; max_uids: int; price: Optional[float]; moving_price: Optional[float]
    identity: Optional[dict]; neurons: list[MetagraphNeuron]
    commitments: dict[int, NeuronCommitment]; unregistered_commitments: dict[str, NeuronCommitment]; raw: dict
    # props/methods: hotkeys, coldkeys, validators, neuron(uid) (KeyError), by_hotkey(hk)->Optional, __len__, __iter__
```
- **`is_serving` does NOT exist.** Use `neuron.axon is not None`.
- Axon format (`metagraph.py:563-573`): `ip` int -> `ipaddress.IPv4Address(ip)` -> `"1.2.3.4:8091"`; `ip_type==6` -> `"[v6]:port"`; `None` if ip==0 or not a dict.
- `validator_permit`: bool (`metagraph.py:~352`). Stake fields: `alpha_stake`, `tao_stake` (root TAO), `total_stake` -> `bt.Balance` (rao-based; `Balance.from_rao`, `.rao`, `.tao`).
- `mg.block` = block the snapshot was taken at. Current block: `client.block` (sync property, `sync.py:328`) / `await client.block()` (`client.py:714`).

---------------------------------------------------------------------------------------------------

## 5. Serving an endpoint (serve_axon equivalent)

Intent `ServeAxon` (`B/intents/serving.py:31-71`; `bt.ServeAxon`):
```python
@dataclass
class ServeAxon(Intent):
    op = "serve_axon"; signer = "hotkey"; wraps = (("SubtensorModule","serve_axon"),)
    netuid: int; ip: str; port: int; protocol: int = 4; version: int = 1
    # build(): ip=int(ipaddress.ip_address(ip)), ip_type=address.version (4|6), placeholder1=placeholder2=0
```
Use:
```python
res = client.execute(bt.ServeAxon(netuid=N, ip="203.0.113.5", port=8091), wallet)   # sync.py:536
res.raise_for_failure()
```
Raw call (`B/_generated/calls.py:493`):
```python
calls.SubtensorModule.serve_axon(netuid: NetUid, version: u32, ip: u128, port: u16, ip_type: u8,
                                 protocol: u8, placeholder1: u8, placeholder2: u8) -> Call
# TLS variant adds certificate (calls.py:498); prometheus: serve_prometheus(netuid, version, ip, port, ip_type) calls.py:503
```
- Signer: **hotkey** (must be registered on the subnet). Class docstring `serving.py:34-43`: "subject to the chain's serving rate limit (re-publishing too soon fails)".
- Fee: `("SubtensorModule","serve_axon")` is in `COLDKEY_PAYS_FEE_CALLS` (`B/fee_filters.py:15-31`): hotkey signs, but the tx fee is debited from the hotkey OWNER's coldkey. Fee amount: NOT FOUND in source (chain-side; use `client.plan(intent, wallet)` dry-run, `client.py:490`).
- `protocol` doc in calls.py says "UDP:1 or TCP:0"; the intent default is 4 ("subnet-defined tag", `serving.py:22-24`).
- SDK does not run a server (`serving.py:3-4`). `ResetAxon` intent exists to clear it (`intents/__init__.py:93`).
- CLI: `btcli tx serve-axon` (generated from the intent).

---------------------------------------------------------------------------------------------------

## 6. set_weights

### Module function (`B/_subtensor.py:167`, exported `bt.set_weights`, `__init__.py:43`) [RUN signature]
```python
def set_weights(netuid: int, weights, *, uids: Optional[list[int]] = None,
                wallet: Union[WalletLike, str, None] = None, hotkey: Optional[str] = None,
                mechid: int = 0, version_key: int = 0, network: str = DEFAULT_NETWORK,
                retries: int = 2) -> ExtrinsicResult
```
- Blocking. Shares one cached `SyncClient` per endpoint (`_subtensor.py:121-138`); `network` default is **finney**, so pass `network="test"`. `wallet` str + `hotkey=` builds `Wallet(name, hotkey)` with DEFAULT path `~/.bittensor/wallets` — for a custom path pass a `bt.Wallet(..., path=...)` object instead (`_resolve_wallet`, `_subtensor.py:154-164`; `hotkey=` with a Wallet object -> `BittensorError`).
- Ends with `result.raise_for_failure()` (`:205`): raises `ChainError` on failure; returns `ExtrinsicResult` on success.
- `weights`: `{uid: weight}` mapping (preferred; keys may be str) or list parallel to `uids=`.

### Intent (`B/intents/weights.py:451`; `bt.SetWeights`)
```python
class SetWeights(Intent):  op="set_weights"; signer="hotkey"
    netuid: int; uids: Optional[list[int]] = None; weights: Optional[list[float]] = None
    mechid: int = 0; version_key: int = 0; for_hotkey: Optional[str] = None; raw_u16: bool = False
client.execute(bt.SetWeights(netuid=..., weights={...}), wallet, retries=2)   # sync.py:536 / client.py:498
client.plan(intent, wallet)  # dry run
```
Pipeline in `build` (`weights.py:499-545`): `_preflight` -> (raw_u16 check) -> `_conform` (clip + normalize + u16 + min_allowed check) -> if `preflight.commit_reveal` then `_build_timelocked(...)` else plain `calls.SubtensorModule.set_mechanism_weights(dests=norm_uids, weights=norm_vals, version_key=...)` (via `_for_call`, `weights.py:61`).
- Preflight (`weights.py:219-301`) reads at one block: `Uids`, `CommitRevealWeightsEnabled`, `WeightsSetRateLimit`, `LastUpdate`, `MinAllowedWeights`, `MaxWeightsLimit`, ...; raises `ChainError(code=NOT_REGISTERED)` if hotkey unregistered, `ChainError(code=RATE_LIMITED)` with blocks-to-wait if `since < rate_limit`. NOT preflighted: minimum stake, validator permit, version key.
- Commit-reveal: automatic. If `CommitRevealWeightsEnabled`, weights are timelock-encrypted (`_core.get_encrypted_commit_v2`, drand) and sent as `commit_timelocked_mechanism_weights(commit, reveal_round, commit_reveal_version=4)` (`weights.py:34, 365-430`); chain auto-reveals. `reveal_round` is in the built extras (`BuiltCall(call, {"reveal_round": ...})`, `:430`), not in the `ExtrinsicResult` fields.
- Return: `ExtrinsicResult` (see Q7). Success -> `success=True, block_hash, extrinsic_id="<block>-<idx:04d>", fee, events`. No extrinsic hash.
- Exceptions: `BittensorError` (length mismatch, negative/NaN weights, uid out of 0..65535, duplicate uids, all-zero), `ChainError` (see above; `ErrorCode.INVALID_ARGUMENT` when `< min_allowed_weights`), `PolicyError` if a client Policy forbids.
- Fee charged to coldkey (set_weights family in `fee_filters.py:15-30`).

### Verbatim normalize/quantize code (`B/intents/weights.py:116-176`)
```python
def normalize(uids: Sequence[int], weights: Sequence[float]) -> tuple[list[int], list[int]]:
    """Max-upscale and quantize weights to u16, dropping zeros.

    Returns parallel ``(uids, values)`` ready for the chain. All-zero input
    returns two empty lists.
    """
    if len(uids) != len(weights):
        raise BittensorError(
            f"uids and weights must be equal length: {len(uids)} vs {len(weights)}."
        )
    if any(not isfinite(w) or w < 0 for w in weights):
        raise BittensorError("Weights must be finite and non-negative.")
    if any(u < 0 or u > U16_MAX for u in uids):
        raise BittensorError("UIDs must be in 0..65535.")

    top = max(weights) if weights else 0
    if top == 0:
        return [], []

    out_uids: list[int] = []
    out_vals: list[int] = []
    for uid, weight in zip(uids, weights):
        value = round((weight / top) * U16_MAX)
        if value != 0:
            out_uids.append(int(uid))
            out_vals.append(int(value))
    return out_uids, out_vals


def clip_to_max_weight(weights: Sequence[float], limit: float) -> list[float]:
    """Normalize to sum 1 with no element above ``limit`` (the chain's
    ``max_weight_limit`` check is ``max/sum <= limit``).
    ...
    """
    n = len(weights)
    total = float(sum(weights))
    if n == 0 or total <= 0:
        raise BittensorError("All weights are zero; nothing to set.")
    if n * limit <= 1:
        return [1.0 / n] * n

    estimation = sorted(w / total for w in weights)
    if estimation[-1] <= limit:
        return [w / total for w in weights]

    epsilon = 1e-7
    cumsum = list(accumulate(estimation))
    n_values = sum(
        1 for i, e in enumerate(estimation) if e / ((n - i - 1) * e + cumsum[i] + epsilon) < limit
    )
    cutoff_scale = (limit * cumsum[n_values - 1] - epsilon) / (1 - limit * (n - n_values))
    cutoff = cutoff_scale * total

    clipped = [min(float(w), cutoff) for w in weights]
    clipped_total = sum(clipped)
    return [w / clipped_total for w in clipped]
```
`U16_MAX = 65535` (`B/settings.py:19`). Conform step (`weights.py:333-338`): `floats = list(weights)`; if not a single self-weight and `max_weight_limit < U16_MAX`: `floats = clip_to_max_weight(floats, max_weight_limit / U16_MAX)`; then `normalize(uids, floats)`. So the max value of the largest weight is always 65535 (max-upscaled, not sum-normalized); zeros after rounding are dropped; then `len(norm_uids) < min_allowed_weights` -> `ChainError` (self-weight `uids == [own uid]` exempt, `:316, 341`).
Lower-level alternatives: `bt.CommitWeights`, `bt.RevealWeights`, `bt.CommitWeightHash` (`weights.py:558, 639, 709`).

---------------------------------------------------------------------------------------------------

## 7. Commitments

### Call builders `B/_generated/calls.py:1032-1048` (import `bt.calls.Commitments`)
```python
Commitments.set_commitment(netuid: NetUid, info: CommitmentInfo) -> Call          # calls.py:1036  ("Set the commitment for a given netuid")
Commitments.set_commitment_to(netuid, mecid: MechId, channel: u8, hotkey: AccountId32,
                              info: CommitmentInfo, max_burn: TaoBalance) -> Call  # calls.py:1041
```
`CommitmentInfo = Any` (`calls.py:26`): the SDK does not define the type; it is dict-encoded against runtime metadata by the transport codec.

### Submit
```python
# B/executor.py:1776 (async); client.py:527; sync.py:445
async def submit_call(self, call, wallet: WalletLike, *, signer: str = "coldkey",
                      policy=None, period: Optional[int] = DEFAULT_ERA_PERIOD,
                      wait_for_inclusion: bool = True, wait_for_finalization: bool = True,
                      shielded: bool | None = None) -> ExtrinsicResult
```
`Client.submit_call(call, wallet, **kwargs)` forwards kwargs. **Default signer is `"coldkey"`; `set_commitment` is hotkey-origin, so pass `signer="hotkey"`.** (Evidence: `("Commitments","set_commitment")` is in `COLDKEY_PAYS_FEE_CALLS`, `fee_filters.py:30`, which is "hotkey-origin calls whose tx fee is charged to the owning coldkey", `fee_filters.py:1-4`.) An active `Policy` refuses raw calls unless `allow_raw_calls=True` (`executor.py:1788-1793`).
```python
res = client.submit_call(
    bt.calls.Commitments.set_commitment(netuid=N, info={"fields": [{"Raw5": b"hello"}]}),
    wallet, signer="hotkey")
res.raise_for_failure()
```

### Data/field encoding (what the SDK shows)
Only source of truth for the dict shape is `commitment_info()` (`B/intents/commitments.py:44-71`, for the channel intent `SetChannelCommitment`/`set_commitment_to`):
```python
variant = f"Raw{len(payload)}" if len(payload) <= 128 else "BigRaw"
return {"fields": [{variant: payload}]}, None            # payload is `bytes`
# timelocked: {"fields":[{"TimelockEncrypted": {"encrypted": bytes(encrypted), "reveal_round": round_number}}]}
# empty payload -> {"fields": []}  (clears)
# > 512 bytes -> BittensorError("A raw channel commitment is limited to 512 bytes; use timelock encryption or a content hash.")
```
- `RawN` where N = exact byte length (0..128), `BigRaw` for 129..512 bytes; value is raw `bytes` on write. Max raw length 512 bytes in this SDK check (`commitments.py:65`).
- `Sha256` variant (and `BlakeTwo256`, `Keccak256`, `ShaThree256`): variant NAMES are not enumerated in the SDK. Read side treats any non-Raw, non-TimelockEncrypted string-valued variant as a hash and renders `f"{variant.lower()}:{value}"` -> `sha256:0x…` (`metagraph.py:489-510`). Write-side dict form for a hash is **[INFERRED]** to be `{"Sha256": <32 bytes>}` by analogy with `{"RawN": bytes}`; NOT verifiable offline (metadata not on disk). Verify on testnet with a plan/dry-run before relying on it.
- Number of fields: chain constant `Commitments.MaxFields` (`B/_generated/constants.py:138`), error `TooManyFieldsInCommitmentInfo` (`_generated/errors.py:299`). Value NOT FOUND offline. Other errors: `AccountNotAllowedCommit`, `SpaceLimitExceeded` (`errors.py:300-301`).
- Unit variants on decode arrive as bare strings (`"None"`, `"ResetBondsFlag"`); payload variants arrive as one-key dicts with 0x-hex string values (`metagraph.py:475-486`).

### Return value
`ExtrinsicResult` (frozen dataclass, `B/result.py:742-771`):
```python
success: bool; message: str = ""; block_hash: Optional[str] = None; extrinsic_id: Optional[str] = None  # "<block>-<idx:04d>"
explorer_url: Optional[str]; fee: Optional[Balance]; events: list; error: Optional[ChainError]; data: dict
raise_for_failure() -> ExtrinsicResult   # raises ChainError
__bool__ -> success
```
Built in `_substrate.py:972-1010`. **No `extrinsic_hash` field**: NOT FOUND on the result (a hash exists only inside the transport `InclusionReport`, `_transport/contract.py:173`, and is not copied into `ExtrinsicResult`). With `wait_for_inclusion=False` result is just `success=True, message="Submitted (not waiting)."` (`_substrate.py:975`). Use `block_hash` + `extrinsic_id` as the receipt.

### Read back
```python
client.read("commitment", netuid=N, hotkey_ss58=HK)       # reads/identity.py:100 -> Optional[Commitment]
# Commitment(block:int, deposit:Balance, data:str (utf-8 of concatenated Raw*/BigRaw, else "0x"+hex), fields:list)
client.read("revealed_commitment", netuid=N, hotkey_ss58=HK)   # identity.py:123 (timelock-decrypted)
client.query(bt.storage.Commitments.CommitmentOf, [netuid, hotkey_ss58])   # raw: {"block","deposit","info":{"fields":[...]}}  (identity.py:105-112)
client.subnets.commitments(netuid)                          # all hotkeys -> NeuronCommitment (.value, .status, .block)
mg.neuron(uid).commitment                                   # via metagraph
```
Hash variants are NOT included in `Commitment.data` (identity.py:78-90 only joins Raw/BigRaw); read them from `.fields`. `NeuronCommitment.data` does include them as `sha256:0x…` (`metagraph.py:489-510`).
CLI: `btcli commitments ...` (channel commitments only).

---------------------------------------------------------------------------------------------------

## 8. Drand pulses

Storage descriptors (`B/_generated/storage.py:482-488`; `bt.storage.Drand`):
```python
Pulses          = Item('Drand', 'Pulses', 'Pulse')      # map: key = round (u64) [INFERRED from ABI getPulse(uint64 round)]
LastStoredRound = Item('Drand', 'LastStoredRound', 'u64')
OldestStoredRound = Item('Drand', 'OldestStoredRound', 'u64')
BeaconConfig = Item('Drand','BeaconConfig','BeaconConfiguration'); NextUnsignedAt = Item('Drand','NextUnsignedAt','u32')
```
Generic storage API (`B/client.py:215-226`; sync `sync.py:371`):
```python
async def query(self, item: Descriptor, params: Optional[list] = None, *, block: Optional[int] = None) -> Any
# Descriptor = tuple[str, str]  (client.py:69); plain ("Drand","Pulses") tuples also work
last = client.query(bt.storage.Drand.LastStoredRound)                 # -> int (u64); no params
pulse = client.query(bt.storage.Drand.Pulses, [round_number])          # exactly 1 param, else ValueError (interface.py:324-328)
rng = client.query_map(bt.storage.Drand.Pulses)                        # all stored pulses: list[(key, value)] (client.py:228)
```
- Param-count check: `ValueError("Storage function requires N parameters, M given")` (`_transport/interface.py:324-329`).
- Pulse record shape: the `Pulse` struct is NOT defined in the SDK source. The only in-package evidence is the EVM precompile ABI `B/evm/abi/drand.json` `getPulse(uint64 round) -> (bool exists, uint64 storedRound, bytes randomness, bytes signature)`. So fields are `round`/`randomness`/`signature` by analogy; the Python decoded form (dict with `randomness` as 0x-hex str vs bytes) is **[INFERRED]** (other bytes fields decode to 0x-hex strings, `metagraph.py:475-486`). Confirm with one live `client.query` before coding against it. A missing round returns `None` (Option semantics, interface.py:313-333 docstring).
- Timelock/drand helpers are local math, no chain: `bt.timelock.current_round()`, `round_at(when)`, `reveal_time(round)` (`B/timelock.py:155-177`); quicknet period 3 s.

---------------------------------------------------------------------------------------------------

## 9. Hyperparameters and registration

### Read hyperparameters
```python
client.read("subnet_hyperparameters", netuid=N)    # reads/subnets.py:275-291 -> Optional[dict] flat name->raw value; None if no such subnet
# also client.hyperparameters.* namespace (client.py:199), client.subnets.commit_reveal_enabled(netuid) (namespaces.py:165), client.subnets.burn(netuid)
client.query(bt.storage.SubtensorModule.Tempo, [netuid])    # single raw values
```
Name map (`B/hyperparams.py:442-480` STORAGE_ITEMS): names differ from your list:
| need | SDK name | storage |
|---|---|---|
| tempo | `tempo` | `SubtensorModule.Tempo` |
| commit_reveal_period | `commit_reveal_period` (epochs) | `RevealPeriodEpochs` |
| commit-reveal on/off | `commit_reveal_weights_enabled` | `CommitRevealWeightsEnabled` |
| weights_rate_limit | `weights_rate_limit` | `WeightsSetRateLimit` |
| max_weight_limit | **`max_weights_limit`** (u16, 65535 = no cap) | `MaxWeightsLimit` |
| min_allowed_weights | `min_allowed_weights` | `MinAllowedWeights` |
Keys actually returned by `get_subnet_hyperparams_v3` are "version-dependent" (`subnets.py:283`); exact key strings from the runtime are NOT verifiable offline. Safer: query the storage items above directly. `Metagraph.tempo` is also available.
Tempo owner bounds 360-50,400 blocks (`hyperparams.py:148-157`).

### Register a hotkey (burned)
```python
# B/intents/registration.py:115   bt.BurnedRegister
class BurnedRegister(Intent): op="burned_register"; signer="coldkey"; mev_shield_default=True; mev_shield_required=True
    netuid: int; hotkey_ss58: Optional[str] = None   # defaults to wallet hotkey
client.execute(bt.BurnedRegister(netuid=N), wallet)   # coldkey signs & pays; raw: calls.SubtensorModule.burned_register(netuid, hotkey) calls.py:263
```
Always sent MEV-shielded (`executor.py:1229-1230`). Spend is unbounded for policies (`registration.py:169`). Fails with `SubNetRegistrationDisabled` if registration disabled (`registration.py:123-126`). Cost: `client.subnets.burn(netuid)`. PoW registration exists (`client.mine_pow_registration`, `client.py:315`).

### btcli (installed: `~/ledgerline/.venv/bin/btcli`; `--help` run offline)
Global options go BEFORE the subcommand: `-n/--network`, `-w/--wallet`, `-H/--wallet-hotkey`, `--wallet-path`, `--json`, `-y/--yes`, `--dry-run`, `--no-mev-shield`.
```
btcli -n test -w ledgerline -H <hotkey> --wallet-path ~/ledgerline/wallets subnets create-cost
btcli ... subnets create                       # no options; owner = wallet coldkey; pays current cost; then `hparams start`
btcli ... hparams start --netuid N             # activate (see `hparams check-start`)  [subcommands: set get check-start start ...]
btcli ... hparams get --netuid N               # (also: subnets hyperparameters N [--name X])
btcli ... hparams set --netuid N --name <hparam> --value <raw-int-or-human-decimal>     # owner coldkey; names: tempo, min_allowed_weights, max_weights_limit?, weights_rate_limit, commit_reveal_period (intents/hyperparameters.py:33-43)
btcli ... subnets burn-cost N                  # `btcli subnets burn-cost --help` for arg form
btcli ... subnets register --netuid N [--hotkey NAME|ss58] [--pow ...]
btcli ... stake add --netuid N --amount <TAO|all> [--hotkey ...] [--no-slippage-protection] [--rate-tolerance F]
btcli ... subnets metagraph N                  # positional {netuid}; also `btcli ... subnets list|show|price`
btcli ... tx serve-axon --netuid N --ip IP --port P
btcli ... wallet sign / wallet verify          # message sign/verify
```
`hparams set` option check: `--netuid <int> [required]`, `--name <str> (required)`, `--value <str> (required)`. `subnets register`: `*--netuid` required. `stake add`: `--netuid` and `--amount-tao,--amount` required; `--hotkey` optional. `subnets create`: only `--help` + globals.
Note owner hparam name in `hparams set` for the max weight cap: `intents/hyperparameters.py` map lists `tempo`, `min_allowed_weights`, `commit_reveal_period` at lines 33-43; confirm the exact key for max weights via `btcli hparams set --netuid N --name bogus --value 1` (unknown name lists settable ones, per help text) or `btcli subnets hyperparameters N --name max_weights_limit`.

---------------------------------------------------------------------------------------------------

## 10. Python version and dependencies

`bittensor-11.3.8.dist-info/METADATA`:
```
Requires-Python: <3.15,>=3.10
Requires-Dist: bittensor-core<0.2.0,>=0.1.10     (installed 0.1.15)
Requires-Dist: eth-account<0.14,>=0.13           (installed 0.13.7)
Requires-Dist: pyyaml<7,>=6.0
Requires-Dist: qrcode<9,>=8.0
Requires-Dist: rich>=13.0.0
Requires-Dist: typer>=0.12.0
Requires-Dist: typing-extensions>=4.0.0; python_version < '3.11'
Requires-Dist: websockets<17,>=14.1
```
Transitive (from `eth_account` METADATA): `bitarray, eth-abi, eth-keyfile, eth-keys, eth-rlp, eth-utils, hexbytes, rlp, ckzg>=2.0.0, pydantic>=2.0.0` (+ pycryptodome, cytoolz, regex, pydantic_core in the venv).

Wheel kinds (from installed `*.dist-info/WHEEL`):
- Pure Python (`py3-none-any`): `bittensor`, `eth_account`, (rich, typer, qrcode typical).
- Compiled (this venv = manylinux x86_64): `bittensor_core` (`cp310-abi3-manylinux2014_x86_64`, Rust extension), `pydantic_core`, `websockets`, `bitarray`, `cytoolz`, `ckzg`, `regex`, `pyyaml`, `pycryptodome` (abi3).
- **Risk: `bittensor_core` wheels.** Its METADATA says: "Wheels ship for manylinux (x86_64, aarch64) and macOS (arm64, x86_64); the sdist builds anywhere with a Rust toolchain." (`bittensor_core-0.1.15.dist-info/METADATA` lines 32-33). **No Windows wheel is listed**, so on native Windows `pip install bittensor` would need a Rust toolchain to build the sdist (not tested; no network use allowed). GitHub Actions `ubuntu-latest` (x86_64 manylinux) is covered by the published wheels. All other compiled deps publish Windows wheels in general (not verified here).
- Plan implication: run chain code on Linux/WSL/CI; keep Windows-side code limited to pure-python logic, or plan on `wsl`/docker for anything importing `bittensor`. `bittensor.http_auth` needs `bittensor_core` at import (`bittensor/sp_core.py:5`), so even the auth layer is gated on that wheel.

---------------------------------------------------------------------------------------------------

## Appendix: NOT FOUND / INFERRED list
- httpx helper for http_auth: NOT FOUND.
- `is_serving` on neuron: NOT FOUND (use `axon is not None`).
- `extrinsic_hash` on `ExtrinsicResult`: NOT FOUND (only `block_hash`, `extrinsic_id`).
- `Sha256` / hash `Data` variant write encoding: not in source [INFERRED `{"Sha256": bytes32}`]. Max raw = 512 bytes (RawN <=128, BigRaw <=512).
- `Commitments.MaxFields` and serve_axon/set_commitment fee amounts: chain values, NOT FOUND offline.
- Drand `Pulse` decoded Python shape: struct not in SDK; ABI suggests `round, randomness, signature` [INFERRED].
- Exact keys of `get_subnet_hyperparams_v3` result: runtime-dependent, NOT verifiable offline.
- Windows wheel for `bittensor-core`: not listed in its METADATA.
