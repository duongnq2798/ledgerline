# Ledgerline

## Core library (Plan 1)

Deterministic document generator + scorer, no chain dependency.

```bash
uv sync
uv run python scripts/fetch_fonts.py      # bundled OFL fonts (Vietnamese coverage)
uv run playwright install chromium
uv run pytest                              # unit, property, golden and render tests
uv run python scripts/demo_round.py        # render one round into ./out
```

- `ledgerline.gen`: 32-byte seed → 8 documents (3 families × clean/scan/camera) with exact ground truth. The same seed gives byte-identical ground truth on any OS (`tests/golden/truth_v1.json`).
- `ledgerline.score`: typed field comparators (amounts exact, in minor units), Hungarian line-item F1, `doc_acc = 0.65·H + 0.35·F1_rows`, EMA with warm-up, baseline-relative skill, skill³ pool and a mirror of the SDK's u16 quantization (cross-checked against bittensor 11.3.8 in CI: tests/score/test_weights_sdk.py).
- `ledgerline.protocol.caps`: response size/depth/NaN/string/row caps the size and depth caps run before parsing, the string and row caps run after `json.loads`.

## Recompute: check the validator from its published logs

`ledgerline recompute` replays the published round logs into the same scores, clusters and
weights (spec §7). Copy the published `rounds/` directory (`index.json` and
`round-NNNNNN.json.gz`, as `ledgerline serve-public` serves them) to `<dir>/rounds/`, then:

```bash
uv sync --extra chain                                               # Linux/macOS
uv run ledgerline recompute --public <dir>                          # the latest round
uv run ledgerline recompute --public <dir> --round 27               # one round
uv run ledgerline recompute --public <dir> --chain --netuid 697     # and against the chain
```

- Exit 0 `MATCH`, 1 `MISMATCH`, 2 input or config error, 3 inconclusive. Every check prints
  one line; a `skip` line says why it was not checked and is never a pass.
- `--chain` is read-only and needs no wallet and no validator settings: only the network
  (`--network`, else `$LEDGERLINE_NETWORK`, else `test`) and the subnet (`--netuid`, else
  `$LEDGERLINE_NETUID`; Ledgerline is netuid 697 on testnet). It checks the round against the
  validator's on-chain commitment (`chain_*`) and the drand pulse the chain stores
  (`chain_drand`); without `--round` it also finds the published round whose weight vector the
  chain holds now and recomputes it (exit 3 while that round is not published yet, or when the
  vector is a fallback re-submission no published `set` round produced).
- `--what-if FORMULA` computes another formula's clusters and weights from the logged inputs.
  Nothing that depends on the formula is compared, so the verdict is `WHAT-IF`, never `MATCH`;
  the checks it prints are checks of the log itself (hash chain, drand, rescore, ...) and a
  `FAIL` among them is exit 1. With `--chain` it needs `--round`.
- `--skip-signatures` takes the signature outcomes from the log (no bittensor; Windows).

## Public site

https://ledgerline-subnet.vercel.app is the public face of the subnet: the live leaderboard,
every published round with the validator's self-check stamp, how to recompute a round yourself,
and the extraction API. It reads only the files the validator already publishes on port 8100, about once a minute, and
sends nothing to third parties. Code: `site/` (see `site/README.md`); evidence:
`docs/evidence/site/`.

## Public gateway (Plan 4)

The product surface (spec §10): upload a photo (PNG or JPEG) or a one-page PDF of a receipt or
invoice and get the fields back as JSON from a miner, together with that miner's measured
accuracy. Live address, latency and sample answers: [docs/gateway.md](docs/gateway.md).

- Page: `http://77.216.230.5:8101/`. It says: demo, do not upload sensitive documents.
- API (an API key from the operator, `ledgerline gateway-key new`; 20 extractions a day each):

```bash
curl -H "Authorization: Bearer $KEY" -H "Content-Type: image/jpeg" \
  --data-binary @photo.jpg "http://77.216.230.5:8101/v1/extract?schema_id=receipt.v1"
```

- The answer: `result` (the schema's JSON), `confidence` (only if the miner gives one; ours do
  not), `served_by` (hotkey, uid, latency and every miner tried), `accuracy` and `upload` (size
  and sha256). `accuracy` is measured, not promised: there is no ground truth for an upload, so
  it is the serving miner's record on generated documents of the same schema from the published
  round logs (skill, EMA, rounds scored, median latency; per schema the mean document accuracy,
  line-item F1 and, per field, how often it was exact).
- Round pages with the validator's own recompute badge and the commands to check it yourself:
  `http://77.216.230.5:8100/rounds/index.html`.

### Gateway threat model

- **Cost abuse.** Every extraction is a paid model call. Before any miner call the gateway
  checks size (10 MiB, 50 megapixels, one PDF page), the per-address limit (10 an hour) and the
  key's quota; a global cap of 200 miner calls a UTC day bounds the spend at about $0.21 a day
  at the measured per-call cost, and at most 2 run at once. A flood from many addresses can use
  up the day's budget (the page then says so until 00:00 UTC); it cannot raise the spend.
- **Privacy.** Uploads stay in memory and are never written to disk or logs; the gateway keeps
  the time, schema, size, sha256, serving miner and latency. Client addresses live in memory
  for the hourly limit only. EXIF (GPS) is removed and the image is scaled to 2048 px before it
  leaves. The miner sends the image to its vision-model provider's API (a third party) and
  keeps the extracted JSON, not the image, in memory for up to 30 minutes. The port is plain
  HTTP, so an upload crosses the network unencrypted.
- **Trusted lane.** Uploads reach only the listed hotkeys at the listed loopback URLs (our two
  honest miners); a miner off the list is never contacted, however well it scores. The gateway
  signs with its own unregistered hotkey and refuses to start with the validator's or any
  registered hotkey, so a compromise of the internet-facing process exposes uploads and the
  daily budget, not a stake or validator key.
