# Gateway API

The gateway turns an image of an invoice or receipt into the schema's JSON, using the subnet's
miners. With each answer it returns the serving miner's measured accuracy, from the validator's
published logs.

> A demo service on testnet, over plain HTTP. Do not upload sensitive documents: no IDs, bank
> statements, medical or personal records.

## Endpoints

| Method and path | What it does |
|---|---|
| `GET http://77.216.230.5:8101/` | The upload page, for a person with a browser |
| `POST http://77.216.230.5:8101/v1/extract?schema_id=<id>` | The API. No key needed |
| `GET http://77.216.230.5:8101/health` | Liveness, the published round and today's budget |

This site's [Try an invoice](/try) page shows three recorded readings beside their documents, and a
recorded API call in full.

## Request

Send the file as the raw request body:

```bash
curl -s -X POST "http://77.216.230.5:8101/v1/extract?schema_id=receipt.v2" \
  --data-binary @receipt.jpg
```

| Parameter | Values |
|---|---|
| `schema_id` | `vn_einvoice.v1` (Vietnamese e-invoice), `commercial_invoice.v1`, `receipt.v2` (with `service_charge`), `receipt.v1` |
| Body | A PNG or JPEG image or a one-page PDF, at most 10 MiB and 50 megapixels. HEIC is refused: convert to JPEG first |

The image is decoded in a separate process with time, CPU and memory limits, its metadata (EXIF,
GPS) is removed, and it is scaled down before it leaves the server.

## Answer

A recorded answer (2026-12-11, published round 86), shortened: some header fields, one line item of six, two
fields of the accuracy table, and the notice cut. Its latency is 0.011 s because the miner
answered from its 30-minute memory; the other recorded answers took 3.98 and 8.60 s at the miner.

```json
{
  "schema_id": "receipt.v1",
  "result": {
    "invoice_number": "HD692866",
    "issue_date": "2026-05-18",
    "currency": "VND",
    "line_items": [
      {
        "amount": 720000,
        "description": "Gạo ST25 túi 5kg",
        "quantity": 4,
        "unit_price": 180000
      }
    ],
    "subtotal": 1197000,
    "tax_total": 95760,
    "total": 1292760
  },
  "confidence": {},
  "served_by": {
    "hotkey": "5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau",
    "uid": 11,
    "latency_s": 0.011,
    "request_id": "ce21d9d365050e4152f892f0580698c7",
    "attempts": [
      {
        "hotkey": "5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau",
        "outcome": "ok",
        "latency_s": 0.011
      }
    ]
  },
  "accuracy": {
    "basis": "There is no ground truth for your upload, so nobody can scor…",
    "hotkey": "5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau",
    "published_round": 86,
    "formula": "v4-syn-llr",
    "miner": {
      "uid": 11,
      "skill": 0.974,
      "ema_syn": 0.9826,
      "rounds_scored": 51,
      "median_latency_s": 4.7884,
      "cluster": 2,
      "cluster_size": 4,
      "latest_round_valid_docs": 8,
      "latest_round_docs": 8
    },
    "schema": {
      "schema_id": "receipt.v1",
      "rounds": [
        67,
        86
      ],
      "docs": 51,
      "valid_docs": 51,
      "mean_doc_acc": 0.976,
      "line_items_f1": 0.9947,
      "fields": {
        "total": {
          "n": 51,
          "exact": 1.0,
          "mean_value": 1.0
        },
        "invoice_number": {
          "n": 51,
          "exact": 0.9804,
          "mean_value": 0.9216
        }
      }
    }
  },
  "upload": {
    "bytes": 51208,
    "sha256": "dcc1598422b84432dd3452b1950e1e4d3f4733561cec6cfd66e1f59eb783c071",
    "kind": "png",
    "sent_mime": "image/png",
    "sent_width": 576,
    "sent_height": 800
  },
  "notice": "Demo service on Bittensor testnet: do not upload sensitive d…"
}
```

