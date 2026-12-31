# For judges

Ledgerline is a testnet subnet (**netuid 697**) that turns invoice and receipt images into JSON.
Every score and weight can be recomputed from public files. This page says what to check, what we
measured and what is missing.

<!-- record:start (written by scripts/site_record.py) -->
**The record on 2026-12-29 08:28 UTC:** 919 rounds published (15 to 933) with no gap.
The validator's own self-check recomputed 905 of them (29 to 933): all `MATCH`.
Rounds 15 to 28 ran before the self-check existed.
<!-- record:end -->

## Check it yourself

| Time | What | Where |
|---|---|---|
| 2 min | Short demo video (2:04) | [youtu.be/52I2P5Yg2vo](https://youtu.be/52I2P5Yg2vo) |
| 1 min | Three documents beside what a miner read, with its mistakes marked | [ledgerlinesubnet.com/try](https://ledgerlinesubnet.com/try) |
| 5 min | Set up a miner with one command: `curl -fsSL https://ledgerlinesubnet.com/miner.sh \| bash` (add `-s -- --dry-run` after `bash` to only see the steps) | [Miner guide](https://ledgerlinesubnet.com/docs/mining) |
| 2 min | Correct a real miner's answer and score it by the validator's rules, in your browser | [ledgerlinesubnet.com/be-the-miner](https://ledgerlinesubnet.com/be-the-miner) |
| 2 min | Recompute a live round, no wallet: `uvx --python 3.12 --from "ledgerline[chain] @ git+https://github.com/duongnq2798/ledgerline" ledgerline verify` | [/verify](https://ledgerlinesubnet.com/verify) shows our recorded runs |
| 2 min | The newest round recomputed on GitHub's machines, not ours, several times a day | [workflow runs](https://github.com/duongnq2798/ledgerline/actions/workflows/verify-live.yml) |
| 5 min | Pitch video, with a longer demo (4:42, recorded 2026-12-17) | [youtu.be/90gdTK1DvFQ](https://youtu.be/90gdTK1DvFQ) |
| 10 min | Honest miners against copiers and spam, on your machine | `make install && make e2e` |

## Four results

1. **A miner we do not run out-earned all of ours.** uid 14, on its own host, held 55% to 61% of the
   miner weight for 76 rounds in a row (443 to 518; 25 of them set weights on chain). It has answered nothing correctly since round
   548, and we do not know why. [Record, round by round](evidence/outside-miner/README.md).
2. **On 100 photographs of real receipts our two miners score 0.920 and 0.869**, worse than on
   generated ones (0.970 and 0.975, same fields). The scoring rules were committed before any miner
   was asked. [Method, intervals and limits](evidence/cord/README.md).
3. **That check found a gap in our receipt form, and closing it worked.** Both miners read a printed
   service charge as tax, because the form had no field for it. `receipt.v2` adds one. On 100 more
   real receipts, wrong taxes that included the service charge went from 13 to 0.
   [Before and after](evidence/cord/validation/README.md). It is live since round 898, as
   `v6-service-charge`.
4. **The payout rule changed on chain when copies beat the first one.** The first formula paid each
   exact copy like the original. Since round 42 linked hotkeys share one cluster; round 46 added the
   link on shared rare mistakes.
   [What changed and when](mechanism-deploy.md).

## By criterion

| Criterion | What exists | What is missing |
|---|---|---|
| Market (15%) | Who keys these documents today, what they pay and who else sells to them: [pitch.md](pitch.md). A working gateway and API: [API.md](API.md) | No customer, no pilot and no interview yet. The price ($0.004 a page) is a plan |
| Incentive mechanism (30%) | Exact truth from generated documents, a seed fixed by a hash chain and drand, pay only for skill above an OCR baseline, three links that cluster copies: [mechanism.md](mechanism.md), with each attack and its test. In the simulator an operator with 8 exact-copy hotkeys gets 0.421 of the weight, the same as with 1 (0.735 under the first formula): [results](sim/results.md). The `hard` tier, live since round 535, is far from solved: in rounds 884 to 933 (read 2026-12-29) `vlm` and `vlm-b` average 0.557 and 0.725 on its 103 documents, against 0.932 to 0.985 on the other tiers. An answer that is not valid counts 0; on valid answers alone the `hard` means are 0.736 and 0.740 | Copies of a near-perfect miner escape the links: in the simulator, with 0.2% of fields wrong, 8 hotkeys take 0.841 against 0.575 for 1. Two independent miners that are almost never wrong are linked by mistake. Every scored document is generated; the code for photos with known truth exists, the photos do not |
| Bittensor fit (10%) | Miners compete on accuracy with any model; scores need no human and no model as judge; weights go on chain by commit-reveal | Three outside miners on the subnet: uid 14, failing now, and uids 15 and 16, registered on 2026-12-31. The other 10 queried miners are ours |
| Technical execution (25%) | The record above; about 1,500 Python tests and more than 430 site tests run on every push ([CI](https://github.com/duongnq2798/ledgerline/actions/workflows/ci.yml)); the validator and `verify` run the same scoring code | One validator on one shared server. It knows future seeds and could leak one unseen. "No answer" and latency are its word: recompute cannot check them. Ports 8100 and 8101 are plain HTTP |
| Scalability and sustainability (10%) | A round with 256 simulated miners, one of which never answered, took about 6 minutes on a 4-CPU GitHub machine; rounds are 30 minutes apart. Load test, 2026-12-24: [numbers and limits](evidence/scale/README.md). Measured model cost per document: $0.00093 (Claude Haiku 5.5) and $0.00104 at peak (DeepSeek), on 12 generated documents each, 2026-12-10 ([deploy/README.md](../deploy/README.md) §8). Revenue design and a labelled scenario: [pitch.md](pitch.md) §5 and §6 | The live subnet has 13 queried miners. The load test did not cross the internet or run on our live validator's server. Linking copies took 71% of that round. No revenue. Neither payment rail is built. The scenario is an assumption |
| Go-to-market (10%) | First buyers, channels, prices and the roadmap to mainnet: [pitch.md](pitch.md) §3 to §8, [mainnet-plan.md](mainnet-plan.md) | Every channel is untested |

## Facts

| | |
|---|---|
| Network | Bittensor testnet, netuid 697, Yuma 3, commit-reveal on, tempo 360 |
| Validator | uid 0, `5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV`, also the subnet owner's hotkey |
| Our miners | Two honest: `vlm` (uid 11) and `vlm-b` (uid 12). Four floor miners that should earn nothing: baseline, random, prior, oversize (uids 3 to 6). Four copiers of `vlm`: two exact, one perturbed, one noisy (uids 8, 9, 10, 13) |
| Outside miners | uid 14, `5ERCDMWNsPvRKfmVk8Pk4xkuQ5EXmAynavpbmzHtakJw2Q1u`, on the board since round 277. Uid 15, `5GRdz8ndkwbRZBFhBoqgypxgvPDjQYw4o21biLRaPFV8VdeZ`, and uid 16, `5G4PH9R5PN4FrHLiGL7VBVmBsbFK7gJy9sbm7cF3rqLVn8Vo`, registered on 2026-12-31 |
| A round | About every 30 minutes: 8 documents, 3 types, 4 image tiers. Weights are set every third round; logs are published about 2.5 hours later |
| Live formula | `v6-service-charge` since round 898 (2026-12-28 12:19 UTC, [notice](https://github.com/duongnq2798/ledgerline/issues/39)); `v5-hard-docs` for rounds 535 to 897 |
| Live state | [leaderboard](https://ledgerlinesubnet.com/leaderboard), [rounds](https://ledgerlinesubnet.com/rounds), [raw files](http://77.216.230.5:8100/rounds/index.html) |
| On-chain reads | [metagraph 2026-12-31](evidence/chain/metagraph-697-2026-12-31.txt), [2026-12-29](evidence/chain/metagraph-697-2026-12-29.txt), [2026-12-21](evidence/chain/metagraph-697-2026-12-21.txt), [2026-12-14](evidence/chain/metagraph-697.txt), [hyperparameters](evidence/chain/hyperparameters-697.txt) |
| How it works | [ARCHITECTURE.md](ARCHITECTURE.md) |
