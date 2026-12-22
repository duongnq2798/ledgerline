# Customer discovery kit

The README's judge table states the gap plainly: no paying customer, no design partner and no
recorded customer interview. This kit is how we close the cheapest part of it before the final
submission on 2027-01-19: real conversations with the two beachhead segments in
`docs/pitch.md` §3, written down so a judge can check what was asked and what was said.

Written 2026-12-14. Nothing in it has been used yet; [evidence.md](evidence.md) is the log of
what actually happens.

## Goal

By 2027-01-17:

- **5 interviews**: 3 accounting-service firms or tax agents, 2 forwarders or customs brokers.
- **The deciding number** from each: the share of their monthly pages that have no XML. The
  research names it as the number that decides which document family we lead with
  (`research/GTM_MARKET_CHECK.md` §6).
- **1 firm sending sample pages**, run through the gateway and scored against their own manual
  entry.
- **1 signed, non-binding letter of intent**, if a firm wants it after seeing results.

Fewer is still useful. Three honest interviews that say "this is not a problem for us" are
evidence too, and change the pitch.

## Files

| File | Use |
|---|---|
| [outreach.md](outreach.md) | First messages (Zalo, email, LinkedIn, phone), one follow-up, thank-you |
| [interview-script.md](interview-script.md) | 15-minute script, Vietnamese with English gloss; ends with "what must be true before we say pilot" |
| [notes-template.md](notes-template.md) | One note per call, kept privately in `ops/gtm/notes/` |
| [loi-template.md](loi-template.md) | Non-binding letter of intent, Vietnamese and English |
| [tracker.csv](tracker.csv) | Template for the outreach log. Keep the filled copy in `ops/gtm/tracker.csv` |
| [evidence.md](evidence.md) | Public log: counts, the deciding number, consented summaries, LOIs |

The prospect list (real companies, public business contact pages only) is kept in
`ops/gtm/prospects.csv`, outside the public repository: a list of firms we plan to contact is
not something to publish about them.

## Plan

| When | Do |
|---|---|
| Dec 15–19 | Send the first message to 10 firms per segment (20 in all). Log each send |
| Dec 18–23 | Follow up once where there was no reply. Hold the first calls |
| Dec 24 – Jan 1 | Slow weeks (year end). Run any sample pages received; send results |
| Jan 2–9 | Calls with the rest; ask the firms that saw results about a letter of intent |
| Jan 16–17 | Fill [evidence.md](evidence.md); update the README judge table and `docs/pitch.md` §1, §3 and §9 with what was learned, including results that cut against the pitch |

Year-end and quarter-end are the busiest weeks for accounting firms. Ask for the call early, keep
it to 15 minutes, and offer a time outside their month-end close.

## Rules

- **Consent first.** Ask at the start of each call whether we may take notes and whether the
  firm may be named. Publish at that level and no further.
- **Send the summary back.** After each call, send the firm a 2–3 line summary (outreach.md §6)
  and record any correction. A summary the firm has seen is what we cite.
- **No personal data in the repository.** No personal names, phone numbers, emails, signatures
  or ID numbers in committed files. Job titles are fine.
- **Promise only what exists.** Pages sent today go to hosted models outside Vietnam; the
  trusted lane and the MISA/Fast/ECUS import sheets are plans (interview-script.md, last
  section). Say so before a firm sends anything.
- **Report what we hear, including "no".** If firms say the pain is small, that goes in the
  pitch's risk section, not under the rug.

## Running sample pages

When a firm sends pages:

1. Check they are masked or contain no personal data, as agreed. If not, delete them and ask
   again.
2. Run them through the gateway (`POST /v1/extract`, `docs/gateway.md`), keeping inputs and
   outputs in `ops/gtm/pilots/<firm>/`. The gateway takes 20 calls per API key per day and one
   PDF page per call, so 50 pages take three days on one key or a pilot key with a higher
   limit; ask before changing limits on the VPS.
3. Compare field by field with the firm's own manual entry (they send it, or key a few pages
   with us). Report per field: exact match on amounts, IDs and dates; character error rate on
   text; the same rules the subnet scores with (README, "How it works", step 4).
4. Send the report. Delete pages and results by the date in the letter of intent, or 7 days
   after the report if there is none.
