"""Which model reads the pages: the provider behind a key, models that take images, what a page
costs, and one real call before anything else is set up."""

from __future__ import annotations

import asyncio
import json
import re
import secrets
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

import httpx

from ..config import vlm_config
from ..gen.round import RenderedDoc
from ..miner.backends import Job
from ..miner.backends.vlm import VlmBackend, VlmConfig, VlmError
from ..score.document import score_document

PAGES_PER_DAY = 8 * 48  # 8 documents a round, a round every 30 minutes
SLOW_S = 14.0  # a round allows 20 s for a page, network and the odd bad minute included
# Tokens for one page, between our two measured miners (deploy/README.md section 8).
PAGE_TOKENS = (2500, 1000)


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    kind: str  # LEDGERLINE_VLM_PROVIDER
    base_url: str
    prefixes: tuple[str, ...] = ()  # key prefixes that belong to this provider alone


PROVIDERS = (
    Provider("openrouter", "OpenRouter", "openai", "https://openrouter.ai/api/v1", ("sk-or-",)),
    Provider("anthropic", "Anthropic (Claude)", "anthropic", "", ("sk-ant-",)),
    Provider("openai", "OpenAI", "openai", "https://api.openai.com/v1",
             ("sk-proj-", "sk-svcacct-")),
    Provider("google", "Google Gemini", "openai",
             "https://generativelanguage.googleapis.com/v1beta/openai", ("AIza",)),
)
CATALOG_URL = "https://openrouter.ai/api/v1/models"  # public: ids, input types and prices

# Our own miners run Claude Haiku 5.5 and DeepSeek Flash with this repository's prompt.
_OURS = re.compile(r"claude-haiku-(5[.-]5|latest)|deepseek\S*flash", re.IGNORECASE)
WHY_NOT_OURS = ("Our own miners run Claude Haiku 5.5 and DeepSeek Flash with this prompt: the same "
                "model gives the same answers, and miners with the same answers share one payment.")
# Fast, cheap OpenRouter models that took images when this list was made (2026-12-31). Each is
# looked up in the public catalog again before it is offered. The first offer is drawn at random,
# from the three cheapest, so that people who press Enter do not all end up with the same model, and
# one shared payment.
SUGGESTED = ("openai/gpt-6-luna", "qwen/qwen3.8-flash", "mistralai/mistral-5-flash",
             "z-ai/glm-5.3-flash", "google/gemini-3.1-flash-lite", "minimax/minimax-m3.1-flash")
OFFER = 5
_shuffle = secrets.SystemRandom().shuffle


def runs_like_ours(model: str) -> bool:
    return bool(_OURS.search(model))


def provider_of(key: str) -> Provider | None:
    """The provider a key belongs to, only where its prefix is certain."""
    return next((p for p in PROVIDERS if key.startswith(p.prefixes)), None)


KEY, MODEL, BASE, KIND = ("LEDGERLINE_VLM_API_KEY", "LEDGERLINE_VLM_MODEL",
                          "LEDGERLINE_VLM_BASE_URL", "LEDGERLINE_VLM_PROVIDER")


def merge(old: Mapping[str, str], given: Mapping[str, str]) -> dict[str, str]:
    """The settings in miner.env with the given ones over them. A key never travels to another
    provider: when the provider changes, only what was given counts."""
    new = {k: v for k, v in given.items() if old.get(k) != v}
    p = provider_of(new.get(KEY, "")) if BASE not in given else None
    here = Provider("", "", old.get(KIND, "openai"), old.get(BASE, ""))
    if BASE in new or KIND in new or (p and (p.kind, p.base_url) != (here.kind, here.base_url)):
        return dict(given)
    keep = (KEY, MODEL, BASE, KIND) if MODEL in new else tuple(old)
    return {**{k: old[k] for k in keep if k in old}, **given}


@dataclass(frozen=True)
class Listed:
    """One model of the public catalog. Prices are US dollars per token."""

    id: str
    price_in: float
    price_out: float
    params: frozenset[str]
    expires: bool

    def page_cost(self, tokens: tuple[int, int] = PAGE_TOKENS) -> float:
        return tokens[0] * self.price_in + tokens[1] * self.price_out


