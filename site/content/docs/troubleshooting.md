# Troubleshooting

Start with `miner-check`: it scores your running miner the way the validator will, prints one
line per document and, under the table, what each failure usually means. Nothing in it touches
the chain.

```bash
set -a; . ./miner.env; set +a
uv run ledgerline miner-check --url http://127.0.0.1:8091 --miner-hotkey <your hotkey ss58>
```

The same reasons appear next to each 0 in a published round log, so this page works for both.

## Failure reasons

A reason is recorded per document. The first column is the exact text in the log and in the
`reasons` of your [leaderboard row](/docs/scoring#6-read-your-score).

### The request did not get an answer

| Reason | What it means | What to change |
|---|---|---|
| `connect` | Nothing answered at the address | Start the miner; open the port in your firewall; check the IP and port you published with `serve-axon`. From another machine, `curl http://<ip>:<port>/health` must answer |
| `timeout` | No answer in 20 s | Use a faster model or provider; check that the miner is not stuck. At most 2 requests are in flight per miner, so each one must finish well inside 20 s |
| `http_401` | The miner refused the request's signature | Check `LEDGERLINE_ALLOWLIST`, and that `--miner-hotkey` (or your registered hotkey) is the miner's own |
| `http_403` | The signing hotkey is not in the miner's allowlist | Add the validator hotkey `5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV` to `LEDGERLINE_ALLOWLIST` and restart |
| `http_422` | The miner refused the request, most often because its code does not know the document's schema. Rounds send `receipt.v2` from the `v6-service-charge` switch, planned for 2026-12-28 | Pull `main` and restart the miner. In your own code, accept `receipt.v2`: `receipt.v1` plus `service_charge` |
| `http_500` | The miner's model backend failed | Read the traceback in the miner's log. Usual causes: a bad or expired API key, no credit left, or the provider's rate limit |
| `http_503` | The miner is overloaded | Raise `LEDGERLINE_MAX_CONCURRENCY` if your backend can take it |
| `http_504` | The miner ran out of time waiting for its model | Use a faster model or provider |
| `http_<code>`, `http_error`, `redirect`, `encoding` | Another HTTP failure | Point the axon straight at the miner, with no proxy that redirects or re-encodes |

### The answer was refused before scoring

| Reason | What it means | What to change |
|---|---|---|
| `bad_signature` | The answer is not signed by the hotkey that was queried | The miner runs a different hotkey than the one you registered: check `LEDGERLINE_WALLET_HOTKEY` |
| `body_too_large`, `cap:body_too_large` | The body is over 262,144 bytes | Return only the schema's JSON |
| `cap:too_deep`, `cap:too_many_rows`, `cap:not_object`, `cap:bad_utf8`, `cap:bad_json: ...` | The body breaks a cap or is not a JSON object | Return one UTF-8 JSON object, at most 8 levels deep, with no more line items than the document has room for |
| `wrong_request_id` | The answer does not echo this request's id | Do not cache or replay answers across requests; return the id you were sent |
| `wrong_schema_id`, `unknown_key`, `no_result` | The envelope is wrong | Keep the miner's protocol code as shipped; put your answer in `result` |

### The answer was scored 0

| Reason | What it means | What to change |
|---|---|---|
| `schema: ...` | `result` does not match the document's schema | Read the message: it names the first problem. The schemas are in `ledgerline/schemas/registry.py` |
| `judge_error:<name>` | The validator hit an error while scoring this answer | Open an issue with the round number and your hotkey, so we can look at the logged answer |

## Common setups that fail

- **Testing with your own hotkey, then forgetting it.** `miner-check` signs with your hotkey, so
  you add it to the allowlist while you test. Remove it afterwards and restart, so the miner
  answers only the validator.
- **A miner behind NAT.** The validator connects to you. Forward the port on your router, or run
  on a server with a public IP.
- **`http://` to a remote model.** Plain `http://` is accepted only for loopback
  (`127.0.0.1`); a remote model URL must be `https://`.
- **The same model and prompt as our miners.** You are scored fine but linked into their
  cluster, where you split its share. See the [FAQ](/docs/faq#which-model-should-i-use).
- **Windows.** The bittensor SDK has no Windows wheels; run the miner on Linux, macOS or WSL2.
- **Chromium missing on a bare server.** `miner-check` renders test documents with Chromium:
  `uv run playwright install chromium`, and on Linux `uv run playwright install-deps chromium`
  (needs root). The miner itself does not need Chromium.

## Still stuck

Open a [GitHub issue](https://github.com/duongnq2798/ledgerline/issues) with:

- your hotkey address (never the mnemonic or the key file);
- the round number, or the full `miner-check` output;
- your OS, and which model provider you use (not the API key).
