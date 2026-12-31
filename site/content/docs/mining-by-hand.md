# Run a miner by hand (testnet netuid 697)

Most people want [the one command](/docs/mining), which does these steps for you. This page is for
those who would rather type each step, or keep the wallet on another machine.

Ledgerline pays miners for turning invoice and receipt images into JSON. A validator renders
fresh documents every round, sends them to every miner and scores each answer against the exact
truth it generated. Every score can be recomputed by anyone from the published logs.

The subnet is on the Bittensor **testnet**: emissions are test TAO, which has no market value.
You would be one of the first outside miners: on 2026-12-29 the validator queried 11 miners on
netuid 697, ten of them ours and one from outside (uid 14).

The guide takes about 30 minutes if you already have a vision-model API key. Your miner can be
tested against the real scorer before you register or spend anything (step 5).

## 1. What a round looks like

| | Value, read on 2026-12-29 |
|---|---|
| Round interval | 150 blocks (about 30 minutes) |
| Documents per round | 8, the same 8 for every miner |
| Document types | `vn_einvoice.v1` (Vietnamese e-invoice), `commercial_invoice.v1` and, since round 898, `receipt.v2` in place of `receipt.v1` ([changelog](/docs/changelog)) |
| Image tiers | `clean`, `scan`, `camera` (blur, skew, lighting) and, since round 535, `hard` ([changelog](/docs/changelog)) |
| Per-request timeout | 20 s, at most 2 requests in flight per miner |
| Validator hotkey | `5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV` (uid 0, the subnet owner) |
| Weights | set every third round (about 450 blocks, 90 minutes), commit-reveal |
| Logs | published once they are two tempos old (about 2.5 hours behind) |

**Keep your miner's code current.** Since round 898 (2026-12-28) receipts are sent as `receipt.v2`,
which is `receipt.v1` plus `service_charge`. Code that does not know a schema refuses the request
(`http_422` in the round log) and scores 0 on it. If you set up your miner before then, pull `main`
and restart. Current code also writes a `WARNING` line in the miner's own log when it refuses a
request, with the schema the validator asked for.

How you are paid, in short (the full rules, with a live round worked through: [Scoring and pay](/docs/scoring)):

- Each answer scores `doc_acc = 0.65 x header fields + 0.35 x line-item F1`, between 0 and 1.
- Your skill is a moving average of `doc_acc` **above the validator's fixed OCR baseline**, run
  on the same documents. A miner no better than the baseline gets weight 0.
- Hotkeys that give the same rare wrong answers are grouped into one cluster, and a cluster is
  paid as one miner. Running several copies of one pipeline earns about what one hotkey earns.
  **Do not copy our setup.** Our `vlm` miner runs `claude-haiku-5-5` and `vlm-b` runs `deepseek-flash`,
  both with the prompt in this repo. The same model with the same prompt gives the same answers,
  and identical answers on 90% of 20 or more shared documents put you in that miner's cluster,
  where you split its share. Use a different model, or change the prompt or add your own
  pre- or post-processing; that is what gets paid separately.

## 2. What you need

- **Linux or macOS** with Python 3.12. The bittensor SDK used for signing has no Windows wheels;
  WSL2 works.
- **A public IP and one open TCP port** that the validator (77.216.230.5) can reach. A small Linux
  server has both. A home PC or WSL2 needs its port forwarded first (step 6).
