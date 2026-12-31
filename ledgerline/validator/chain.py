# ledgerline/validator/chain.py
"""The only module that talks to the chain. bittensor is imported lazily (see Global Constraints)."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

MAX_FIELDS = 3
RAW_MAX = 128


class ChainFailure(RuntimeError):
    """Base class for chain-boundary failures."""


class ChainUnavailable(ChainFailure, ConnectionError):
    """Transport drop or timeout; retrying later may succeed."""


class ChainRejected(ChainFailure):
    """The chain refused the extrinsic or the input is invalid (RATE_LIMITED, NOT_REGISTERED, ...)."""


@dataclass(frozen=True)
class Neuron:
    uid: int
    hotkey: str
    coldkey: str
    axon: str | None
    validator_permit: bool
    stake: float


@dataclass(frozen=True)
class Snapshot:
    block: int
    tempo: int
    neurons: tuple[Neuron, ...]

    def by_hotkey(self) -> dict[str, Neuron]:
        return {n.hotkey: n for n in self.neurons}


@dataclass(frozen=True)
class Hyper:
    tempo: int
    max_weights_limit: int
    min_allowed_weights: int
    weights_version: int
    commit_reveal_period: int
    commit_reveal_enabled: bool


_EXTRINSIC_ID = re.compile(r"([0-9]{1,12})-([0-9]{1,6})")


@dataclass(frozen=True)
class Receipt:
    """What the SDK's ExtrinsicResult exposes: no extrinsic hash and no built extras (so no
    CRv3 `reveal_round`; research/SDK_11_3_8_API.md Q7). `extrinsic_id` is "<block>-<idx>"."""

    block_hash: str | None
    extrinsic_id: str | None

    @property
    def block(self) -> int | None:
        m = _EXTRINSIC_ID.fullmatch(self.extrinsic_id or "")
        return int(m.group(1)) if m else None

    def to_dict(self) -> dict[str, Any]:
        return {"block_hash": self.block_hash, "extrinsic_id": self.extrinsic_id,
                "block": self.block}


@dataclass(frozen=True)
class Pulse:
    """A stored drand quicknet pulse. randomness = sha256(signature) on quicknet, so logging the
    signature lets anyone check the seed offline against drand's public key."""

    randomness: bytes
    signature: bytes | None


@dataclass(frozen=True)
class Commitment:
    """A hotkey's commitment on the subnet as `Commitments.CommitmentOf` holds it: only the
    latest one, with the block it was stored at. `fields` are (kind, bytes) pairs, kind
    "Sha256" or "Raw", in the shape `commit` takes."""

    block: int
    fields: tuple[tuple[str, bytes], ...]


class Chain(Protocol):
    def block(self) -> int: ...
    def snapshot(self) -> Snapshot: ...
    def hyperparameters(self) -> Hyper: ...
    def drand_last_round(self) -> int: ...
    def drand_randomness(self, round_: int) -> bytes | None: ...
    def drand_pulse(self, round_: int) -> Pulse | None: ...
    def commit(self, fields: list[tuple[str, bytes]]) -> Receipt: ...
    def set_weights(self, uids: list[int], weights: list[float], version_key: int) -> Receipt: ...
    def weights_row(self, uid: int) -> dict[int, int]: ...
    def commitment(self, hotkey: str) -> Commitment | None: ...


def neuron_from(n: Any) -> Neuron:
    rao = getattr(getattr(n, "total_stake", None), "rao", None)
    if rao is None:
        raise ValueError("neuron total_stake missing or has no .rao")
    stake = rao
    return Neuron(uid=int(n.uid), hotkey=str(n.hotkey), coldkey=str(n.coldkey),
                  axon=n.axon if isinstance(n.axon, str) and n.axon else None,
                  validator_permit=bool(n.validator_permit), stake=int(stake) / 1e9)


def parse_pulse(v: Any) -> bytes | None:
    p = parse_pulse_full(v)
    return None if p is None else p.randomness


def _pulse_signature(sig: Any) -> bytes | None:
    """Best effort: the signature is evidence only, never needed to run a round."""
    try:
        raw = bytes.fromhex(sig.removeprefix("0x")) if isinstance(sig, str) else bytes(sig)
    except (TypeError, ValueError):
        return None
    return raw or None


def parse_pulse_full(v: Any) -> Pulse | None:
    """Decoded `Drand.Pulses[round]` (TESTNET_PROBE: a dict of round, 0x-hex randomness and
    0x-hex 48-byte signature) or None when the round is not stored."""
    if v is None:
        return None
    if not isinstance(v, dict) or "randomness" not in v:
        raise ValueError(f"unexpected pulse shape: {type(v).__name__}")
    r = v["randomness"]
    raw = bytes.fromhex(r.removeprefix("0x")) if isinstance(r, str) else bytes(r)
    if len(raw) != 32:
        raise ValueError(f"drand randomness must be 32 bytes, got {len(raw)}")
    return Pulse(raw, _pulse_signature(v.get("signature")))


