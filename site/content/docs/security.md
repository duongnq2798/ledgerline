# Security

## Official places

Ledgerline is only at these addresses. Anything else using the name is not us.

| What | Where |
|---|---|
| Site and docs | `ledgerlinesubnet.com` |
| The miner's set-up script | `https://ledgerlinesubnet.com/miner.sh`, the same file as [site/public/miner.sh](https://github.com/duongnq2798/ledgerline/blob/main/site/public/miner.sh) |
| Round files mirror | `ledgerline-subnet.vercel.app/data` |
| Code | `github.com/duongnq2798/ledgerline` |
| Validator logs and gateway | `77.216.230.5`, ports 8100 (logs) and 8101 (gateway) |
| Subnet | Bittensor testnet, netuid 697. Validator hotkey `5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV` |
| Contact | [GitHub issues](https://github.com/duongnq2798/ledgerline/issues) and X [@duongngdev](https://x.com/duongngdev). Our testnet channel on the Bittensor Discord was removed in December 2026; anyone there who claims to speak for Ledgerline does not |

## Never share

Nobody from Ledgerline will ever ask for these, in a message, an issue, a form or a call:

- your **mnemonic** (seed phrase), for a coldkey or a hotkey;
- your **coldkey or hotkey files**, or their passwords;
- your **model API key**;
- a payment or a "registration fee" sent to anyone. Registration is a burn on chain, done by you
  with `btcli`.

To get help, share your hotkey **address** (the `5…` string), a round number and your logs.
Nothing else is needed.

## Run your miner safely

- **Keep the coldkey off the miner's server.** The miner signs with its hotkey only. Register
  from a machine you trust, then copy only the hotkey file and the public `coldkeypub.txt` to
  the server. [The one command](/docs/mining) makes the wallet on the miner's machine when you have
  none there: that is fine for a wallet that holds only test TAO.
- **Lock down the env file.** `chmod 600 miner.env`: it holds your model API key.
- **Allowlist only the validator.** `LEDGERLINE_ALLOWLIST` should hold the validator's hotkey.
  Remove your own hotkey after testing with `miner-check`.
- **Open one port.** The miner needs one TCP port reachable from the validator at
  77.216.230.5, nothing else.
- **Run what you read.** The miner is open source; install it from the GitHub repository above,
  not from a copy someone sends you.

## What the subnet protects, and what it does not

- Every validator request is signed by the validator's hotkey and bound to the receiving
  miner, a nonce, the path and the body (`btauth/1`). A request relayed to another miner is
  refused.
- Every answer must be signed by the queried miner's hotkey. Answers are size- and
  depth-capped before they are parsed.
- The round logs are published and can be recomputed by anyone ([Recompute a round](/docs/verify)).
- **Not protected:** the single validator knows each round's seed in advance and could leak
  it. Its logs show what it scored, not what it kept to itself. See
  [Attacks and limits](/docs/mechanism), row 15.
- The log server and the gateway use plain HTTP on testnet. Do not send anything private to the
  gateway ([Gateway API](/docs/gateway#privacy)).

## Report a vulnerability

Please do not post exploit details in a public issue. Open a
[GitHub issue](https://github.com/duongnq2798/ledgerline/issues) that says you have a security
report, without the details, and we will reply with a private way to send it.