| Field | Meaning |
|---|---|
| `result` | The extracted JSON, in the schema's shape. Amounts are integers in minor units, on [this scale](/docs/scoring#amounts) |
| `checks` | Four checks the gateway computes from the result itself: `row_amounts` (quantity × unit price = amount), `rows_to_subtotal`, `subtotal_to_total` and `issue_date`. Each is `pass`, `fail` or `not_checkable`. A `fail` says where to look: the reading or the document may be wrong. A `pass` does not prove a value was read correctly |
| `served_by` | The miner that answered, and every miner tried before it |
| `accuracy` | That miner's measured accuracy on **generated** documents of the same schema, from the published round logs. Nobody has the truth for your upload, so nobody can score this answer. A schema with no document in the last 20 published rounds has no figures: that is `receipt.v2` until `v6-service-charge` is live, and `receipt.v1` some time after |
| `upload` | What was received and what was sent to the miner |

## Errors

Every error is JSON, `{"error": "<code>", "detail": "<one sentence>"}`:

| Status | `error` | Meaning |
|---|---|---|
| 400 | `empty` | No file in the body |
| 400 | `bad_visitor` | Only for the key this site itself uses: the visitor header is missing |
| 401 | `api_key` | An API key was sent and is not valid. Leave the header out to call without a key |
| 408 | `slow_upload` | The upload did not arrive in time |
| 413 | `too_large`, `too_many_pixels`, `too_detailed` | Over 10 MiB, over 50 megapixels, or too costly to decode |
| 415 | `heic`, `unsupported_type`, `pdf_unavailable` | Not a PNG, JPEG or PDF, or a PDF sent to a gateway without PDF support |
| 422 | `schema_id` | Unknown `schema_id` |
| 422 | `undecodable`, `bad_aspect`, `jpeg_structure` | The image could not be decoded, or its shape is not a document's |
| 422 | `pdf_unreadable`, `pdf_pages`, `pdf_page_size` | The PDF could not be rendered, has more than one page, or its page is over 200 inches |
| 429 | `ip_rate` | More than 10 extractions from one address in an hour |
| 429 | `key_quota` | The key's daily quota is used up. It resets at 00:00 UTC |
| 502 | `no_answer` | No trusted miner returned a usable answer |
| 403 | `cross_site` | A browser sent it from another site's page |
| 503 | `daily_cap`, `busy` | Today's budget is used up, or 2 requests are already running or many uploads are arriving |
| 503 | `keys_unavailable` | The key store could not be read |
| 504 | `timeout` | The miners did not answer in time |

## Limits

- 10 extractions per address per hour; 20 per API key per day.
- 200 miner calls per UTC day in total, 50 of them kept for requests with an API key. A
  fallback to a second miner counts as a second call.
- 2 extractions in flight at a time.

## Which miners serve it

Only the **trusted lane**: two miners we run, `vlm` (uid 11) and `vlm-b` (uid 12), the one
with the best published skill first, then the other if it fails. Every answer must be signed by
the miner's hotkey, pass the response caps and match the schema. The gateway signs with its own
unregistered hotkey, which holds nothing.

An outside miner is scored and paid by the validator, but does not receive gateway traffic, and
gateway answers are not scored: there is no truth for an upload.

## Privacy

Your file is handled in memory, never written to disk or to the logs. The gateway keeps the
time, the schema, the file's size, type and SHA-256, which miner answered and how long it took.
Your IP address is held in memory for the hourly limit and never stored. The serving miner sends
the scaled image to its third-party vision-model API to read it, and keeps the extracted JSON
(not the image) in memory for up to 30 minutes, so the same upload again is answered from
memory.

## API keys

You do not need one to try the API. A key can use the calls that are kept for keys, up to its own
daily limit. Keys are issued by hand while the subnet is on testnet. Ask in a
[GitHub issue](https://github.com/duongnq2798/ledgerline/issues). The key is shown once; the
server keeps only its SHA-256.
