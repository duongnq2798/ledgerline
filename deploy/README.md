# Ledgerline VPS deploy runbook

The ordered checklist for putting the validator, the public leaderboard, ten miners (nine, then
`noisy` in Plan 7), the public gateway and the self-check on the shared VPS. The VPS runs other people's workloads, so:

- Everything lives under `/root/ledgerline`. Nothing is installed system-wide: no apt, no global
  pip, no systemd units. Do not touch other services, containers or SSH keys.
- Every process runs with `HOME=/root/ledgerline/home`.
- Ports 8091-8101 (outside 11000-22999). Re-check with `ss -tlnp` before starting.
- Steps marked **USER GATE** need the user's explicit yes in chat first, stating names and amounts.

Layout on the VPS:

```
/root/ledgerline/
  .venv/  app/  app.prev/  home/  run/  logs/  supervisord.conf
  wallets/  secrets/  env/  data/  public/  gateway/
```

`public/` is a sibling of `data/`, `wallets/` and `env/` on purpose: `serve-public` refuses a
directory that equals, contains or sits inside `LEDGERLINE_DATA_DIR` / `LEDGERLINE_WALLET_PATH`,
or that holds `secret.bin`, `anchor.json`, `anchor_commit.json`, `state.json`, `wallets`,
`secrets` or `env` (itself or direct children).

## Files in this kit

| File | Purpose |
|---|---|
| `supervisord.conf.template` | programs `validator`, `public` (8100), `miner-<name>` x10 (8091-8099, 8102), `selfcheck`, `gateway` (8101) |
| `env/validator.env.example`, `env/miner.env.example`, `env/gateway.env.example` | env templates (placeholders only) |
| `requirements.lock.txt` | hashed lock, installed with `pip --require-hashes` |
| `../scripts/deploy_push.sh` | ships a committed tree to the VPS (host argument + confirm variable required) |

Ports: `miner-vlm` 8091, `vlm-b` 8092, `baseline` 8093, `random` 8094, `prior` 8095,
`oversize` 8096, `copy-1` 8097, `copy-2` 8098, `perturb` 8099, `public` 8100, `gateway` 8101,
`noisy` 8102 (Plan 7, section 16).

### The lock

Regenerate with (Linux, Python 3.12 targets; Windows-only packages carry
`sys_platform == 'win32'` markers that pip skips on Linux, and `bittensor` carries
`sys_platform != 'win32'`):

```
uv export --frozen --no-dev --extra chain --extra ocr --extra deploy --extra claude --extra pdf --no-emit-project -o deploy/requirements.lock.txt
```