def catalog(http: httpx.Client) -> dict[str, Listed]:
    """Models that take an image and answer in text. Empty when the list cannot be read: then
    the user names a model, and the test call decides."""
    try:
        r = http.get(CATALOG_URL)
        rows = r.json()["data"] if r.status_code == 200 else []
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return {}
    out = {}
    for m in rows:
        try:
            kinds, price = m["architecture"], m["pricing"]
            if ("image" in kinds["input_modalities"] and kinds["output_modalities"] == ["text"]
                    and float(price["prompt"]) >= 0):
                out[m["id"]] = Listed(m["id"], float(price["prompt"]), float(price["completion"]),
                                      frozenset(m.get("supported_parameters") or ()),
                                      bool(m.get("expiration_date")))
        except (KeyError, TypeError, ValueError):
            continue
    return out


class KeyRefused(Exception):
    pass


def _model_rows(http: httpx.Client, p: Provider, key: str) -> list[dict[str, Any]]:
    """The provider's own list, for this key. KeyRefused when it says the key is wrong; empty when
    it has no list."""
    if p.kind == "anthropic":
        url, headers = "https://api.anthropic.com/v1/models?limit=1000", {
            "x-api-key": key, "anthropic-version": "2023-06-01"}
    else:
        url, headers = f"{p.base_url.rstrip('/')}/models", {"authorization": f"Bearer {key}"}
    try:
        r = http.get(url, headers=headers)
        # Google answers 400 to a bad key. A list request has nothing else to be wrong about.
        if r.status_code in (400, 401, 403):
            raise KeyRefused(f"{p.name} refused this key (HTTP {r.status_code})")
        rows = r.json().get("data") if r.status_code == 200 else []
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, AttributeError):
        return []
    return [m for m in rows or () if isinstance(m, dict) and isinstance(m.get("id"), str)]


def _catalog_id(p: Provider, model: str) -> str:
    """How the public catalog spells a provider's own model id."""
    model = model.removeprefix("models/")
    if p.id == "anthropic":
        model = re.sub(r"-(\d)-(\d)(?!\d)", r"-\1.\2", model)
    return model if p.id == "openrouter" else f"{p.id}/{model}"


@dataclass(frozen=True)
class Choice:
    model: str
    listed: Listed | None  # None: no price known


def choices(http: httpx.Client, p: Provider, key: str, shelf: Mapping[str, Listed],
            shuffle: Callable[[list], None] = _shuffle) -> list[Choice]:
    """Models to offer, the default first. Every one is in a list read just now, takes images and
    is not one that our own miners run. Raises KeyRefused."""
    if p.id == "openrouter":
        fit = [shelf[m] for m in SUGGESTED if m in shelf and not shelf[m].expires]
        if len(fit) < 3:  # the short list has aged: any plain model at a similar price
            fit = [m for m in shelf.values() if not re.search(r"[:~]", m.id) and not m.expires
                   and "response_format" in m.params and 0.0002 <= m.page_cost() <= 0.002]
        fit = [m for m in fit if not runs_like_ours(m.id)]
        shuffle(fit)
        low = sorted(m.page_cost() for m in fit)[:3]
        fit.sort(key=lambda m: m.page_cost() > low[-1])  # stable: the draw decides among the cheap
        return [Choice(m.id, m) for m in fit[:OFFER]]
    rows = _model_rows(http, p, key)
    if p.id == "anthropic":  # its own list says what a model can do
        def can(m: dict, what: str) -> bool:
            return bool(((m.get("capabilities") or {}).get(what) or {}).get("supported"))

        rows = [m for m in rows if can(m, "image_input") and can(m, "effort")
                and m.get("lifecycle", "active") == "active"]
        known = [Choice(m["id"], shelf.get(_catalog_id(p, m["id"]))) for m in rows]
    else:
        known = [Choice(m["id"], shelf[c]) for m in rows
                 if (c := _catalog_id(p, m["id"])) in shelf and not shelf[c].expires]
        if p.id == "openai":  # its reasoning models refuse the max_tokens this miner sends
            known = [c for c in known if "reasoning" not in c.listed.params]
    known = [c for c in known if not runs_like_ours(c.model)]
    return sorted(known, key=lambda c: c.listed.page_cost() if c.listed else 1.0)[:OFFER]


