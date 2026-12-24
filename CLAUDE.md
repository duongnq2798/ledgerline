# Ledgerline: notes for Claude

A Bittensor subnet (testnet netuid 697) for audited document-to-JSON extraction. This repository
is **public**. Setup, commands and the repository map are in
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md); how a round works is in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Read them before changing code; this file holds
only the rules that are easy to break.

## Language
- Talk to the owner in Vietnamese, in plain words.
- Code, commits, pull requests, issues and docs are in English.

## Picking up work
- On the owner's PC, read the newest `ops/HANDOFF-*.md` first. `ops/` is git-ignored, so a cloud
  session does not have it: say so instead of guessing what it says.
- Handoffs go stale. Check `git log`, CI and the live site before relying on one.
- Several sessions can share one checkout. Check the branch before you edit, and use a worktree
  when another session may be working here.

## Never break these
- **Every published round must keep recomputing to `MATCH`.** A change to scoring or payout ships
  as a new formula id (`ledgerline/score/mechanism.py`, `ledgerline/score/aggregate.py`), never as
  an edit to an existing one.
- A new document schema gets a new families tuple in `ledgerline/gen/round.py`. Never edit
  `FAMILIES`, `FAMILIES_V2` or an existing schema.
- Never regenerate `tests/golden/truth_v*.json` to make a test pass. An intentional generator
  change gets a new file.
- `docs/evidence/` holds verbatim records of live runs. Do not reformat or rewrite them.
- Do not invent numbers. A measured number keeps its date and source, and a plan is called a plan.

## Checks before a push
Python, from the root (`make` is optional; these work on Windows too):

```bash
uv run ruff check .
uv run pytest
```

Site, from `site/`, whenever it changes. **CI does not build or test the site**, so a green CI
says nothing about it:

```bash
npm test && npm run typecheck && npm run contrast && npm run build
```

- Some Python tests compare the site with the Python code (`tests/test_site_*.py`,
  `tests/test_brand.py`), so run both sides when a shared fact changes.
- After a change to scoring, the generator or recompute, also run
  `uv run ledgerline verify --round 135`; it must end in `MATCH`.
- bittensor has no Windows wheels, so chain and signature tests really run only in CI (Linux).
- The owner's PC is often at 100% CPU, and then tests time out for no other reason. Run the site
  tests there with `npx vitest run --maxWorkers=1`, rerun a timed-out test on its own before
  calling it a bug, and take the full Python result from CI.
- Look at a changed page in a browser, at desktop and phone width, before calling it done.

## What needs a yes
Go ahead without asking:
- commit to a branch, push that branch, and fix it until CI is green;
- after a merge to `main` with green CI and the site checks above passing, deploy the site if it
  changed (`npx vercel deploy --prod --yes` from `site/`), then check the changed pages on
  https://ledgerlinesubnet.com.

Ask the owner first, each time:
- merging a pull request, pushing straight to `main`, or a force push;
- anything on the VPS: `scripts/deploy_push.sh`, restarts, env files, and above all changing
  `LEDGERLINE_FORMULA`. Other workloads run there, so touch only `/root/ledgerline`;
- wallets, keys, registration, stake, transfers, and paid model API calls;
- posts, messages, issue replies or forms sent in the owner's name;
- deleting data.

## Privacy
- Never commit anything from `ops/`, or mnemonics, API keys, env files, private messages, or
  personal identifiers. Read the staged diff before every commit.
- Never push a branch that the handoff or memory marks as local only.
- Stage files by name. Untracked folders such as `.claude/`, `.impeccable/` and parts of
  `design/v2/` stay out of git on purpose.
