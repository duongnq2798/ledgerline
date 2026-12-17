# X long post: "294 out of 294" (follow-up to the 2026-12-15 launch thread)

Numbers read 2026-12-16: rounds 15-322 published (308), 294 rounds recomputed MATCH (29-322), 0 MISMATCH.
8 documents per round, so 2,464 documents. First commit 2026-12-09.
Image: `receipt-1600x900.png`. `**bold**` and `_italic_` mark X Premium formatting in the composer.
@opentensor is tagged once, as the hackathon host. No price, staking or token talk.

Style notes, from reading Paul Graham (Write Simply; Do Things that Don't Scale; How to Get Startup
Ideas), Morgan Housel (The Psychology of Money), Julian Shapiro (Writing Well), Sam Altman (How To Be
Successful), Pieter Levels (How I build my MVPs) and Stripe's payments API history:
- Plain first person, one idea per sentence, written for readers whose first language isn't English.
- Open on a common belief, then turn it.
- Bold short labels, each with one concrete example.
- Every big number gets a human-scale meaning; the uncomfortable number comes first, not hidden.
- Admit what isn't done. End on a way to check the claim, not a slogan.

- Follow-up, not a repeat: the launch thread (x.com/duongngdev/status/2132694987142041825) already covered
  the seed and drand, exact truth, the copier test and the recompute recipe. This post links to it for
  mechanics and adds only what is new: the numbers since, why invoices, what zero means and doesn't,
  the week's timeline, the 14 unchecked rounds, and what isn't done.

---

**294 out of 294.**

Yesterday I posted the first thread about Ledgerline, my subnet on Bittensor testnet (netuid 697), built for the @opentensor 2026 Bittensor Global Hackathon. It said 223 checked rounds, 223 matches.

A day later it's 294 out of 294. Still no mismatch.

That number isn't the interesting part. Here's what it means, what it doesn't, and what's still missing.

**Why invoices.**

The task is boring on purpose. A miner gets a photo of an invoice or a receipt and sends back JSON: vendor, date, totals, line items.

Boring is the point. Every company has a pile of these, and each answer is right or wrong. A total of 1,240.50 is never "mostly correct". So the score can be exact, and an exact score can be checked.

**What zero means.**

After every round, the validator publishes its full log. Then it ignores its own numbers and recomputes the round from the public files, the way a stranger would. If anything comes out different, it prints MISMATCH.

Zero doesn't mean the miners are good. _It means the scoreboard is honest._

Anyone can take any round, rerun it on a laptop, and get the same weights. If you ever get a different number, I'm wrong, and you can show everyone exactly where.

**One week, solo.**

Dec 9: empty repo.
Dec 10: first round on testnet.
Dec 14: a channel for miners in the Bittensor Discord.
Dec 15: submitted to the hackathon, first thread.
Dec 16: 308 rounds, 2,464 documents, each with an exact answer.

**The 14 I didn't check.**

308 rounds ran, 294 were recomputed. The other 14 are rounds 15 to 28. They ran before the checker existed. I'd rather say that than round it up.

**What isn't done.**

All 10 miners on 697 today are mine. A scoreboard only gets interesting when someone else is on it.

Every document so far is synthetic, and nobody pays for this yet. Real phone photos come next.

**So here's the ask.**

If you run models, come break it. Setup takes about 30 minutes, no GPU if you use an API model, and ledgerline miner-check scores your miner locally with the validator's own judge before you spend anything.

If you don't mine, pick any round and check my math.

Site: https://ledgerlinesubnet.com
Check a round: https://ledgerlinesubnet.com/verify
Demo (5 min): https://youtu.be/Be1WdSiw2XY
How it works (yesterday's thread): https://x.com/duongngdev/status/2132694987142041825

Testnet only.