@dataclass(frozen=True)
class LocalServer:
    name: str
    base_url: str
    models: tuple[str, ...]


LOCAL_PORTS = ((11434, "Ollama"), (8000, "vLLM"), (8080, "llama.cpp"), (1234, "LM Studio"))


def local_servers(http: httpx.Client, ports: Iterable[tuple[int, str]] = LOCAL_PORTS
                  ) -> list[LocalServer]:
    """Model servers on this machine that list a model. Ollama also says which take images."""
    out = []
    for port, name in ports:
        root = f"http://127.0.0.1:{port}"
        try:
            r = http.get(f"{root}/v1/models", timeout=2.0)
            ids = [m["id"] for m in r.json()["data"]] if r.status_code == 200 else []
            if name == "Ollama":
                ids = [m for m in ids if "vision" in (http.post(
                    f"{root}/api/show", json={"model": m}, timeout=5.0).json()
                    .get("capabilities") or ())]
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            continue
        if ids and all(isinstance(m, str) for m in ids):
            out.append(LocalServer(name, f"{root}/v1", tuple(ids)))
    return out


def per_day(page_cost: float) -> str:
    """What a page and a day cost, in dollars."""
    day = page_cost * PAGES_PER_DAY
    return f"about ${day:.2f} a day" if day >= 0.01 else "less than $0.01 a day"


# --- the test call ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Tried:
    ok: bool
    seconds: float
    score: float = 0.0
    problem: str = ""  # what went wrong, in plain words
    status: int | None = None
    slow: bool = False
    tokens: tuple[int, int] | None = None
    cost: float | None = None  # dollars, when the provider says


class _Seen:
    """What the provider sent beside the answer: status, error text, usage. Never the request."""

    def __init__(self) -> None:
        self.status: int | None = None
        self.detail = ""
        self.usage: dict[str, Any] = {}

    def read(self, status: int, body: bytes) -> None:
        self.status = status
        try:
            obj = json.loads(body)
            obj = obj[0] if isinstance(obj, list) else obj  # Google wraps an error in a list
            self.usage = obj.get("usage") or {}
            err = obj.get("error")
            text = err.get("message") if isinstance(err, dict) else err
        except (ValueError, AttributeError, IndexError):
            return
        if isinstance(text, str):
            self.detail = re.sub(r"[^\x20-\x7e]+", " ", text)[:200].strip()


class _Tap(httpx.AsyncBaseTransport):
    def __init__(self, seen: _Seen, inner: httpx.AsyncBaseTransport | None) -> None:
        self.seen, self.inner = seen, inner or httpx.AsyncHTTPTransport(trust_env=False)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        r = await self.inner.handle_async_request(request)
        body = bytearray()
        async for part in r.aiter_bytes():
            body += part
            if len(body) > 1 << 20:
                break
        await r.aclose()
        self.seen.read(r.status_code, bytes(body))
        return httpx.Response(r.status_code, content=bytes(body), request=request)


class _ClaudeTap:
    """Stands in for the Anthropic client in `ClaudeBackend` and notes the status and usage."""

    def __init__(self, seen: _Seen, client: Any) -> None:
        self.seen, self.client, self.messages = seen, client, self

    def with_options(self, **kw: Any) -> _ClaudeTap:
        return _ClaudeTap(self.seen, self.client.with_options(**kw))

    async def create(self, **kw: Any) -> Any:
        try:
            r = await self.client.messages.create(**kw)
        except Exception as e:
            self.seen.read(getattr(e, "status_code", None),
                           json.dumps(getattr(e, "body", None) or {}, default=str).encode())
            raise
        u = r.usage
        self.seen.status, self.seen.usage = 200, {"input_tokens": u.input_tokens,
                                                  "output_tokens": u.output_tokens}
        return r


