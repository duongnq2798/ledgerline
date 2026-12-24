# API

Ledgerline has two HTTP interfaces:

- **The miner protocol**, `POST /extract`: what the validator sends every miner each round.
  You implement (or run) it to mine.
- **The gateway API**, `POST /v1/extract`: the product surface. You call it to turn an image of
  an invoice or receipt into JSON.

Both carry the same output schemas: `commercial_invoice.v1`, `receipt.v1`, `receipt.v2` and
`vn_einvoice.v1` (`ledgerline/schemas/`). `receipt.v2` is `receipt.v1` plus `service_charge`: a
charge for service that the seller adds to the bill, never part of `tax_total`. Rounds send it once
the formula `v6-service-charge` is live (planned for 2026-12-28); until then the gateway's answer for
it carries no measured accuracy. After the switch it is `receipt.v1` that loses its figures, once
its last documents leave the 20 newest published rounds.

### Amounts

Amounts are JSON integers in minor units, scaled by the document's currency:

- whole units for VND, IDR, JPY and KRW; hundredths for every other currency (`$12.34` is 1234);
- a printed ",00" or ".00" on a whole-unit currency is dropped, and other decimals are rounded
  half up;
- `currency` is the three-letter code (Rp is IDR), or null if the document prints none. Then the
  amounts are in hundredths when the document prints two decimals, in whole units otherwise, and
  nothing in the answer proves which: check `currency` before you use the amounts.

**IDR departs from ISO 4217**, which gives it two decimals. Rupiah is priced in whole units, so we
read it that way; multiply by 100 for software that follows ISO.

## Miner protocol: `POST /extract`

Code: `ledgerline/protocol/` (wire models, signing, caps) and `ledgerline/miner/server.py`.
The miner guide shows how to run one: https://ledgerlinesubnet.com/docs/mining.

### Request (validator → miner)

```json
{
  "request_id": "ce21d9d365050e4152f892f0580698c7",
  "schema_id": "receipt.v1",
  "image": { "mime": "image/jpeg", "b64": "<base64 of the document image>" },
  "deadline_ms": 20000
}
```

| Field | Rule |
|---|---|
| `request_id` | 32 lowercase hex characters, unique per round, document and miner: `sha256` of a domain tag, the round seed, the document id and the miner's hotkey (`validator/randomness.py`), so `recompute` can re-derive it |
| `schema_id` | One of the schema ids above |
| `image.mime` | `image/png` or `image/jpeg` |
| `image.b64` | At most 3 MiB of image (4 MiB of base64) |
| `deadline_ms` | 1,000 to 60,000; the validator sends 20,000 |

Every request carries `btauth/1` headers from the bittensor SDK (`http_auth.sign`): the
validator's hotkey signs the method, path, body and the receiving miner's hotkey. The miner
verifies them before reading the body and fails closed: a sender that is not in
`LEDGERLINE_ALLOWLIST` is refused.

### Response (miner → validator)

```json
{
  "request_id": "ce21d9d365050e4152f892f0580698c7",
  "schema_id": "receipt.v1",
  "result": { "...": "the schema's fields" },
  "confidence": {}
}
```

- The body must be exactly these keys; `request_id` and `schema_id` must echo the request.
- The `X-Ledgerline-Sig` header signs the answer with the miner's hotkey (sr25519):
  `"0x" + 128 hex` over `sha256("ledgerline-resp/1" ‖ request_id ‖ sha256(body))`.
- Size and depth caps apply before parsing; string and row caps after, and NaN is refused.
  An unsigned, badly signed, late or over-cap answer scores 0.
- `GET /health` returns `{"ok": true}`.

`ledgerline miner-check --url http://127.0.0.1:8091 --miner-hotkey <ss58>` sends your running
miner generated documents, signed the same way, and prints the score each would get
(`--tier hard` for the hard tier only). It needs no registration.

## Gateway API: `POST /v1/extract`

The full reference, with a recorded answer and every limit, is on the site:
https://ledgerlinesubnet.com/docs/gateway. In short:

| Method and path | What it does |
|---|---|
| `GET http://77.216.230.5:8101/` | Upload page, for a person with a browser |
| `POST http://77.216.230.5:8101/v1/extract?schema_id=<id>` | The API; no key needed |
| `GET http://77.216.230.5:8101/health` | Liveness, the published round and today's budget |

```bash
curl -s -X POST "http://77.216.230.5:8101/v1/extract?schema_id=receipt.v2" \
  --data-binary @receipt.jpg
```

- **Body:** the raw file. Its type is read from its magic bytes; a `Content-Type` header is
  ignored.
- **Authentication:** none needed. Calls without a key share 150 of the day's 200 miner calls. A
  Bearer key issued by the operator (`ledgerline gateway-key new`) allows up to 20 extractions a
  day and can also use the last 50 calls; a wrong key is refused.
- **Answer:** `result` (the schema's JSON), `checks` (do its own numbers agree: rows, subtotal,
  total, date), `served_by` (miner hotkey, uid, latency and every
  miner tried), `accuracy` (that miner's measured record on generated documents of the same
  schema, from the published round logs) and `upload` (size and sha256).
- **Errors:** JSON `{"error": <code>, "detail": <text>}`. 400 `empty` / `bad_visitor`, 401 `api_key`, 403 `cross_site`, 408 `slow_upload`,
  413 `too_large` / `too_many_pixels` / `too_detailed`, 415 `heic` / `unsupported_type` /
  `pdf_unavailable`, 422 `schema_id` / `undecodable` / `bad_aspect` / `jpeg_structure` /
  `pdf_unreadable` / `pdf_pages` / `pdf_page_size`,
  429 `ip_rate` / `key_quota`, 502 `no_answer`, 503 `daily_cap` / `busy` / `keys_unavailable`, 504 `timeout`.

A demo on testnet over plain HTTP: do not upload sensitive documents.

## Public round data

Read-only files, the same bytes on the validator and through the site's CDN:

| URL | Content |
|---|---|
| `https://ledgerline-subnet.vercel.app/data/rounds/index.json` | Every published round with its sha256 |
| `https://ledgerline-subnet.vercel.app/data/rounds/round-NNNNNN.json.gz` | One round log |
| `http://77.216.230.5:8100/leaderboard.json` | The current leaderboard |
| `http://77.216.230.5:8100/rounds/round-NNNNNN.check.json` | The validator's self-check stamp for a round |

`ledgerline verify` and `ledgerline recompute` read these
([DEVELOPMENT.md](DEVELOPMENT.md#verify-a-published-round)).

**`tool.code_sha` in older check files is wrong.** It should name the commit that recomputed the
round. The self-check read it once, when it started on 2026-12-12, so results it wrote after the
next deploy (2026-12-13) still say `10acf68` although newer code ran. The verdicts are not
affected: each check is a new process on the code deployed at that time. We did not rewrite the old
files. To recompute a round, use the current `main`; `10acf68` does not know `v5-hard-docs`, which
rounds from 535 on use. The commit the validator itself ran is `generator.code_sha` in the round
log. Since the fix the commit is read for every check, and is `unknown` if a deploy happened during
it.