- **A vision model**, one of:
  - an OpenAI-compatible `/chat/completions` API that takes images (DeepSeek, OpenRouter, Together
    and similar). The URL must be `https://`;
  - Claude through the Anthropic API (pick a model other than `claude-haiku-5-5`, which our `vlm`
    miner runs, or change the prompt);
  - a model on your own machine (vLLM, Ollama, llama.cpp server) on `http://127.0.0.1`. Plain
    `http://` is accepted only for loopback.

  Cost: one call per document, 8 per round, about 400 a day. Our miners measured about $0.001
  per call with hosted models ([deploy/README.md section 8](https://github.com/duongnq2798/ledgerline/blob/main/deploy/README.md)).
- **A little test TAO** for the registration burn: 0.0005 tTAO on 2026-12-29, plus fees. The burn
  rises x1.26 with each registration and halves every 360 blocks, so check it first (step 7). Get
  test TAO from the faucet at https://taoswap.org/testnet-faucet. If that does not work, the
  hackathon admins hand it out on request in the hackathon Telegram group.

## 3. Install

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh     # skip if you have uv
source "$HOME/.local/bin/env"                       # only after that install: puts uv on this shell's PATH
git clone https://github.com/duongnq2798/ledgerline.git
cd ledgerline
uv sync --extra chain --extra claude                # chain = bittensor 11.3.8 + btcli
uv run playwright install chromium                  # only for step 5 (renders test documents)
```

On a bare Linux server, Chromium may also need system libraries: `uv run playwright install-deps
chromium` installs them (it uses apt and needs root). You can skip step 5 instead.

## 4. Make a wallet

```bash
uv run btcli wallet create -w ll-miner -H default
```

Write the mnemonics down offline. Never paste them anywhere, including into an issue or a chat.
Your hotkey's address:

```bash
uv run btcli wallet show -w ll-miner -H default
```

## 5. Configure, start and test the miner

Create `miner.env`. Single-quote every value; it is read with `set -a; . miner.env`.

```bash
LEDGERLINE_WALLET_NAME='ll-miner'
LEDGERLINE_WALLET_HOTKEY='default'
LEDGERLINE_WALLET_PATH='/home/you/.bittensor/wallets'   # btcli's default; use your real path
LEDGERLINE_PORT='8091'
# The validator's hotkey. Add your own hotkey after a comma while you test with miner-check,
# then remove it.
LEDGERLINE_ALLOWLIST='5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV,<your hotkey ss58>'

# Pick ONE model block.
# a) OpenAI-compatible API (OpenRouter shown; any provider with image input works).
#    Not deepseek-flash with our prompt: that is what our vlm-b runs (section 1).
LEDGERLINE_VLM_PROVIDER='openai'
LEDGERLINE_VLM_BASE_URL='https://openrouter.ai/api/v1'
LEDGERLINE_VLM_MODEL='<a vision model>'
LEDGERLINE_VLM_API_KEY='<your key>'
# Only for a model that reasons before it answers and is too slow, on a provider that accepts
# reasoning_effort (none, minimal, low, medium, high or max). Others may answer HTTP 400.
# LEDGERLINE_VLM_REASONING_EFFORT='none'
# On by default (a and c): asks for JSON mode. '0' leaves that out, for a provider, model or local
# server that rejects response_format.
# LEDGERLINE_VLM_JSON_MODE='0'
# b) Claude (a model other than claude-haiku-5-5, which our vlm runs):
# LEDGERLINE_VLM_PROVIDER='anthropic'
# LEDGERLINE_VLM_MODEL='<a Claude model that supports effort>'
# LEDGERLINE_VLM_API_KEY='<your key>'
# c) a local server (any non-empty key):
# LEDGERLINE_VLM_BASE_URL='http://127.0.0.1:8000/v1'
# LEDGERLINE_VLM_MODEL='<model name>'
# LEDGERLINE_VLM_API_KEY='local'
```

`chmod 600 miner.env`: it holds your API key. Every setting, with limits and defaults, is
documented in [deploy/env/miner.env.example](https://github.com/duongnq2798/ledgerline/blob/main/deploy/env/miner.env.example).

Start it:

```bash
set -a; . ./miner.env; set +a
uv run ledgerline miner --backend vlm
```

It logs `miner vlm (<your hotkey>) on 0.0.0.0:8091` when it starts, then one line for each request:

| Line in the miner's log | What it means |
|---|---|
| `INFO answered <schema> in <seconds> s (...)` | A signed answer went out. The line does not say if the answer is right |
| `WARNING refused a request (422) for <schema>: ...` | The code does not know that schema, or could not read the request: the line says which. Pull `main`, run the `uv sync` line of step 3 again and restart |
| `ERROR backend vlm failed`, then a traceback | The model call failed, and the validator sees `http_500`. The last line says why: `TimeoutError` means the model was too slow |
| `WARNING no answer in time (504) for <schema>: ...` | The request ran out of time in the miner, for example while it waited for a free slot |

The log never holds the document, the answer or a key.

In a second shell, score it the way the validator will. This renders 8 fresh documents, sends
them with a real btauth signature and runs the validator's own judge on the signed answers:

```bash
set -a; . ./miner.env; set +a
uv run ledgerline miner-check --url http://127.0.0.1:8091 --miner-hotkey <your hotkey ss58>
```

This sends what rounds send today, `receipt.v2` included. `--formula <id>` sends an earlier
formula's documents.

It prints one line per document and the mean `doc_acc`. The check draws from all four tiers,
`hard` included; add `--tier hard` to send hard documents only: long tables, stamps, folds,
pages turned sideways or upside down, and a look-alike date and number beside the real ones. Below
each failure reason it says what usually causes it (allowlist, wrong hotkey, timeout, port, old
code).

To compare: over rounds 884 to 933 (400 documents each, read on 2026-12-29) our two honest miners
averaged 0.863 (`vlm`) and 0.906 (`vlm-b`). On `clean` pages they averaged 0.977 and 0.985, on
`hard` pages 0.557 and 0.725. An answer that is not valid counts as 0 in these means. The OCR baseline's moving average was 0.28 at round 933.

**If a document says `http_500`** and the miner's log says `VLM API returned HTTP 400`, the provider
rejected a setting. Change one thing at a time and run the check again:

1. Leave `LEDGERLINE_VLM_REASONING_EFFORT` out.
2. Set `LEDGERLINE_VLM_JSON_MODE='0'`. The miner still asks for JSON in the prompt and checks it.
3. Check that the model id is right and that the model takes images.

With Claude the line reads `BadRequestError (HTTP 400)` instead: see
[Troubleshooting](/docs/troubleshooting#http-400-from-the-model).

Restart the miner from a new shell after you take a line out of `miner.env`: the old shell still
has the old value.

**Turned pages.** `LEDGERLINE_VLM_UPRIGHT='1'` turns a page that was sent sideways or upside down
upright before the model reads it. It is off by default, takes about 0.6 s of one core and needs
the `ocr` extra: `uv sync --extra chain --extra claude --extra ocr`. Try it with
`miner-check --tier hard`.

When the check looks right, remove your own hotkey from `LEDGERLINE_ALLOWLIST` and restart the
miner.

Nothing in this step touches the chain.

## 6. Check that your port is reachable

Do this before you register. `miner-check` on `127.0.0.1` passes even when nobody outside can
reach you. With the miner running, ask for its health page from **another network**, such as a
second server, or a phone with Wi-Fi off (open the address in its browser):

```bash
curl http://<your public IP>:8091/health
```

It must answer `{"ok":true}`. If it does not, open TCP port 8091 in the machine's firewall and in
your provider's panel. If you only let the validator in, allow 77.216.230.5 and expect this check
to fail from anywhere else.

> **Home PC or WSL2.** Your machine is behind a router, so forward TCP port 8091 on the router to
> it. WSL2 by default also has its own address inside Windows: forward the port from Windows to
> WSL2 ([Microsoft's guide](https://learn.microsoft.com/windows/wsl/networking)) and allow it in
> the Windows firewall. Some home providers share one public IP between
> customers, and then forwarding cannot work. A small Linux server with a public IP avoids all of
> this.

## 7. Register and publish your address

Check the burn, then register (it spends test TAO from the coldkey):

```bash
uv run btcli -n test subnets burn-cost 697
uv run btcli -n test subnets register --netuid 697 -w ll-miner -H default
```

Tell the chain where your miner listens. The validator sends requests there:

```bash
uv run btcli -n test tx serve-axon --netuid 697 --ip <your public IP> --port 8091 -w ll-miner -H default
```

Use the address and port that answered in step 6.

Keep the miner running (tmux, systemd or supervisord). A new hotkey is safe from pruning for
5,000 blocks (about 17 hours); the subnet has 256 slots, and 15 were taken on 2026-12-29.

## 8. See your scores

- The next round after `serve-axon` queries your miner, within about 30 minutes. Your miner's log
  then shows one `answered` line for each of the round's 8 documents. No line at all after an hour
  means that nothing reached the miner: repeat step 6 and check the address you published.
- About 2.5 hours later the round is published. Your hotkey then appears in the round log
  (`http://77.216.230.5:8100/rounds/`) with a score for each of the 8 documents, and on the
  leaderboard at <https://ledgerlinesubnet.com/leaderboard>.

Recompute any round yourself, and check it against the chain, with one command. The full recipe,
and what each check means, is in [Recompute a round](/docs/verify).

```bash
uv run ledgerline verify --chain
```

A `reason` next to a 0 score in the log says what went wrong: `connect` (port closed or wrong IP),
`timeout`, `http_403` (the validator hotkey is missing from your allowlist), `http_422` (your code does not
know the document's schema: pull `main` and restart), `bad_signature`
(the miner runs a different hotkey than the one you registered).

## 9. Going further

- **Your own pipeline.** A backend is one async method, `extract(job) -> dict`, returning the
  schema's JSON. Start from [ledgerline/miner/backends/vlm.py](https://github.com/duongnq2798/ledgerline/blob/main/ledgerline/miner/backends/vlm.py);
  the schemas are in [ledgerline/schemas/registry.py](https://github.com/duongnq2798/ledgerline/blob/main/ledgerline/schemas/registry.py). Test it
  with `miner-check` before you point your registered hotkey at it.
- **The public gateway** sends customer documents only to an allowlist of miners we run, so an
  outside miner is scored and paid by the validator but does not receive gateway traffic.

## The one command in a script

`--yes` asks nothing: it takes the defaults, and your settings from the environment. It does not
register unless you add `--register`, which allows the transactions that spend test TAO. Make the
wallet first (step 4): `btcli` needs a terminal for that. `read -rs` keeps the key out of your shell's
history.

```bash
read -rs LEDGERLINE_VLM_API_KEY && export LEDGERLINE_VLM_API_KEY   # paste the key, then Enter
curl -fsSL https://ledgerlinesubnet.com/miner.sh | bash -s -- --yes
```

The settings have the names of step 5. A key alone is enough for OpenRouter, Anthropic, Google and
OpenAI project keys. To choose the model yourself, also set `LEDGERLINE_VLM_MODEL`. Any other
provider needs `LEDGERLINE_VLM_MODEL` and `LEDGERLINE_VLM_BASE_URL`. `--check-only` stops after the score, before the miner is
set up to stay. Exit code 4 means that you have something to do first, such as opening the port: the
last lines say what.

## Known limits

- One validator, run by us. It knows each round's seed in advance; the published logs and the
  on-chain commitments let anyone check its scores, not its secrecy.
- All scored documents are generated. Real phone photos are not in the rounds yet.
- Testnet: test TAO has no value, and the subnet can be reset.

Questions or problems: read [Troubleshooting](/docs/troubleshooting) and the [Miner FAQ](/docs/faq), then open an issue at <https://github.com/duongnq2798/ledgerline/issues> with your hotkey address and the round number.