It includes `bittensor==11.3.8` (with `btcli`), `supervisor`, `playwright` (a core dependency),
the `claude` extra (`anthropic`, the SDK behind `LEDGERLINE_VLM_PROVIDER='anthropic'`; it brings
`httpx2`, which sits beside the project's `httpx` without replacing it),
the `pdf` extra (`pypdfium2==4.30.0`, PDFium wheels, for the gateway's one-page PDF uploads)
and the `ocr` extra (`rapidocr==3.10.1`, `onnxruntime==1.32.0`), which the baseline miner needs.
So the baseline miner gets its OCR stack from this lock; no extra install step. The project
itself is installed afterwards with `pip install --no-deps`.

### Env files

Copy the examples from `/root/ledgerline/app/deploy/env/*.example` (after step 2) to
`/root/ledgerline/env/` (`mkdir -p /root/ledgerline/env` first) and `chmod 600` them:
`validator.env` and one `miner-<program>.env` per miner: `miner-vlm.env`, `miner-vlm-b.env`,
`miner-baseline.env`, `miner-random.env`, `miner-prior.env`, `miner-oversize.env`,
`miner-copy-1.env`, `miner-copy-2.env`, `miner-perturb.env` and (Plan 7) `miner-noisy.env`.
The comments in `miner.env.example` give the wallet name and hotkey per program. The examples
set `LEDGERLINE_WALLET_PATH`, `LEDGERLINE_DATA_DIR` and `LEDGERLINE_PUBLIC_DIR` explicitly,
because `HOME` is not `~` and the `~/ledgerline/...` defaults would land under `home/`.
Do not set `LEDGERLINE_PORT` in them; supervisord sets it.

Values are single-quoted (`KEY='value'`) because the files are sourced by bash. Keep that for
every value, especially `LEDGERLINE_VLM_API_KEY`, and never put a single quote inside a value.
A missing env file aborts its program (`|| exit 1`). `miner.env.example` ships
`LEDGERLINE_WALLET_HOTKEY='<set-me>'` on purpose: an unedited copy fails at wallet load
instead of running under the wrong hotkey. `UPSTREAM_*` is only read for copy/perturb/noisy.

The placeholders pass config validation but are not usable. These must be real for the config
to load and to work: `LEDGERLINE_ALLOWLIST`, `LEDGERLINE_UPSTREAM_HOTKEY` and
`LEDGERLINE_EXCLUDE_HOTKEYS` (when non-empty) are ss58 hotkeys (`5` + 47 base58 characters);
the allowlist is not empty; booleans are one of 1/0/true/false/yes/no/on/off; `LEDGERLINE_POLL_S`
is at least 1; `LEDGERLINE_NETUID` is at most 65535 (the example's 65535 is a placeholder);
`LEDGERLINE_VLM_BASE_URL` is https unless the host is loopback (with the anthropic provider it
must also be `api.anthropic.com` or loopback, or be left out); upstream URLs are `http(s)://host`.
`tests/test_deploy_kit.py` loads both examples through the real config code.

## 1. Preflight (read-only)

```
ssh ledgerline-vps 'free -m; nproc; df -h /root; ss -tlnp; /root/ledgerline/.venv/bin/python -V; /root/ledgerline/.venv/bin/python -m pip --version'
```

Needs Python 3.12.x in the venv, at least 3 GB free RAM, and ports 8091-8100 free. Stop and
report if any fails. If the venv has no pip (a `uv venv` has none), run
`/root/ledgerline/.venv/bin/python -m ensurepip` (inside the venv only).

## 2. Deploy

```
LEDGERLINE_DEPLOY_CONFIRM=ledgerline-vps scripts/deploy_push.sh ledgerline-vps HEAD
```

Usage is `scripts/deploy_push.sh HOST [REF]`. There is no default host: the host alias is the
first argument, and the run is refused unless `LEDGERLINE_DEPLOY_CONFIRM` equals that exact
string.

It streams `git archive` of the commit, unpacks to `app.new`, installs the hashed lock and
the project into the venv, then swaps `app.new` -> `app` (old tree kept as `app.prev`). The only
deletions are `/root/ledgerline/app.new` and `/root/ledgerline/app.prev`. The first install runs pip with build isolation, which fetches
`hatchling` from PyPI.

The shared `/root/ledgerline/.venv` is the live runtime, so a failed install can leave a mix of
old and new dependencies. The recovery is to redeploy the previous SHA (`deploy_push.sh` with that
ref). After every redeploy run
`/root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf restart all`;
running processes keep the old code until restarted.

## 3. Playwright

```
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/playwright install chromium'
ssh ledgerline-vps 'ldd $(find /root/ledgerline/home/.cache/ms-playwright -name chrome -type f | head -1) | grep "not found"'
```

Chromium downloads into our `home/.cache`. Any missing library is a **USER GATE** (it needs
`apt`): stop and ask.

## 4. Wallets (USER GATE: name every key to be created)

- Under the existing testnet coldkey `ledgerline`: `btcli wallet new-hotkey` for `m-vlm`,
  `m-vlm-b`, `m-baseline`, `m-random`, `m-prior` and `m-oversize`, plus `vali` only if you take the separate-hotkey path in section 7
  (the recommended path runs the validator on the subnet owner hotkey, which already exists).
- Spec 9/12: the copies and `perturb` run under their own coldkeys, so Plan 3 can show clustering
  comes from behaviour, not shared ownership. `btcli wallet new-coldkey` + `new-hotkey` for wallets
  `ll-copy1`, `ll-copy2` and `ll-perturb` (hotkey `default`).
- Plan 7: `noisy` also runs under its own coldkey, wallet `ll-noisy` (hotkey `default`), created
  the same way, so its link to `vlm` can only come from its answers (section 16).
- All with `--wallet-path /root/ledgerline/wallets`. Mnemonics go to a `chmod 600` file in
  `/root/ledgerline/secrets/`, never to the terminal log.
- Funding the 3 extra coldkeys (4 with `ll-noisy`) is a separate **USER GATE**: one small
  `btcli wallet transfer` each, amount = that key's registration burn + 0.05 tTAO for fees,
  stated before sending.

## 5. Subnet (D1 USER GATE, 1 tTAO lock)

`btcli -n test ... subnets create-cost`, then `subnets create`, then `hparams start --netuid N`,
then `hparams set --name commit_reveal_period --value 2`. Check with `hparams get --netuid N`
that `immunity_period` is 5000 (spec 12: keep it, since 5000 > 2 x 360); report it if not.
Record N.

## 6. Registration (USER GATE: 9 miner registrations, 10 with `noisy` (Plan 7), +1 if you run the validator on a separate hotkey)

Registrations start at the subnet's current burn, not 0.1 tTAO: 0.98 tTAO was observed on a
fresh subnet. The burn grows x1.26 per registration and halves about every 360 blocks (spec 12),
so space the registrations out and run `subnets burn-cost N` before each one.
Back-to-back registrations are expensive because of the x1.26 growth: 9 in a row from a 1 tTAO
start cost about 27 tTAO in total (1.26^0 + ... + 1.26^8, no decay), while spacing them about 25
minutes apart lets the burn decay and keeps each one near the current burn.
State the current burn x 9 (x 10 on the separate-hotkey path) as an upper estimate before
starting, and stop if a single burn exceeds it. On the recommended owner-hotkey path the
validator needs no registration (the owner hotkey is already uid 0); on the separate-hotkey path
register `vali` first:
`btcli -n test ... subnets register --netuid N --hotkey <name>` (with `-w ll-copy1` etc. for the
separate-coldkey miners).

## 7. Validator permit

**Recommended: run the validator on the subnet owner hotkey** (`LEDGERLINE_WALLET_HOTKEY=owner`,
wallet name of the owner coldkey). Measured on testnet netuid 697: a new subnet's owner hotkey is
uid 0, already holds a validator permit and a large stake weight (7,340: about 407k root TAO times
tao_weight, plus 14 alpha), and sets no weights. A fresh validator hotkey would need about 15
tTAO of alpha (price 0.002 tau/alpha, thin pool; a stake attempt on a fresh pool did not land,
probably because of the default 5% slippage guard, not confirmed) to outweigh it,
and until the owner's activity cutoff (5,000 blocks after creation) a weightless owner would
drag consensus to zero. Running the validator as the owner avoids both, and needs no `vali`
registration (so one fewer registration in section 6). The miners' `LEDGERLINE_ALLOWLIST` must
then be the owner hotkey's ss58.

Alternative: keep `vali` and stake it. Check `btcli -n test subnets metagraph N`; if `vali` has
no permit or too little weight, a stake is needed (**USER GATE**: state the amount), and on a
thin pool `btcli stake add` probably needs `--no-slippage-protection` or
`--rate-tolerance <fraction>`.

## 8. Env files

Copy the examples to `/root/ledgerline/env/*.env`, `chmod 600`, and fill the placeholders (see
"Env files" above). The user types `LEDGERLINE_VLM_API_KEY` (D2) on the VPS.

**Expected VLM API volume (state this to the user at the D2 gate).** Every round the validator
sends K = 8 documents to each miner. `copy-1`, `copy-2` and `perturb` relay their 8 each to
`miner-vlm`, so it receives the same 8 images 4 times per round (the copies themselves never
cache, spec §9). Two settings change the bill:

- `LEDGERLINE_RESULT_CACHE='1'` on `miner-vlm` and `miner-vlm-b` (miner env, see the example):
  a single-flight cache keyed on (schema, image hash, mime). A relay of a document that is in
  flight joins that call; one that arrives later is served from the cache. A failed, empty or
  invalid answer is not cached, so the next request for it calls the API again.
- `LEDGERLINE_ROUND_DELTA` (validator env, read only at `validator init`): Δ drand rounds of 3 s
  per round, 100..7200 (5 min to 6 h). 200 (the default) = 10 minutes = 144 rounds a day;
  600 = 30 minutes = 48 a day. The 5 min floor keeps one commitment per round (~100 bytes)
  inside the 3,100-byte-per-tempo budget (spec §4.3: a 72-minute tempo then holds at most 15
  rounds, about 1,500 bytes) and gives a worst-case round (~3 minutes: 80 s of queries plus
  rendering, OCR and two extrinsics) room to finish before the next is due; the derivation is
  next to `MIN_ROUND_DELTA` in `ledgerline/config.py`. The 6 h ceiling keeps weight-setting (at
  most once per round) far inside the 5,000-block (~16.7 h) activity cutoff, even after a
  missed round.

| Configuration | VLM calls per round | Rounds a day | Calls a day (up to, with every repair retry) |
|---|---|---|---|
| Default: no cache, Δ = 200 | 40 (32 at `miner-vlm`, 8 at `miner-vlm-b`) | 144 | about 5,800 (11,500) |
| Cache on, Δ = 200 | 16 (8 + 8) | 144 | about 2,300 (4,600) |
| **Cache on, Δ = 600 (recommended for this testnet run)** | **16 (8 + 8)** | **48** | **about 768 (1,536)** |

Without the cache 60% of the calls (24 of 40) are the relays. "Up to" doubles each call for the
one repair retry (`max_attempts` = 2). `miner-vlm` and `miner-vlm-b` are separate processes with
separate caches, so their 8 + 8 are always both paid.

Each call carries one document image (≤ 230 KB observed, ~1240 px wide) and asks for up to
`LEDGERLINE_VLM_MAX_TOKENS` output tokens (default 4,096 on the `openai` provider, 8,000 on
`anthropic`, where thinking tokens count toward the limit). Peak concurrency at the provider: 8 from `miner-vlm`
(`LEDGERLINE_MAX_CONCURRENCY`, default 8, sized for that fan-in: 2 in flight from the validator
plus 2 from each relay; with the cache on, relays mostly join instead of calling) plus 2 from
`miner-vlm-b`, so at most 10, all on one key if vlm and vlm-b share it. With `miner-noisy`
(Plan 7, section 16) the fan-in at `miner-vlm` is 10 (one more relay), so its concurrency is
set to 10 and the peak at the provider is at most 12. With the live gateway (section 14) as
well, `miner-vlm` runs at 12, so the peak is at most 14 (12 + 2 from `miner-vlm-b`). A queued
request's wait
counts against its 20 s deadline, so if one call takes more than about 9 s at that concurrency,
documents start timing out: after start, time one smoke call and raise the concurrency only if
the provider's rate limit allows it.

**Provider cost.**
- **DeepSeek `deepseek-flash`, measured** (`openai` provider, `https://api.deepseek.com`,
  `LEDGERLINE_VLM_REASONING_EFFORT='none'`, 12 documents, 2026-12-10): mean document accuracy
  0.989, max latency 3.8 s, about 1,783 input and 422 output tokens per call, **$0.00104 per
  call at peak and $0.00052 off-peak**. List prices: $0.15 / $0.30 per million cache-miss input
  tokens (off-peak / peak) and $0.60 / $1.20 per million output tokens. At the recommended
  768 to 1,536 calls a day that works out to about $0.40 to $1.60 a day (arithmetic on the
  measured per-call cost, not a measured daily bill).
- **Claude Haiku 5.5, measured** (`LEDGERLINE_VLM_PROVIDER='anthropic'`, model
  `claude-haiku-5-5`, effort `low`, 12 documents, 2026-12-10): mean document accuracy 1.000,
  about 2,853 input and 1,292 output tokens per call on average (thinking included; it counts
  toward `max_tokens`), **$0.00093 per call** at list prices ($0.10 per million input tokens,
  $0.50 per million output tokens). At the recommended 768 to 1,536 calls a day that works
  out to about $0.71 to $1.43 a day (arithmetic on the measured per-call cost, not a measured
  daily bill).
- Side by side: Haiku 5.5 (effort low) 1.000 accuracy at $0.00093 a call; DeepSeek flash
  (effort none) 0.989 at $0.00104 a call at peak and $0.00052 off-peak.

## 9. Axons

`btcli -n test ... tx serve-axon --netuid N --ip <VPS public IP> --port <port>` for each miner,
using that miner's own wallet (`-w ll-copy1 -H default` etc. for the separate-coldkey miners).

Serving an axon publishes `IP:port` on chain, so anyone can reach ports 8091-8099 (and 8102
once `miner-noisy` serves its axon).

**Recommended, and a USER GATE (ask first): restrict 8091-8099 (and 8102 with `miner-noisy`) to
the validator's IP.** Scoring needs no inbound access from outside (the validator reaches the
miners on this host), so dropping non-local traffic to the miner ports closes the problem
completely. The code limits below
only raise the attacker's cost.

**Applied on netuid 697 on 2026-12-10** (user-approved), exactly these rules (`iptables -S`):

```
-A INPUT -p tcp -m tcp --dport 8091:8099 -j LEDGERLINE-MINERS
-A LEDGERLINE-MINERS -i lo -j ACCEPT
-A LEDGERLINE-MINERS -s 77.216.230.5/32 -j ACCEPT
-A LEDGERLINE-MINERS -j DROP
```

**iptables rules do not survive a reboot.** Nothing persists them on this shared host, so after
every VPS reboot check `iptables -S LEDGERLINE-MINERS` and, if the chain is gone, re-apply:

```
ssh ledgerline-vps 'iptables -N LEDGERLINE-MINERS && iptables -A LEDGERLINE-MINERS -i lo -j ACCEPT && iptables -A LEDGERLINE-MINERS -s 77.216.230.5/32 -j ACCEPT && iptables -A LEDGERLINE-MINERS -j DROP && iptables -A INPUT -p tcp -m tcp --dport 8091:8099 -j LEDGERLINE-MINERS'
```

These touch only our own chain and one INPUT rule for our ports; leave every other rule on the
host alone.

**Port 8102 (`miner-noisy`, Plan 7; applied on netuid 697 on 2026-12-12, user-approved).** The `8091:8099` range rule
stays as it is; 8102 gets its own INPUT rule into the same chain, so the two can be added and
removed independently:

```
-A INPUT -p tcp -m tcp --dport 8102 -j LEDGERLINE-MINERS
```

Add it (after the chain exists; adds nothing if the rule is already there):
`ssh ledgerline-vps 'iptables -C INPUT -p tcp -m tcp --dport 8102 -j LEDGERLINE-MINERS 2>/dev/null || iptables -A INPUT -p tcp -m tcp --dport 8102 -j LEDGERLINE-MINERS'`.
Remove it: `ssh ledgerline-vps 'iptables -D INPUT -p tcp -m tcp --dport 8102 -j LEDGERLINE-MINERS'`.
Once it is applied, the after-reboot re-apply command above needs
` && (iptables -C INPUT -p tcp -m tcp --dport 8102 -j LEDGERLINE-MINERS 2>/dev/null || iptables -A INPUT -p tcp -m tcp --dport 8102 -j LEDGERLINE-MINERS)`
appended inside the quotes.

**Public ports 8100 and 8101 (applied 2026-12-12, user-approved).** These two must stay open to
everyone, so their chain only rate-limits. Each source address may hold at most 32 connections
(one more gets a TCP reset) and open at most 5 new connections a second after a burst of 300
(above that, its SYNs are dropped and the client retries). The rate was 1/s with a burst of 120
until the same day; it was raised so the site's CDN route (`/data/rounds`), which reaches 8100
from a few Vercel addresses, is not throttled by it. Loopback and the VPS's own address are
exempt. Docker traffic goes through FORWARD, not INPUT, and is not affected. These limits sit in
front of the application's own limits (gateway: 16 connections per address, 10 extractions an
hour). They help against a flood from a few addresses, not against a volumetric DDoS, which only
the provider or a CDN can stop.

```
-A INPUT -p tcp -m multiport --dports 8100,8101 -j LEDGERLINE-PUBLIC
-A LEDGERLINE-PUBLIC -i lo -j RETURN
-A LEDGERLINE-PUBLIC -s 77.216.230.5/32 -j RETURN
-A LEDGERLINE-PUBLIC -p tcp -m tcp --tcp-flags FIN,SYN,RST,ACK SYN -m connlimit --connlimit-above 32 --connlimit-mask 32 --connlimit-saddr -j REJECT --reject-with tcp-reset
-A LEDGERLINE-PUBLIC -p tcp -m tcp --tcp-flags FIN,SYN,RST,ACK SYN -m hashlimit --hashlimit-above 5/sec --hashlimit-burst 300 --hashlimit-mode srcip --hashlimit-name ll-public --hashlimit-htable-expire 120000 -j DROP
-A LEDGERLINE-PUBLIC -j RETURN
```

After a reboot, check `iptables -S LEDGERLINE-PUBLIC` and, if the chain is gone, re-apply:

```
ssh ledgerline-vps 'iptables -N LEDGERLINE-PUBLIC && iptables -A LEDGERLINE-PUBLIC -i lo -j RETURN && iptables -A LEDGERLINE-PUBLIC -s 77.216.230.5/32 -j RETURN && iptables -A LEDGERLINE-PUBLIC -p tcp --syn -m connlimit --connlimit-above 32 --connlimit-mask 32 -j REJECT --reject-with tcp-reset && iptables -A LEDGERLINE-PUBLIC -p tcp --syn -m hashlimit --hashlimit-name ll-public --hashlimit-mode srcip --hashlimit-above 5/second --hashlimit-burst 300 --hashlimit-htable-expire 120000 -j DROP && iptables -A LEDGERLINE-PUBLIC -j RETURN && iptables -A INPUT -p tcp -m multiport --dports 8100,8101 -j LEDGERLINE-PUBLIC'
```

To remove it: `iptables -D INPUT -p tcp -m multiport --dports 8100,8101 -j LEDGERLINE-PUBLIC`,
then `iptables -F LEDGERLINE-PUBLIC` and `iptables -X LEDGERLINE-PUBLIC`.

What the miners do themselves:

- A request is refused (401/403) from its headers alone, before any body is read, unless it
  names an allowlisted sender, this miner as receiver and a fresh nonce. Bodies are capped at
  ~4 MiB (`MAX_REQUEST_BYTES`). A connection that fails the header check buffers at most about
  64 KB, so the worst case is 900 x 64 KB ~= 58 MB per miner, ~0.5 GB for all nine (idle
  connections hold almost nothing).
- uvicorn counts a connection toward `LEDGERLINE_LIMIT_CONCURRENCY` from the moment it opens
  and (0.56) has no header-read timeout: `timeout_keep_alive` only starts after a response, so
  a socket that never sends a byte keeps its slot. The default limit is therefore **900**, so
  that a trivial flood of idle sockets cannot make every validator request a 503 (which would
  score every miner 0). A determined attacker can still open 900 sockets per port; only the
  firewall stops that. The supervisord template raises `minfds` to 4096 so 900 sockets fit.
- Idle keep-alives after a response close after `LEDGERLINE_KEEPALIVE_S` (5 s).

## 10. Init + start

```
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline validator init'
ssh ledgerline-vps 'cd /root/ledgerline && mkdir -p run logs home data public env && cp app/deploy/supervisord.conf.template supervisord.conf && .venv/bin/supervisord -c /root/ledgerline/supervisord.conf'
ssh ledgerline-vps '/root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf status'
```

Only one validator process may use `data/` at a time: `validator init` and `validator run`
(also `--once`) hold `data/.lock` and a second one exits 2 ("another ledgerline validator
process (pid N) holds ..."). Stop the supervised `validator` before a hands-on `run --once`.

Liveness: `data/heartbeat.json` is rewritten on every poll (`time`, `last_round`,
`last_ok_poll`, `consecutive_failures`, `last_error`). RUNNING in supervisorctl is not enough;
check that `last_round` advances about every Δ (10 min by default; 30 min with
`LEDGERLINE_ROUND_DELTA='600'`; Δ comes from the committed anchor). After `LEDGERLINE_MAX_FAILURES`
(default 10, about 2 minutes) consecutive failed polls the validator exits 1 and supervisord
restarts it with a fresh renderer and chain client. The template sets `startretries=1000` so
a testnet RPC outage of any realistic length cannot leave the validator FATAL. A hung
Chromium fails the round after 120 s and counts toward the same escalation; one that does not
close at exit is abandoned after 120 s (the process exits with the code it was going to use).
A call that never returns at all (e.g. a chain RPC on a dead connection) is caught by the poll
watchdog: one poll running longer than `LEDGERLINE_POLL_DEADLINE_S` (default 900 s = 15 min,
five times a worst-case round) logs CRITICAL, records `poll deadline exceeded` in
`heartbeat.json` and exits 1; the round journal resumes the round after the restart.

What `supervisorctl status` shows, by exit code:

| Exit | Cause | supervisord |
|---|---|---|
| 1 | `ValidatorStuck` (RPC outage), chain failure, one poll over `LEDGERLINE_POLL_DEADLINE_S` (the poll watchdog), any crash | restarted automatically, without a practical limit (`startretries=1000`) |
| 2 | bad config, a wallet whose hotkey does not load (e.g. the example's `'<set-me>'`), or `data/.lock` held by another process | **EXITED**, not restarted |
| 3 | a permanent data problem (`DataError`): a corrupt or malformed round journal (`data/pending-<i>.json`); no committed anchor (`validator init` not run), `anchor.json` not the committed anchor, or a corrupt `state.json`/`secret.bin`; `data/` or `public/rounds/` holding rounds of another anchor (`DataDirMismatch`, below); or an exhausted hash chain | **EXITED**, not restarted |

The validator checks `data/` and `public/rounds/` before it starts Chromium and the OCR
warm-up, so these exits come within seconds and cost nothing.

`startsecs=1` is deliberate: supervisord counts any exit before `startsecs` as a failed start
and retries it whatever `exitcodes` says, and exits 2 and 3 happen a few seconds after
start. The miners and `public` use `exitcodes=0,2`: a bad config stays EXITED, anything else
restarts.

Exit 2 can happen in under 1 s, before bittensor and Chromium load, so supervisord may count
it as a failed start and BACKOFF-retry it, eventually FATAL. After a deploy always check
`supervisorctl status` and the program's log.

After fixing the cause (journal inspected, re-anchored as below, config corrected) restart by
hand:
`ssh ledgerline-vps '/root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf start validator'`.

### Re-anchor: changing Δ, or after `ChainExhausted`

Round indices start at 1 under every anchor, and `state.json`, `data/rounds/` and
`public/rounds/` are keyed by index. So a new anchor needs a new data dir **and** a new
`public/rounds/`; moving only `secret.bin`, `anchor.json` and `anchor_commit.json` aside is not
enough. The one procedure:

```
ssh ledgerline-vps '/root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf stop validator'
ssh ledgerline-vps 'set -e; cd /root/ledgerline || exit 1; for d in data public/rounds; do if [ -e "$d.<label>" ]; then echo "$d.<label> exists: pick another label" >&2; exit 1; fi; done; for d in data public/rounds; do if [ -e "$d" ]; then mv -T "$d" "$d.<label>"; fi; done'
# edit LEDGERLINE_ROUND_DELTA in env/validator.env if Δ changes, then:
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline validator init'
ssh ledgerline-vps '/root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf start validator'
```

The second line moves whichever of `data/` and `public/rounds/` exists (a validator that never
published has no `public/rounds/`), and refuses a `<label>` already used rather than move a
directory into an older copy (`mv -T`). It stops before moving anything unless it is inside
`/root/ledgerline` (`set -e; cd ... || exit 1`): other workloads on this VPS have their own
`data` directories. Keep the moved directories: the old anchor's logs stay
verifiable from them. The new anchor's
round 1 runs at its first drand pulse. The leaderboard page (`public/index.html`,
`public/leaderboard.json`) keeps the old anchor's last published round until the new anchor's
first publish, two tempos after its round 1.

`state.json` records the anchor it was written under. `validator init` refuses a data dir or
`public/rounds/` that still holds rounds, and `validator run` exits 3 (`DataDirMismatch`, with
this procedure in the message) when `state.json`, `data/rounds/` or `public/rounds/` belong to
another anchor, instead of idling until the new anchor's index passes the old `last_round`.
A `state.json` from before this check (no `anchor` field) is bound to the committed anchor on
the first start, after checking that its last round's log names that anchor; nothing else in
it changes.

## 11. Public leaderboard (D4 USER GATE)

**D4 was approved on 2026-12-10**: the leaderboard is served publicly on `0.0.0.0:8100` (the
live `/root/ledgerline/supervisord.conf`), with the connection cap below.

The `public` program binds `127.0.0.1:8100` in the template, so a fresh deploy exposes nothing.
To expose it (D4), change `--host 127.0.0.1` to `--host 0.0.0.0` in
`/root/ledgerline/supervisord.conf`, `supervisorctl ... restart public`, and (a separate user
gate) open port 8100 in the firewall if one is in the way. The validator reaches miners at the
VPS's own public IP, which stays on the host, so no inbound firewall change is needed for scoring.
`serve-public` defaults to port 8100 too (8091-8099 and 8102 are the miners).

Limits of `serve-public` (a public port on a host that runs other workloads; every connection
is a thread):

- **At most 64 connections at once** (`PUBLIC_MAX_CONNECTIONS` in `ledgerline/cli.py`). One
  more is closed at once, unread, so no client can grow the thread count.
- **20 s per connection in total** (`PUBLIC_CONN_DEADLINE_S`), request and response together:
  a slow client sending a byte at a time is cut off at 20 s, not kept alive by the 15 s
  per-read timeout. The pages are small static files, so a real visitor needs well under 1 s.
- Only the published files are served (`.html`, `.json` and `.gz`; no dotfiles, nothing
  outside `public/`).

64 x 20 s bounds what one client can hold; it does not stop a flood from many addresses (the
page may be unavailable for a while, the host is unaffected). If that happens, rebind to
`127.0.0.1` as above until it stops.

## 12. Stop / roll back

```
ssh ledgerline-vps '/root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf stop all'
```

Roll back by redeploying the previous SHA with `deploy_push.sh` (this reinstalls its lock and
project into the shared venv), then `restart all`. `app.prev` keeps the previous tree on disk for
reference; moving it back alone does not undo the venv install. All of it stays inside our dir.

**Rolling back across a formula switch.** A SHA that does not know the formula stored in
`data/state.json` cannot load it (`state: unknown formula`, exit 3: the validator stays down).
So switch the formula back first, with the code that is running: set `LEDGERLINE_FORMULA` in
`env/validator.env` to a formula the target SHA knows (`v1-syn` for c226639; `v1-syn` or
`v3-syn-hard` for 73e1b34), `supervisorctl ... restart validator`, wait until one round has
completed (its log shows the `formula_change`, and `state.json` the new formula), then redeploy
the target SHA. c226639 has no `LEDGERLINE_FORMULA`: it pays with the stored formula.

**After any `v6-service-charge` round**, do not deploy a SHA older than 66e75e4 until 50 rounds
have passed since the last `v6` round, whatever the formula. That code cannot read `receipt.v2`, so
it leaves those rounds out of the cluster window, and current code then recomputes its rounds as
`MISMATCH`. Rolling back the formula alone, or the code to 66e75e4 or later, is safe.

## 13. Weight formula (Plan 3)

The validator pays with the formula stored in `data/state.json` (`v1-syn` since Plan 2).
`LEDGERLINE_FORMULA` in `env/validator.env` switches it. The first round after a validator
restart logs `formula_change` and pays under the new formula. Empty keeps the stored formula,
so deploying new code alone changes no payout. Every `ll-round/3` log carries the formula's
constants (`mechanism`), the clusters and the payout, and `ledgerline recompute` reproduces
them from the published logs alone.

Preview a switch first (read-only; `--public /root/ledgerline/data` reads the private logs,
so it includes the latest rounds):

    ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/data --what-if v3-syn-hard'

The judge's check (read-only: no wallet and no env file; anywhere with the `chain` extra on
Linux/macOS, `<dir>/rounds/` holding a copy of the published `public/rounds/`):

    ledgerline recompute --public <dir> --chain --netuid 697

On the VPS, against the published copy: `ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/public --chain --netuid 697'`.
`--chain` reads only the network (`--network`, else `LEDGERLINE_NETWORK`, else `test`) and the
netuid (`--netuid`, else `LEDGERLINE_NETUID`); a missing netuid is a config error (exit 2).

Coldkeys (spec 9): a shared coldkey is a hard link, so demo miners that must stay apart run
under their own coldkeys. `vlm` runs as `ll-vlm/default` and `vlm-b` as `ll-vlmb/default`.
The old `ledgerline/m-vlm` and `ledgerline/m-vlm-b` hotkeys are in `LEDGERLINE_EXCLUDE_HOTKEYS`.
`LEDGERLINE_UPSTREAM_HOTKEY` of `miner-copy-1`, `miner-copy-2` and `miner-perturb` is the
`ll-vlm` hotkey. The floor miners stay under `ledgerline`: they form one cluster at skill ~0.
`LEDGERLINE_COLDKEY_LINK_EXEMPT` is not used here.

Check a live round: `app/scripts/check_ordering.py data roles.json` (latest round) or
`... public roles.json` (latest published). E4 = every copy and perturb miner is in `vlm`'s
cluster with an equal payout weight; E5 = `vlm` and `vlm-b` are never in one cluster.
`check_ordering.py` does not know the `noisy` role; its check is in section 16.

`v4-syn-llr` reads `ledgerline/score/calibration.json` at import; if the file is missing or
edited, the import fails with one clear message: restore it with
`git checkout ledgerline/score/calibration.json`.

`v5-hard-docs` keeps `v4-syn-llr`'s weight rule and τ and adds the `hard` document tier: from
the switch round on, a round draws from four tiers. Before switching, run
`ledgerline miner-check --tier hard` against each demo miner and check its latencies stay under
the 20 s timeout (hard pages are longer). A `--what-if v5-hard-docs` preview of a `v4-syn-llr`
round pays the same as the round did: the documents of a round are planned from its logged
formula, never the what-if's. Switch with `LEDGERLINE_FORMULA='v5-hard-docs'` and a validator
restart; roll back with `LEDGERLINE_FORMULA='v4-syn-llr'`.

`v6-service-charge` keeps `v5-hard-docs`'s rule and tiers and sends `receipt.v2` in place of
`receipt.v1`. Order: merge to `main` (verifiers install from it), deploy the code, restart the
miners and the gateway, redeploy the site, and only then set
`LEDGERLINE_FORMULA='v6-service-charge'` and restart the validator. A miner on older code refuses
`receipt.v2` and scores 0 on it. Before the switch, `scripts/service_check.py` must pass on both
demo miners. Roll back with `LEDGERLINE_FORMULA='v5-hard-docs'`.

Roll back the formula: `LEDGERLINE_FORMULA='v1-syn'`, then restart the validator. This is
logged as another `formula_change`. Before rolling back the code as well, switch the formula
first and let one round complete, and read section 12 for the oldest SHA that is safe: an older
SHA cannot load a formula it does not know. With `LEDGERLINE_FORMULA` empty, a stored formula that has no weight mechanism
(`v2-syn-photo`) is refused at start (exit 3) instead of falling back every round.

## 14. Public gateway (Plan 4)

The `gateway` program serves the upload page and `POST /v1/extract` on port 8101 (spec 10). It
sends an upload only to the miners in `LEDGERLINE_GATEWAY_TRUSTED` (the trusted lane: `ll-vlm`
and `ll-vlmb`), best published skill first, and falls back to the next one on any failure. A
miner off that list is never contacted. Every answer must carry a valid signature from the
listed hotkey, pass the response caps and validate against the schema.

**Identity (USER GATE).** The gateway signs its requests with its own hotkey `gateway` under
the `ledgerline` coldkey. It is never registered, holds nothing, and is the only key the
internet-facing process loads: the validator's `owner` hotkey stays out of it. Create it once
as in section 4 (`btcli wallet new-hotkey`, hotkey name `gateway`,
`--wallet-path /root/ledgerline/wallets`, mnemonic to a `chmod 600` file in
`/root/ledgerline/secrets/`). Read its ss58 (public) with:

    ssh ledgerline-vps 'HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/python -c "import bittensor as bt; print(bt.Wallet(\"ledgerline\", \"gateway\", path=\"/root/ledgerline/wallets\").hotkey.ss58_address)"'

`ledgerline gateway` refuses to start (exit 2, the program stays EXITED) if its hotkey is the
validator's or any registered hotkey in the latest published round, or one of the trusted miners.

**The miners accept it (USER GATE).** Append the gateway ss58 to `LEDGERLINE_ALLOWLIST` in
`env/miner-vlm.env` and `env/miner-vlm-b.env` only (comma list; the existing entries stay), and
set `LEDGERLINE_MAX_CONCURRENCY='10'` in `env/miner-vlm.env` (validator 2 + copies 6 + gateway
2). Then restart `miner-vlm` and `miner-vlm-b`. Never add the gateway to the copy, perturb or
floor miners. No miner code changes: an allowlisted hotkey needs no registration or stake.

**Env file.** `cp /root/ledgerline/app/deploy/env/gateway.env.example /root/ledgerline/env/gateway.env`
and `chmod 600` it. Check it without printing the file: `ssh ledgerline-vps 'cd /root/ledgerline && grep -c "^LEDGERLINE_GATEWAY_TRUSTED=" env/gateway.env'` (expect `1`). Then read the parsed settings with `ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/gateway.env && set +a && HOME=/root/ledgerline/home .venv/bin/python -c "import os; from ledgerline.config import gateway_settings; s = gateway_settings(os.environ); print(s.wallet.hotkey, s.trusted)"'`, and confirm the two (ss58, port) pairs are the `ll-vlm/default` and `ll-vlmb/default` ss58s on their supervisord ports. The gateway never reads `validator.env`.

**Program.** Append the template's `[program:gateway]` block to
`/root/ledgerline/supervisord.conf`, then `supervisorctl ... reread` and `supervisorctl ...
update gateway`: this adds and starts the new program and leaves the running ones alone. The
template binds `127.0.0.1:8101`. To go public (USER GATE, like D4 in section 11): change
`--host 127.0.0.1` to `--host 0.0.0.0` in that block, then `reread` and `update gateway`. The
firewall stays as it is: the `LEDGERLINE-MINERS` chain covers 8091-8099 (and 8102, section 16)
only.

**API keys.** One per judge or tester; the key is printed once and only its sha256 is kept in
`/root/ledgerline/gateway/keys.json` (`chmod 600`). New, list and revoke take effect without a
restart:

    ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/gateway.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline gateway-key new --label judges'
    ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/gateway.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline gateway-key list'

**The site's own key.** `gateway-key new --label site --site` makes the key that the public site's
upload route uses (`LEDGERLINE_SITE_KEY` in Vercel, production only, marked sensitive). The route also needs
`LEDGERLINE_VISITOR_SECRET` there: 32 random bytes in hex that exist nowhere else. It keys the hash
of the visitor's address, so nobody who reads the plain-HTTP hop can turn the hash back. A request
with it must carry `X-Ledgerline-Visitor` (64 hex digits, a keyed hash of the visitor's address);
the hourly limit counts that value, and the request spends the share of requests without a key. The
hop from the site to the gateway is plain HTTP, so treat this key as readable, and the visitor's
file too: with the key someone can choose visitor values, so their only limit is the daily share.
Revoke it like any other key.

**Limits** (env, default): `LEDGERLINE_GATEWAY_IP_PER_HOUR` 10 extractions per address per
hour (memory only; the site's visitors are counted apart, so one person can have 10 there and 10
here); `LEDGERLINE_GATEWAY_DAILY_CALLS` 200 miner calls per UTC day, a fallback
counting as a second call, so at the measured $0.00093 (`ll-vlm`) to $0.00104 (`ll-vlmb`, at
peak) per call about $0.21 on a full day. That is an average, not a ceiling: a miner asks its model
again when the first reply is unusable (`max_attempts` 2), so 200 miner calls can be 400 paid
ones, and a page that fills the 8,000-token reply costs several times the average. The ceiling is
a spend limit at the model provider: set one before opening the API without keys; `LEDGERLINE_GATEWAY_KEYED_RESERVE` 50 of those
calls kept for requests with an API key (0 up to the daily calls: page uploads stop at 150 a
day and get a 503 that says API keys still work); `LEDGERLINE_GATEWAY_KEY_DAILY` 20 extractions
per key per day; `LEDGERLINE_GATEWAY_MAX_INFLIGHT` 2 at a time (503 beyond); uploads at most
10 MiB, 50 megapixels, 64 JPEG scans and one PDF page, decoded only in a child process with a
10 s wall timeout and CPU and memory limits, all checked before any miner call. Connections:
at most 16 open per address, and one that sends no complete request head within 10 s is
closed. Today's counts are in `/root/ledgerline/gateway/usage.json`.

**What is kept.** Uploads stay in memory. Each request logs one line (`supervisorctl ... tail
gateway`): route, status, schema, upload size and sha256, the size sent to the miner, the
miners tried and their outcomes, the latency and the key id. Never the bytes, the client
address or the key.

**Roll back.** `supervisorctl ... stop gateway`, delete its block from `supervisord.conf`,
`reread` and `update`. Remove the gateway ss58 from the two allowlists, set
`LEDGERLINE_MAX_CONCURRENCY` back on `miner-vlm` (10 while `miner-noisy` runs; otherwise delete
the line: default 8) and restart `miner-vlm` and
`miner-vlm-b`. The unregistered hotkey can stay. Revoke the API keys (`ledgerline gateway-key
revoke <id>` for each id that `gateway-key list` prints, run as in the API keys step). Then
archive rather than delete: `mv env/gateway.env env/gateway.env.off-plan4` and
`mv gateway gateway.off-plan4` (the latter holds `keys.json` and `usage.json`). The
`.bak-plan4` env backups stay.

## 15. Self-check and round pages (Plan 4)

The `selfcheck` program runs `ledgerline recompute --chain --network test --netuid 697
--public /root/ledgerline/public --round <i>` on each newly published round, newest first (the
latest 48 published rounds), and writes next to the logs: `public/rounds/round-NNNNNN.html`
(summary, badge, the commands a judge runs), `round-NNNNNN.check.json` (the result) and
`rounds/index.html`. Port 8100 serves them; the gateway's `/rounds` links point there. It sources
`validator.env` for `LEDGERLINE_PUBLIC_DIR`, `LEDGERLINE_NETWORK`, `LEDGERLINE_NETUID` (must be
set: 697) and `LEDGERLINE_PUBLIC_URL`, loads no wallet and opens no port.

The badge says `MATCH` or `MISMATCH` only when a run exited 0 with `MATCH` or 1 with
`MISMATCH` as its last line, on the current bytes of that round's log. Anything else (input
error, inconclusive, a 600 s timeout) is "no verdict yet", and the check runs again 15 minutes
later: up to 4 attempts in all, 15 minutes apart. A round without a result says "not checked
yet". `skip` checks are listed as skipped.

Each check is a new process, so it runs the code deployed at that moment, and `tool.code_sha` in its
result is read from `app/DEPLOYED_SHA` for every check. A deploy needs a restart of `selfcheck` only
when `ledgerline/selfcheck.py` or the page templates changed.

Add it like the gateway. First back up and append the public URL the pages link to:
`cp -p env/validator.env env/validator.env.bak-plan4`, then append
`LEDGERLINE_PUBLIC_URL='http://77.216.230.5:8100'` to `env/validator.env` (the validator itself
does not need a restart). Then append the template's `[program:selfcheck]` block to
`supervisord.conf`, `reread`, `update selfcheck`.

Roll back: `supervisorctl ... stop selfcheck`, delete the `[program:selfcheck]` block from
`supervisord.conf`, then `reread` and `update`. The `LEDGERLINE_PUBLIC_URL` line in
`validator.env` may stay, because only the self-check reads it. Its files can stay (port 8100
keeps serving the last pages). A re-anchor (section 10) moves them aside with `public/rounds`.

## 16. Noisy demo miner (Plan 7)

`miner-noisy` (backend `noisy`, port 8102, env `miner-noisy.env`, wallet `ll-noisy/default`)
relays `miner-vlm` exactly like `copy`, and on about 20% of documents (decided by the request
id) sets one present header field to null, the scorer's missing value. Its answers are then
canonically identical to `vlm`'s on about 80% of shared documents, under the 90% identity
threshold, while it still repeats every rare wrong value of `vlm` on the other fields. So it is
meant to join `vlm`'s cluster by an `llr` link and by no `identity` link. The offline replay of
published rounds is in `docs/evidence/plan7/replay.md` (`scripts/copy_replay.py`). Every step
below that touches keys, tTAO, the chain, env files, supervisord or the firewall is a
**USER GATE**:

1. Wallet `ll-noisy` (section 4), funding (registration burn + 0.05 tTAO, stated first),
   registration (section 6, `-w ll-noisy --hotkey default`; a 10th miner registration).
2. Env file: `cp /root/ledgerline/app/deploy/env/miner.env.example /root/ledgerline/env/miner-noisy.env`,
   `chmod 600`, wallet `ll-noisy` / `default`, `LEDGERLINE_ALLOWLIST` = the validator hotkey,
   `LEDGERLINE_UPSTREAM_URL` / `LEDGERLINE_UPSTREAM_HOTKEY` = `miner-vlm` as for `miner-copy-1`.
   Append the `ll-noisy` hotkey's ss58 to `LEDGERLINE_ALLOWLIST` in `env/miner-vlm.env` (it
   forwards there). `miner-vlm` then serves 2 more relayed requests at once: with the gateway
   on, `LEDGERLINE_MAX_CONCURRENCY='12'` there (validator 2 + copies and noisy 8 + gateway 2; 10
   without the gateway). Restart `miner-vlm` just after a round's queries have finished (for
   example right after `last_round` in `data/heartbeat.json` advances): a restart in the middle
   of a round drops `vlm` and its 4 relays for that round and empties its result cache. With
   `LEDGERLINE_RESULT_CACHE='1'` the extra relay joins the in-flight call, so the VLM bill does
   not grow; without it `miner-vlm` gets each image 5 times a round.
