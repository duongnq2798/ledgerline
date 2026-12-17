# Review scorecard: Ledgerline redesign round (2026-12-17)

Playbook 7f1c78f. A and B ran taste-skill, C ran Hallmark. Sheets: `preview-top.jpg`, `preview-full.jpg`, `preview-390-top.jpg`.

| Criterion | A: the document and its receipt | B: the scoreboard | C: check my math (Hallmark) |
|---|---|---|---|
| Reads as a real company in 10 s | 4: polished, but lime on black reads like many crypto dev sites | 4: calm, credible; the painterly frame is soft for a scoreboard | 5: the most distinct; reads like a serious dev-tool docs site |
| The real product UI is the hero, on real data | 5: Try window with "served by uid 12, 0.9742, round 341, MATCH" | 5: the round 341 leaderboard, cluster "paid once", uid 14 | 5: the real recompute output for round 135 plus the round log sheet |
| The journey is complete | 5: try, field diff, three rules, statement, leaderboard, evidence, mining, close with limits | 4: strong for miners; no try, rules only through copies | 4: rules with checks, self-audit, record, close; mining only as a command in the close |
| The trust tone fits the trade | 4: dark suits miners; the sending business is the lead reader here | 4: dark suits miners and validators | 5: paper and a stamp: an auditor's working sheet, which is exactly the claim |
| Type, palette and spacing feel made for this client | 3: Geist plus lime is a generic dev look | 4: verdigris and Funnel are distinctive | 5: manila, quad-ruled paper, tangerine MATCH stamp, Red Hat; drawn from the trade |
| Differs from registry (Atropyle, Standing) | 5 | 4: clear of the registry, but the same split hero as A | 5: banner hero, light manila, no hold |
| Mobile (390) is as crafted as desktop | 4: the long page (10 screens) | 4 | 4: the terminal wraps cleanly; the log sheet stacks well |
| No visible defects | 3: 4 FAILs open at the in-between widths (820, 768, 1024) | 4: tiny nits (figures 3 px high, footer link wraps) | 4: sloplint clean; no axe run yet |
| Honesty: every number is real or marked | 5: invoice marked "Example · testnet" | 5: model "(stated)" | 5: every value from the brief or the round 135 log |
| **Total** | **38** | **38** | **42** |

Note: A and B both landed on a split hero with a dark ground and an app frame on the right, so they read as one family. C, from the second engine, is the one that looks different. That is the effect the playbook's two-engine change was meant to have.

## Verdict
- **Base: C.** Metaphor: the auditor's working paper. Signature interaction: the run card prints its checks in order and the MATCH stamp presses (with the honest `--chain` off state). It is not a hold.
- **Borrow from A:**
  - the Try window with its "served by" panel, as a section for the second reader (the business sending documents);
  - the field diff (`seller.address` 0.90, "Haeun" read as "Hoeun").
- **Borrow from B:**
  - the round 341 leaderboard window, with the operator cluster "paid once" and uid 14 "outside miner";
  - the 80.6/19.4 to 70.9/29.1 emission-share window;
  - the three "start mining" step cards.
- **Fix before building:**
  - Make "Run a miner" the filled main button, because the brief's main action is Run a miner. C made Recompute the main button for its angle.
  - Run axe at 390, 768 and 1440.
  - Carry over the incumbent's working routes (/verify, /rounds/N, /leaderboard, /try) and the live data feeds.

## Owner's pick (2026-12-17)
Base C, borrow from A and B as listed in the verdict above.