def commitment_info(fields: list[tuple[str, bytes]]) -> dict[str, Any]:
    if not 1 <= len(fields) <= MAX_FIELDS:
        raise ValueError(f"1..{MAX_FIELDS} commitment fields, got {len(fields)}")
    out = []
    for kind, data in fields:
        if kind == "Sha256":
            if len(data) != 32:
                raise ValueError("Sha256 field needs 32 bytes")
            out.append({"Sha256": bytes(data)})
        elif kind == "Raw":
            if not 0 < len(data) <= RAW_MAX:
                raise ValueError(f"Raw field needs 1..{RAW_MAX} bytes")
            out.append({f"Raw{len(data)}": bytes(data)})
        else:
            raise ValueError(f"unsupported commitment field kind {kind!r}")
    return {"fields": out}


def parse_weights_row(v: Any) -> dict[int, int]:
    """Decoded `SubtensorModule.Weights[netuid][uid]`: the revealed (uid, u16) pairs of one
    validator. None or empty means no weights. Any other shape is a ValueError naming it."""
    if v is None:
        return {}
    if not isinstance(v, (list, tuple)):
        raise ValueError(f"unexpected weights row shape: {type(v).__name__}")  # noqa: TRY004
    out: dict[int, int] = {}
    for pair in v:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError(f"unexpected weights row entry: {pair!r}")
        uid, w = pair
        if (not isinstance(uid, int) or not isinstance(w, int) or isinstance(uid, bool)
                or isinstance(w, bool) or not 0 <= uid <= 65535 or not 0 <= w <= 65535):
            raise ValueError(f"weights row entry out of range: {pair!r}")
        out[uid] = w
    return out


def _field_bytes(v: Any) -> bytes:
    if isinstance(v, (bytes, bytearray)):
        return bytes(v)
    if isinstance(v, str) and v.startswith("0x"):
        return bytes.fromhex(v[2:])
    if isinstance(v, (list, tuple)) and all(
            isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= 255 for x in v):
        return bytes(v)
    raise ValueError(f"unexpected commitment field value: {type(v).__name__}")


def parse_commitment(v: Any) -> Commitment | None:
    """Decoded `Commitments.CommitmentOf[netuid][hotkey]` (research/SDK_11_3_8_API.md §7,
    "Read back": {"block", "deposit", "info": {"fields": [...]}}), or None when the hotkey has
    no commitment. A field is a one-key dict, {"Sha256": v} or {"Raw<N>": v}, where v is bytes,
    "0x" hex or a list of byte values; a field list wrapped in one more list is unwrapped. The
    read is unprobed until the deploy task's probe, so any other shape is a ValueError naming
    what it found."""
    if v is None:
        return None
    if not isinstance(v, dict) or not isinstance(v.get("info"), dict):
        raise ValueError(f"unexpected commitment shape: {type(v).__name__}")  # noqa: TRY004
    block = v.get("block")
    if not isinstance(block, int) or isinstance(block, bool) or block < 0:
        raise ValueError(f"unexpected commitment block: {block!r}")
    fields = v["info"].get("fields")
    if (isinstance(fields, (list, tuple)) and len(fields) == 1
            and isinstance(fields[0], (list, tuple))):
        fields = fields[0]
    if not isinstance(fields, (list, tuple)) or not 1 <= len(fields) <= MAX_FIELDS:
        raise ValueError(f"unexpected commitment fields: {type(fields).__name__}")
    out = []
    for f in fields:
        if not isinstance(f, dict) or len(f) != 1:
            raise ValueError(f"unexpected commitment field: {f!r}"[:200])
        ((kind, raw),) = f.items()
        data = _field_bytes(raw)
        if kind == "Sha256" and len(data) == 32:
            out.append(("Sha256", data))
        elif kind == f"Raw{len(data)}" and 0 < len(data) <= RAW_MAX:
            out.append(("Raw", data))
        else:
            raise ValueError(f"unexpected commitment field {kind!r} of {len(data)} bytes")
    return Commitment(block, tuple(out))


def hyper_from(d: dict[str, Any]) -> Hyper:
    try:
        return Hyper(tempo=int(d["tempo"]), max_weights_limit=int(d["max_weights_limit"]),
                     min_allowed_weights=int(d["min_allowed_weights"]),
                     weights_version=int(d["weights_version"]),
                     commit_reveal_period=int(d["commit_reveal_period"]),
                     commit_reveal_enabled=bool(d["commit_reveal_weights_enabled"]))
    except (KeyError, TypeError) as e:
        raise ValueError(f"hyperparameters missing {e}") from e