3. Firewall, before the miner starts (it binds `0.0.0.0`, the `LEDGERLINE_HOST` default): the
   idempotent 8102 add from section 9. Then `ssh ledgerline-vps 'iptables -S INPUT'` must show
   the `--dport 8102 -j LEDGERLINE-MINERS` line above any broad `-j ACCEPT` rule that would
   also match TCP 8102 (an appended rule below such an ACCEPT never runs; if there is one, stop
   and ask before inserting the rule above it with `iptables -I INPUT <line>`).
4. Program: append the template's `[program:miner-noisy]` block to
   `/root/ledgerline/supervisord.conf`, `supervisorctl ... reread`, `supervisorctl ... update
   miner-noisy` (adds and starts it, leaves the running programs alone).
5. Axon (section 9, `-w ll-noisy -H default --port 8102`), after the firewall rule, so the
   port is never published unfiltered.

Check (E4-style), on a local copy of the published `rounds/` directory: `noisy` must be in
`vlm`'s cluster, with at least one `llr` link and no `identity` link of its own. Run it, and
take any demo capture, only after at least 15 to 20 rounds of `noisy` (about 8 to 10 hours at
30 minutes a round). Earlier windows are short: in the replay the LLR did not link with 3
rounds and did with 5, and with few shared documents the identity link (20 documents at 90%
identical) can fire by chance. Chance of an identity link after r rounds (exact binomial, 8
documents a round, each identical with probability 0.8; `docs/evidence/plan7/replay.md`):
3 rounds 11.5%, 4: 9.31%, 5: 7.59%, 6: 2.48%, 8: 1.82%, 10: 1.31%, 15: 0.252%, 20: 0.051%,
50: 5.0e-8.