def _problem(seen: _Seen, error: str, cfg: VlmConfig) -> str:
    said = f' It said: "{seen.detail}"' if seen.detail else ""
    s = seen.status
    if s in (401, 403):
        return f"the provider refused the key (HTTP {s})." + said
    if s == 402:
        return "the provider wants credit on the account first (HTTP 402)." + said
    if s == 404:
        return f"the provider does not have the model {cfg.model} for this key (HTTP 404)." + said
    if s == 429:
        return "the provider's rate limit was reached, or no credit is left (HTTP 429)." + said
    if s == 400:
        return ("the provider refused the request (HTTP 400): the model may not take images, or "
                "it may not accept a setting." + said)
    if s is not None and s >= 500:
        return f"the provider had a problem of its own (HTTP {s}). Try again in a minute." + said
    if "Timeout" in error:
        return "no answer in 18 seconds. A round allows 20, so this model or provider is too slow."
    if s is None:
        return f"the model server could not be reached ({error.rpartition(': ')[2]})."
    return "the model answered, but not in a way the miner can read." + said


def try_model(env: Mapping[str, str], page: RenderedDoc, *,
              transport: httpx.AsyncBaseTransport | None = None,
              claude: Callable[[VlmConfig], Any] | None = None) -> Tried:
    """One page through the miner's own backend: the same request a round makes, sent once."""
    cfg = replace(vlm_config(env), max_attempts=1)
    seen = _Seen()
    if cfg.provider == "anthropic":
        from ..miner.backends.claude import ClaudeBackend, make_client

        backend: Any = ClaudeBackend(cfg, client=_ClaudeTap(seen, (claude or make_client)(cfg)))
    else:
        backend = VlmBackend(cfg, transport=_Tap(seen, transport))
    job = Job("0" * 32, page.plan.schema_id, page.image, page.mime, 19.5)
    t0, error, answer = time.monotonic(), "", {}
    try:
        answer = asyncio.run(backend.extract(job))
    except VlmError as e:
        error = str(e)
    took = time.monotonic() - t0
    u = seen.usage
    used = (u.get("prompt_tokens", u.get("input_tokens")),
            u.get("completion_tokens", u.get("output_tokens")))
    tokens = used if all(isinstance(n, int) for n in used) else None
    cost = u.get("cost") if isinstance(u.get("cost"), int | float) else None
    if error or not answer:
        why = _problem(seen, error, cfg)
        return Tried(False, took, 0.0, why, seen.status, "Timeout" in error, tokens, cost)
    score = score_document(page.plan.schema_id, page.truth, answer).doc_acc
    return Tried(True, took, score, "", seen.status, took > SLOW_S, tokens, cost)


def settle(env: Mapping[str, str], page: RenderedDoc, *, effort: bool,
           say: Callable[[str], None], call: Callable[..., Tried] = try_model
           ) -> tuple[dict[str, str], Tried]:
    """Test the model, and change one setting at a time when the answer points at one: no JSON
    mode after an HTTP 400, less reasoning after a slow answer (`effort`: the model takes that
    setting). Returns the settings that go with the result."""
    env = dict(env)
    got = call(env, page)
    if env.get("LEDGERLINE_VLM_PROVIDER") == "anthropic":
        return env, got
    if got.status == 400 and "LEDGERLINE_VLM_JSON_MODE" not in env:
        say("The provider refused the request (HTTP 400). Trying again without JSON mode ...")
        other = {**env, "LEDGERLINE_VLM_JSON_MODE": "0"}
        if (again := call(other, page)).ok:
            env, got = other, again
    if got.slow and effort and "LEDGERLINE_VLM_REASONING_EFFORT" not in env:
        for level in ("low", "none"):
            say(f"That took {got.seconds:.0f} s. Trying again with reasoning effort {level} ...")
            other = {**env, "LEDGERLINE_VLM_REASONING_EFFORT": level}
            again = call(other, page)
            if again.ok and not again.slow:
                return other, again
    return env, got