def receipt_from(res: Any) -> Receipt:
    return Receipt(block_hash=getattr(res, "block_hash", None),
                   extrinsic_id=getattr(res, "extrinsic_id", None))


def _wrap[T](fn: Callable[[], T]) -> T:
    """Map SDK exceptions to typed chain failures.

    The SDK's ChainError import path is not documented in research/SDK_11_3_8_API.md (only the
    name ChainError, ErrorCode.*, BittensorError), so it is recognised by class name in the MRO.
    """
    try:
        return fn()
    except ChainFailure:
        raise
    except (ConnectionError, TimeoutError, OSError) as e:
        raise ChainUnavailable(str(e) or type(e).__name__) from e
    except Exception as e:
        names = {c.__name__ for c in type(e).__mro__}
        if names & {"ChainError", "BittensorError"}:
            code = getattr(e, "code", None)
            raise ChainRejected(str(code) if code is not None else str(e)) from e
        raise


class BittensorChain:
    """bittensor 11.3.8 SyncClient adapter. All writes are signed by the wallet's hotkey;
    fees are charged to its coldkey (research/SDK_11_3_8_API.md §5–7)."""

    def __init__(self, network: str, netuid: int, wallet: Any) -> None:
        import bittensor as bt

        self._bt = bt
        self.netuid = netuid
        self._wallet = wallet
        self._cm = bt.SyncClient(network)
        self._client = self._cm.__enter__()

    def close(self) -> None:
        self._cm.__exit__(None, None, None)

    def block(self) -> int:
        return _wrap(lambda: int(self._client.block))

    def snapshot(self) -> Snapshot:
        mg = _wrap(lambda: self._client.subnets.metagraph(self.netuid))
        if mg is None:
            raise LookupError(f"subnet {self.netuid} does not exist")
        if not mg.neurons or int(mg.tempo) <= 0:
            raise ChainFailure(f"degenerate metagraph for subnet {self.netuid}: "
                               f"{len(mg.neurons)} neurons, tempo {mg.tempo}")
        return Snapshot(block=int(mg.block), tempo=int(mg.tempo),
                        neurons=tuple(neuron_from(n) for n in mg.neurons))

    def balance_rao(self, coldkey: str) -> int:
        """Free balance of an address, in rao (1e-9 TAO). Read-only."""
        return _wrap(lambda: int(self._client.balances.get(coldkey).rao))

    def burn_rao(self) -> int:
        """What registering one hotkey costs right now, in rao, without fees. Read-only."""
        return _wrap(lambda: int(self._client.subnets.burn(self.netuid).rao))

    def hyperparameters(self) -> Hyper:
        d = _wrap(lambda: self._client.read("subnet_hyperparameters", netuid=self.netuid))
        if d is None:
            raise LookupError(f"subnet {self.netuid} does not exist")
        return hyper_from(d)

    def drand_last_round(self) -> int:
        return _wrap(lambda: int(self._client.query(self._bt.storage.Drand.LastStoredRound)))

    def drand_pulse(self, round_: int) -> Pulse | None:
        return parse_pulse_full(
            _wrap(lambda: self._client.query(self._bt.storage.Drand.Pulses, [round_])))

    def drand_randomness(self, round_: int) -> bytes | None:
        p = self.drand_pulse(round_)
        return None if p is None else p.randomness

    def commit(self, fields: list[tuple[str, bytes]]) -> Receipt:
        call = self._bt.calls.Commitments.set_commitment(netuid=self.netuid,
                                                         info=commitment_info(fields))
        def go() -> Any:
            res = self._client.submit_call(call, self._wallet, signer="hotkey")
            res.raise_for_failure()
            return res

        res = _wrap(go)
        return receipt_from(res)

    def weights_row(self, uid: int) -> dict[int, int]:
        """The weights the chain holds for validator `uid` (the latest revealed vector)."""
        return parse_weights_row(_wrap(lambda: self._client.query(
            self._bt.storage.SubtensorModule.Weights, [self.netuid, uid])))

    def commitment(self, hotkey: str) -> Commitment | None:
        """`hotkey`'s latest commitment on this subnet (None: it has none). Read-only."""
        return parse_commitment(_wrap(lambda: self._client.query(
            self._bt.storage.Commitments.CommitmentOf, [self.netuid, hotkey])))

    def set_weights(self, uids: list[int], weights: list[float], version_key: int) -> Receipt:
        intent = self._bt.SetWeights(netuid=self.netuid, uids=list(uids), weights=list(weights),
                                     version_key=version_key)
        def go() -> Any:
            res = self._client.execute(intent, self._wallet)
            res.raise_for_failure()
            return res

        res = _wrap(go)
        return receipt_from(res)