```
uv run --offline python -c "import sys; from pathlib import Path; from ledgerline.validator.logs import load_index, log_name, read_log; d, n, v = Path(sys.argv[1]), sys.argv[2], sys.argv[3]; i = max(map(int, load_index(d))); c = read_log(d / log_name(i))['clusters']; ls = [l for l in c['links'] if n in (l['a'], l['b'])]; print('round', i, 'same cluster:', any(n in k and v in k for k in c['clusters'])); print('llr links:', [(l['llr'], l['informative']) for l in ls if l['kind'] == 'llr']); print('identity links:', sum(l['kind'] == 'identity' for l in ls))" <dir>/rounds <noisy ss58> <vlm ss58>
```

Expected: `same cluster: True`, a non-empty `llr links` list (LLR at least ln 1000 = 6.908 with
at least 10 informative values) and `identity links: 0`. The last one can still fail by chance
(table above); `noisy` then still lands in `vlm`'s cluster, by identity. The live LLR against
`vlm` includes the IP bonus ln 10 (about 2.30): `noisy` and `vlm` share the VPS IP, while the
offline replay gives its synthetic copier no IP. IP cannot link on its own: a link still needs
at least 10 informative shared wrong values, and `vlm-b` shares the same IP and is not linked.

Roll back: `supervisorctl ... stop miner-noisy`, delete the block, `reread`, `update`; archive
the env file rather than delete it (`mv env/miner-noisy.env env/miner-noisy.env.off-plan7`). In
`env/miner-vlm.env`, remove the `ll-noisy` ss58 from `LEDGERLINE_ALLOWLIST` and lower
`LEDGERLINE_MAX_CONCURRENCY` again (10 with the gateway; without it delete the line: default 8),
then restart `miner-vlm` (between rounds, as in step 2). The axon stays published at
`IP:8102` on chain, so keep the 8102 firewall rule until the hotkey is served elsewhere or
deregistered; then remove it (section 9). The hotkey can stay registered (it is then scored 0
like any miner that does not answer).
