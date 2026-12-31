# Mine on Ledgerline (testnet netuid 697)

Ledgerline pays miners for turning images of invoices and receipts into JSON. One command sets a
miner up and keeps it running. It scores your miner with the validator's own scorer first, and
asks you before it registers.

## One command

```bash
curl -fsSL https://ledgerlinesubnet.com/miner.sh | bash
```

Run it in a terminal on Linux, macOS or WSL2. On Windows, install WSL2 first (`wsl --install` in
PowerShell) and run it in the Ubuntu window. With a new wallet you paste a model key, press Enter for
the model, choose a wallet password, press Enter for the test pages, type `y` to register, and type
the password once more.

You can [read the script](/miner.sh) first, or
[read it on GitHub](https://github.com/duongnq2798/ledgerline/blob/main/site/public/miner.sh). It is
short: it fetches the code and starts `ledgerline start`, which does the rest.

Ctrl+C stops it at any time. Run the same command again to go on: steps that are done are skipped.
To see the steps without changing anything, add `-s -- --dry-run` after `bash`.

## What you need

1. **A model that reads images.** Paste a key for OpenRouter, Anthropic, OpenAI, Google or any
   OpenAI-compatible API, or use a model on your own machine (Ollama, vLLM). Our hosted miners paid
   about $0.001 for each page, measured on 2026-12-10: about $0.40 a day. The command shows what
   your model costs.
2. **A little test TAO** to register. The price was 0.0005 on 2026-12-29, and the command wants 0.002
   more on the wallet for fees. It shows today's price, your address and the
   [faucet](https://taoswap.org/testnet-faucet) that gives test TAO. If the faucet does not work, the
   hackathon admins hand it out on request in the hackathon Telegram group. Test TAO has no market
   value.
3. **An open port.** The validator connects to you, so TCP port 8091 must be reachable from the
   internet. If another program uses 8091, the command takes the next free port and names it. A small
   Linux server with a public IP is the easy way. At home, forward the port on your router.

## What it does

1. Gets [uv](https://docs.astral.sh/uv/) if you do not have it, and puts the code in `~/ledgerline`.
2. Asks for your model and tests it on one sample page.
3. Uses a wallet you have, or lets `btcli`, Bittensor's own tool, make one in your terminal. A wallet
   has two keys: the coldkey holds the test TAO and has the password, the hotkey signs your miner's
   answers.
4. Scores your miner on 6 sample pages from old rounds with the validator's own scorer, before
   anything goes on chain.
5. Keeps the miner running, as a systemd service where there is one. For a user who is not root it may
   offer one `sudo` command: with it the miner goes on after you log out.
6. Asks our site to look at your port from outside. If it is closed, it says what to open.
7. Shows the price and your balance, and asks if you want to register. After your yes it registers
   you and publishes your address.

## What the screen shows

These are the main lines, with your own values left out:

```text
== 1. The model that reads the pages
   API key (hidden while you paste):
   Testing <model> on one page ...
   It read the page in <time> s and got <share> of it right.
== 2. The wallet
== 3. The settings
== 4. A test round on this machine
   Your mean is <score>. A round pays for what is above our OCR baseline, which averages <baseline>.
== 5. Keep it running
   It runs, and starts again after a crash or a reboot.
== 6. Can the validator reach it?
   Yes: our site reached your miner at <your IP>:8091.
== 7. Register on testnet netuid 697
   Register this hotkey and burn about <price> test TAO? [y/N]:
   Published: the validator now sends pages to <your IP>:8091.
== What happens next
```

The OCR baseline is a plain text reader that we run on the same pages. The price is burned: you do not
get it back. More words are in the [glossary](/docs/glossary).

## What it does not do

- It never sees your secret words or your wallet password. `btcli` asks for them itself.
- It never shows your model key or writes it to a log. The key is in one file, `miner.env`, that
  only you can read, and it is sent only to your model provider.
- It sends nothing to the chain before you type a yes. Enter alone means no.
- It does not register while your port is closed.
- It does not overwrite a `~/ledgerline` folder that is not ours, or files that you changed in it.
- It does not run `sudo` before it shows you the command and you say yes.

The wallet is on the machine that runs the miner. That is fine for one that holds only test TAO. If
yours holds more, keep the coldkey on another machine:
[register there by hand](/docs/mining-by-hand#7-register-and-publish-your-address) with the
`subnets register` line only, copy the hotkey file and `coldkeypub.txt` to the same folders on the
miner's machine, and run the command there. It sees that you are registered, and asks before it
publishes your address.

## Pick your own model

Our own miners run `claude-haiku-5-5` and `deepseek-flash` with the prompt in this repo. The same
model with the same prompt gives the same answers, and miners with the same answers share one
payment. So take another model: the command offers some that take images, with a price for each.

## Read your score

- The next round asks your miner, within about 30 minutes.
- That round is published about 2.5 hours later. Your hotkey then shows on the
  [leaderboard](/leaderboard).
- `doc_acc` says how much of a page you read right, from 0 to 1. `skill` says how far you are above
  our OCR baseline, and it decides your pay. See [Scoring and pay](/docs/scoring).

A score of 0 comes with a reason. [Troubleshooting](/docs/troubleshooting) says what each one means
and what to change.

## Look, update, stop, remove

To see if the miner runs, if its port is open, its uid, its last answers and its last score:

```bash
~/ledgerline/.venv/bin/ledgerline start --status
```

- **An older miner on this machine:** if you started one by hand before, it keeps the port, its old
  model and its old key. On Linux, `--status` says so. Run the one command again: it shows you that process and
  asks before it stops it.
- **Update:** run the one command again. It gets the new code and restarts the miner.
- **Change the model:** `~/ledgerline/.venv/bin/ledgerline start --new-model`
- **Score it on new pages:** `~/ledgerline/.venv/bin/ledgerline start --check` draws 8 pages as a
  round does. It asks before it downloads the browser that draws them, about 100 MB. On a server that
  lacks the browser's system libraries, it uses the sample pages again.

With systemd, type these as a normal user. As root, leave out `--user`; the service file is then
`/etc/systemd/system/ledgerline-miner.service`.

| To | Type |
|---|---|
| Read the log | `journalctl --user -u ledgerline-miner -f` |
| Stop it | `systemctl --user stop ledgerline-miner` |
| Start it again | `systemctl --user start ledgerline-miner` |
| Remove it | `systemctl --user disable --now ledgerline-miner`, then delete `~/ledgerline` and `~/.config/systemd/user/ledgerline-miner.service` |

On macOS, and on WSL2 without systemd, the miner runs in your terminal and stops with it. Run it
inside `tmux` and keep the machine awake. The command prints the right lines for your machine when
it ends. Your wallet stays in `~/.bittensor/wallets`, whatever you delete here.

## The same steps by hand

You can type each step yourself instead: see [Run a miner by hand](/docs/mining-by-hand). To set up a
miner from a script, with no questions, see
[The one command in a script](/docs/mining-by-hand#the-one-command-in-a-script).

- <a id="1-what-a-round-looks-like"></a>[What a round looks like, and how pay works](/docs/mining-by-hand#1-what-a-round-looks-like)
- <a id="2-what-you-need"></a>[What you need, in full](/docs/mining-by-hand#2-what-you-need)
- <a id="3-install"></a>[Install](/docs/mining-by-hand#3-install)
- <a id="4-make-a-wallet"></a>[Make a wallet](/docs/mining-by-hand#4-make-a-wallet)
- <a id="5-configure-start-and-test-the-miner"></a>[Configure, start and test the miner](/docs/mining-by-hand#5-configure-start-and-test-the-miner)
- <a id="6-check-that-your-port-is-reachable"></a>[Check that your port is reachable](/docs/mining-by-hand#6-check-that-your-port-is-reachable)
- <a id="7-register-and-publish-your-address"></a>[Register and publish your address](/docs/mining-by-hand#7-register-and-publish-your-address)
- <a id="8-see-your-scores"></a>[See your scores](/docs/mining-by-hand#8-see-your-scores)
- <a id="9-going-further"></a>[Going further: your own pipeline](/docs/mining-by-hand#9-going-further)
- <a id="known-limits"></a>[Known limits](/docs/mining-by-hand#known-limits)

Questions or problems: open an issue at <https://github.com/duongnq2798/ledgerline/issues> with your
hotkey address and the round number.
