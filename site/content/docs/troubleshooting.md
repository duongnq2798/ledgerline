# Troubleshooting

**You used [the one command](/docs/mining)?** Look at the miner with
`~/ledgerline/.venv/bin/ledgerline start --status`, and score it again with the same command and
`--check`. Where this page says to pull `main`, to change `miner.env` or to restart, do the change
and run the one command again. The log is in `journalctl --user -u ledgerline-miner` (as root,
without `--user`), or in `~/ledgerline/.start/miner.log` where there is no systemd.

By hand, start with `miner-check`: it scores your running miner the way the validator will, prints one
line per document and, under the table, what each failure usually means. Nothing in it touches
the chain.

```bash
set -a; . ./miner.env; set +a
uv run ledgerline miner-check --url http://127.0.0.1:8091 --miner-hotkey <your hotkey ss58>
```

The same reasons appear next to each 0 in a published round log, so this page works for both. Your miner's own page, `app.ledgerlinesubnet.com/miners/<your uid>`, counts them
by reason over the last 48 public rounds, and says when a reason hits only some document types.

## Read your miner's log

Round logs are published about 2.5 hours after the round. Your miner's own log is live, and with
current code it writes a line for each request:

| Line | What it means | What to change |
|---|---|---|
| `INFO answered <schema> in <seconds> s (...)` | A signed answer went out | Nothing. The line does not say if the answer is right: the score does |
| `WARNING refused a request (422) for <schema>: this miner's code does not know that schema` | The validator asked for a schema that your code does not have | Pull `main`, run `uv sync --extra chain --extra claude` and restart |
| `ERROR backend vlm failed`, then a traceback | The model call failed, and the validator sees `http_500` | Read the last line. `TimeoutError`: the model was too slow, so use a faster model or provider. If the model reasons first and the provider takes `reasoning_effort`, try `LEDGERLINE_VLM_REASONING_EFFORT='none'`. HTTP 400: see [HTTP 400 from the model](#http-400-from-the-model). Anything else: see `http_500` below |
| `WARNING no answer in time (504) for <schema>` | The request ran out of time in the miner, for example while it waited for a free slot | Use a faster model or provider, or raise `LEDGERLINE_MAX_CONCURRENCY` if your backend can take it |
| `INFO 401 ...` or `INFO 403 ...` | A request was refused before it was read. Your port is public, so strangers cause these too | Only act if `miner-check` or the round log shows `http_401` or `http_403` |
| Nothing at all, more than an hour after `serve-axon` | No request reached the miner | Check the port from another network: `curl http://<ip>:<port>/health` |

The log never holds the document, the answer or a key. If you use `LEDGERLINE_VLM_UPRIGHT`, add
`--extra ocr` to the `uv sync` line.

### HTTP 400 from the model

The log's last line is `VLM API returned HTTP 400`, and the validator sees `http_500`. The provider
rejected a setting. Change one thing at a time, restart the miner from a new shell (the old one
keeps the old values) and run `miner-check` again:

1. Take `LEDGERLINE_VLM_REASONING_EFFORT` out of `miner.env`. Some providers reject it.
2. Set `LEDGERLINE_VLM_JSON_MODE='0'`. JSON mode is on by default and sends `response_format`, which
   some providers, models and local servers reject. The prompt still asks for JSON.
3. Check the model id, and that the model takes images.

Both settings are for the OpenAI-compatible provider. With `LEDGERLINE_VLM_PROVIDER='anthropic'`
they are ignored, and the log's last line is `VLM API request failed: BadRequestError (HTTP 400)`.
The miner always sends Claude's `effort` setting, so use a model that supports it
([Anthropic's list](https://platform.claude.com/docs/en/build-with-claude/effort)).

## Failure reasons

A reason is recorded per document. The first column is the exact text in the log and in the
`reasons` of your [leaderboard row](/docs/scoring#6-read-your-score).

### The request did not get an answer

| Reason | What it means | What to change |
|---|---|---|
| `no_axon`, `bad_axon`, `address_refused` | The hotkey has no address on chain, or one that is not a public IP and port, so no request was sent | Publish the public IP and port again with `serve-axon` |
| `connect` | Nothing answered at the address | Start the miner; open the port in your firewall; check the IP and port you published with `serve-axon`. From another machine, `curl http://<ip>:<port>/health` must answer |
| `timeout` | No answer in 20 s | Use a faster model or provider; check that the miner is not stuck. At most 2 requests are in flight per miner, so each one must finish well inside 20 s |
| `http_401` | The miner refused the request's signature | Check `LEDGERLINE_ALLOWLIST`, and that `--miner-hotkey` (or your registered hotkey) is the miner's own |
| `http_403` | The signing hotkey is not in the miner's allowlist | Add the validator hotkey `5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV` to `LEDGERLINE_ALLOWLIST` and restart |
| `http_422` | The miner refused the request, most often because its code does not know the document's schema. Rounds have sent `receipt.v2` since round 898 | Pull `main` and restart the miner: its log names the schema it refused. In your own code, accept `receipt.v2`: `receipt.v1` plus `service_charge` |
| `http_500` | The miner's model backend failed | Read the traceback in the miner's log. Usual causes: a model that is too slow (`TimeoutError`), a bad or expired API key, no credit left, the provider's rate limit, or a setting it rejects ([HTTP 400](#http-400-from-the-model)) |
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
- **A miner behind NAT, or in WSL2.** The validator connects to you. Forward the port on your
  router and, for WSL2, from Windows to WSL2, or run on a small Linux server with a public IP.
  `miner-check` on `127.0.0.1` does not test this: see
  [step 6 of the guide by hand](/docs/mining-by-hand#6-check-that-your-port-is-reachable).
- **`http://` to a remote model.** Plain `http://` is accepted only for loopback
  (`127.0.0.1`); a remote model URL must be `https://`.
- **The same model and prompt as our miners.** You are scored fine but linked into their
  cluster, where you split its share. See the [FAQ](/docs/faq#which-model-should-i-use).
- **Windows.** The bittensor SDK has no Windows wheels; run the miner on Linux, macOS or WSL2.
- **A firewall that lets only the validator in.** The one command asks our site to look at your
  port, and the site has another address than the validator, so it reads your port as closed. Open
  the port to everyone before you register.
- **Chromium missing on a bare server.** `miner-check` renders test documents with Chromium:
  `uv run playwright install chromium`, and on Linux `uv run playwright install-deps chromium`
  (needs root). The miner itself does not need Chromium.

## Still stuck

Open a [GitHub issue](https://github.com/duongnq2798/ledgerline/issues) with:

- your hotkey address (never the mnemonic or the key file);
- the round number, or the full `miner-check` output;
- your OS, and which model provider you use (not the API key).
