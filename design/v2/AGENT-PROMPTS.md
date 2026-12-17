# Concept-round agent prompts (design-playbook step 03), relaunched 2026-12-17 after playbook 098fa08

If a concept folder (a, b, c) has no finished `index.html` + `shots/`, relaunch only that one:
Agent tool, `general-purpose`, `run_in_background: true`, using
`E:\1Hackathon2026\design-playbook\templates\agent-prompt.template.md` with the values below.
All three share these lines:

- Product: "Ledgerline", a Bittensor testnet subnet (netuid 697) where miners turn invoice and receipt
  images into JSON and every score can be recomputed from public logs.
- Read: `design\v2\BRIEF.md`; taste-skill SKILL.md at
  `C:\Users\eric\.claude\plugins\cache\taste-skill\taste-skill\2.5.1\skills\taste-skill\SKILL.md`;
  `E:\1Hackathon2026\design-playbook\playbook\07-lessons.md`.
- Windows: `export CHROME_PATH="$LOCALAPPDATA/Google/Chrome/Application/chrome.exe"` before checks/gate.
- Hard rules: no invented customers/stats/testimonials; no price/staking/token talk; never imply
  OTF/Opentensor endorsement; never touch sibling folders or anything outside its own folder; no git,
  no global installs; kill any server it starts.
- Process: PLAN.md first; deal again if a sibling PLAN.md has the same hero id or accent family; gate
  at most 3 fix rounds until GATE: PASS or OPEN; full-page shots at 1440 and 390 in `shots/`
  (the contact-sheet script expects `shots/1440.png` and `shots/390.png`).
- Report: GATE line; deal (palette, type, hero, effect, moments); 5 lines on the page; shot paths;
  open FAILs or waivers.

## A: "The document, and the receipt for its score" (second reader / end user)
- Leads with the person or business that sends a document and what they get back.
- Hero app-frame (live HTML): the Try/gateway screen. A clearly-labelled EXAMPLE invoice, the
  extracted JSON (vendor, date, totals, line items) with per-field status, and a side panel
  "served by uid 12 · skill 0.9742 · scored in round 341 · MATCH" linking to the round.
- Sections: why invoices (each field right or wrong); how the score is earned and checked (seed the
  validator can't pick, public log, self-recompute stamp) as short rules; real evidence table (rounds
  published, recomputed, 0 mismatch, leaderboard rows, outside miner uid 14, rounds 15-28 not checked),
  every row linked; closing CTA: main "Run a miner", secondary "Recompute a round", tertiary
  "Try an invoice"; testnet/unaudited on a limits line near the try action.

## B: "The scoreboard you don't have to trust" (operator: miners and validators)
- Leads with miners deciding whether 697 is worth competing on.
- Hero app-frame: the round 341 leaderboard with the real rows from the brief (5-hotkey operator
  cluster paid once, vlm-b, uid 14 tagged "outside miner", floor miners at 0; skill, valid docs,
  median latency, weight) and a round status strip (round 341, weights set at 339, self-check MATCH),
  glyphs plus text labels.
- Sections: copies share one paycheck (round 132 vs 135: 80.6/19.4 -> 70.9/29.1) and the known limit
  (a copy that adds typos is not linked); how to start (about 30 min, any vision model or API,
  `ledgerline miner-check` before registering, Discord #t・ledgerline・697 for help); evidence table,
  every row linked; CTA main "Run a miner", secondary "Recompute a round"; testnet/unaudited near register.

## C: "Check my math" (builder / verifier)
- Leads with a developer, judge or validator who wants to check the validator.
- May read (read-only) `docs\social\x-launch\terminal-1600x900.html` and `ledgerline\recompute.py`
  for real check names and verdict words; never invent check names.
- Hero app-frame: `ledgerline recompute --chain --network test --netuid 697 --public public --round 135`
  next to its stream of named checks (ok / skip), ending in MATCH; plus a panel of what a round log
  contains (seed inputs, signed answers, field scores, clusters, weights).
- Sections: each rule paired with its exact check or failure (chain_drand / commitment checks; exit 1
  on MISMATCH; cluster link; floor miners at 0); self-check record (313 rounds recomputed, 0 MISMATCH,
  rounds 15-28 not checked; links to /verify and a round page); evidence table, every row linked;
  CTA "Recompute a round" with "Run a miner" next to it; testnet/unaudited on a limits line.

## Added for playbook 098fa08
- Each prompt pastes the last registry rows (Atropyle, Standing) and says: the deal must not repeat
  their accent family, display face, hero id or moment; deal again if it does.
- Agents must not open the playbook's `examples/` folder or `design\v2-old\`.
- Shots are named `shots\1440.png` and `shots\390.png`.
- B also gets: keep section gaps even at 390 (the old round failed on one 479px gap).

## Changed for playbook 7f1c78f
- Concept C now runs Hallmark, not taste-skill: headless (answers from BRIEF.md), genre modern-minimal,
  `--log E:/1Hackathon2026/design-playbook/hallmark/log.json` on every theme.mjs call, skip violet or a
  registry/sibling repeat, `sloplint --render` until clean (max 3 rounds), copy 1440 and 375 renders to
  shots/1440.png and shots/390.png, report the sloplint line instead of GATE. Same direction text.
- The stopped taste-skill C of this round is in design/v2-old/c-taste-round2/.
