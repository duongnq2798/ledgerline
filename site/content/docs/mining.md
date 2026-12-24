# Mine on Ledgerline (testnet netuid 697)

Ledgerline pays miners for turning invoice and receipt images into JSON. A validator renders
fresh documents every round, sends them to every miner and scores each answer against the exact
truth it generated. Every score can be recomputed by anyone from the published logs.

The subnet is on the Bittensor **testnet**: emissions are test TAO, which has no market value.
You would be one of the first outside miners: on 2026-12-17 one outside miner (uid 14) competed on
netuid 697, next to our own ten.

The guide takes about 30 minutes if you already have a vision-model API key. Your miner can be
tested against the real scorer before you register or spend anything (step 5).

## 1. What a round looks like

| | Value, read on 2026-12-14 |
|---|---|
| Round interval | 150 blocks (about 30 minutes) |
| Documents per round | 8, the same 8 for every miner |
| Document types | `vn_einvoice.v1` (Vietnamese e-invoice), `commercial_invoice.v1`, `receipt.v1`; `receipt.v2` once `v6-service-charge` is live ([changelog](/docs/changelog)) |
| Image tiers | `clean`, `scan`, `camera` (blur, skew, lighting) and, since round 535, `hard` ([changelog](/docs/changelog)) |
| Per-request timeout | 20 s, at most 2 requests in flight per miner |
| Validator hotkey | `5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV` (uid 0, the subnet owner) |
| Weights | set every third round (about 450 blocks, 90 minutes), commit-reveal |
| Logs | published once they are two tempos old (about 2.5 hours behind) |

**Keep your miner's code current.** The next formula replaces `receipt.v1` with `receipt.v2`. The
switch is planned for **2026-12-28 at about 12:00 UTC** ([notice](https://github.com/duongnq2798/ledgerline/issues/39)).
Code that does not know a schema refuses the request and scores 0 on it. Pull `main` and restart
before then: the current code answers both.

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
- **A public IP and one open TCP port** that the validator (77.216.230.5) can reach.
- **A vision model**, one of:
  - an OpenAI-compatible `/chat/completions` API that takes images (DeepSeek, OpenRouter, Together
    and similar). The URL must be `https://`;
  - Claude through the Anthropic API (pick a model other than `claude-haiku-5-5`, which our `vlm`
    miner runs, or change the prompt);
  - a model on your own machine (vLLM, Ollama, llama.cpp server) on `http://127.0.0.1`. Plain
    `http://` is accepted only for loopback.

  Cost: one call per document, 8 per round, about 400 a day. Our miners measured about $0.001
  per call with hosted models ([deploy/README.md section 8](https://github.com/duongnq2798/ledgerline/blob/main/deploy/README.md)).
- **A little test TAO** for the registration burn: 0.0005 tTAO on 2026-12-14, plus fees. The burn
  rises x1.26 with each registration and halves every 360 blocks, so check it first (step 6). If
  you cannot get test TAO, the hackathon admins hand it out on request in the hackathon Telegram
  group; the faucet at https://taoswap.org/testnet-faucet also works.

## 3. Install

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh     # skip if you have uv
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
LEDGERLINE_VLM_REASONING_EFFORT='none'
# b) Claude (a model other than claude-haiku-5-5, which our vlm runs):
# LEDGERLINE_VLM_PROVIDER='anthropic'
# LEDGERLINE_VLM_MODEL='<a Claude model>'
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

In a second shell, score it the way the validator will. This renders 8 fresh documents, sends
them with a real btauth signature and runs the validator's own judge on the signed answers:

```bash
set -a; . ./miner.env; set +a
uv run ledgerline miner-check --url http://127.0.0.1:8091 --miner-hotkey <your hotkey ss58>
```

This sends the newest document types, `receipt.v2` included. To send exactly what rounds send
today, add `--formula v5-hard-docs`.

It prints one line per document and the mean `doc_acc`. The check draws from all four tiers,
`hard` included; add `--tier hard` to send hard documents only: long tables, stamps, folds,
pages turned sideways or upside down, and a look-alike date and number beside the real ones. Below each failure reason it says what
usually causes it (allowlist, wrong hotkey, timeout, port, old code). In round 202 our two honest miners scored
1.00 and 0.99 and the OCR baseline 0.27. When the check looks right, remove your own
hotkey from `LEDGERLINE_ALLOWLIST` and restart the miner.

Nothing in this step touches the chain.

## 6. Register and publish your address

Check the burn, then register (it spends test TAO from the coldkey):

```bash
uv run btcli -n test subnets burn-cost 697
uv run btcli -n test subnets register --netuid 697 -w ll-miner -H default
```

Tell the chain where your miner listens. The validator sends requests there:

```bash
uv run btcli -n test tx serve-axon --netuid 697 --ip <your public IP> --port 8091 -w ll-miner -H default
```

Check from another machine that the port answers: `curl http://<your public IP>:8091/health`.

Keep the miner running (tmux, systemd or supervisord). A new hotkey is safe from pruning for
5,000 blocks (about 17 hours); the subnet has 256 slots, and 15 were taken on 2026-12-17.

## 7. See your scores

- The next round after `serve-axon` queries your miner (within about 30 minutes).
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

## 8. Going further

- **Your own pipeline.** A backend is one async method, `extract(job) -> dict`, returning the
  schema's JSON. Start from [ledgerline/miner/backends/vlm.py](https://github.com/duongnq2798/ledgerline/blob/main/ledgerline/miner/backends/vlm.py);
  the schemas are in [ledgerline/schemas/registry.py](https://github.com/duongnq2798/ledgerline/blob/main/ledgerline/schemas/registry.py). Test it
  with `miner-check` before you point your registered hotkey at it.
- **The public gateway** sends customer documents only to an allowlist of miners we run, so an
  outside miner is scored and paid by the validator but does not receive gateway traffic.

## Known limits

- One validator, run by us. It knows each round's seed in advance; the published logs and the
  on-chain commitments let anyone check its scores, not its secrecy.
- All scored documents are generated. Real phone photos are not in the rounds yet.
- Testnet: test TAO has no value, and the subnet can be reset.

Questions or problems: read [Troubleshooting](/docs/troubleshooting) and the [Miner FAQ](/docs/faq), then open an issue at <https://github.com/duongnq2798/ledgerline/issues> with your hotkey address and the round number.
