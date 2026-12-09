# Subnet Integration Matrix: Track 3 (December 2026)

> Researched **2026-12-09**. Companion file: [`BITTENSOR_ECOSYSTEM_MAP.md`](./BITTENSOR_ECOSYSTEM_MAP.md).
> Scoring context: Track 3 gives a bonus for multiple **distinct** subnets: 2 → +3, 3 → +6, 4 → +8, 5+ → +10. Each integration must be functional, demonstrable and meaningful. Several endpoints of one subnet count once (see `COMPETITION_REQUIREMENTS.md` §5).
> Rules followed: unauthenticated GETs only. No sign-ups, keys, payments or paid POSTs. "Latency" is the round-trip time of one unauthenticated GET from Vietnam on 2026-12-09, so treat it as indicative only.

## Classification legend

- **VERIFIED-LIVE:** we hit a public unauthenticated endpoint today, or official docs show current, working, self-serve public access. Where the *call itself* still needs a key, the row says "VERIFIED-LIVE (catalog) + REQUIRES-CREDENTIALS".
- **REQUIRES-CREDENTIALS:** self-serve sign-up or API key (sometimes plus a card, TAO or a prepaid balance).
- **REQUIRES-INFRA:** you must run your own validator or neuron, hold stake, or self-host weights.
- **EXPERIMENTAL:** pilot, waitlist, "coming soon", testnet-labelled, or docs that contradict each other.
- **UNAVAILABLE:** no app-level access found.

---

## A. Subnets with app-level access

### A1. LLM inference / routing / decision models

| SN | Name | Access method | Base URL (from official docs) | Auth | Pricing | Rate limits | Latency / reliability | Classification | Sources |
|---|---|---|---|---|---|---|---|---|---|
| 64 | Chutes | OpenAI-compatible REST; OAuth "Sign in with Chutes" | `https://llm.chutes.ai/v1` (management API: `https://api.chutes.ai`) | Bearer `cpk_…` key. Card (Stripe) or TAO deposit. **No free tier.** | Per token. Example: Inkling-2-Mini-TEE at $0.0241 in / $0.0965 out per 1M tokens. | Not published (429 with backoff) | `/v1/models` returned 200 in 0.59 s with 26 models (18 TEE). Status page at status.chutes.ai. Rank 2 subnet. | VERIFIED-LIVE (catalog) + REQUIRES-CREDENTIALS | [llms.txt](https://chutes.ai/llms.txt), [pricing](https://chutes.ai/pricing), [models](https://llm.chutes.ai/v1/models) |
| 28 | SayGM | OpenAI-compatible; Anthropic and Gemini SDK compatible; gamma + `btauth/1` | `https://api.saygm.com/v1` (Anthropic/Gemini: `https://api.saygm.com`) | Prepaid key. **"Eligible new accounts start with $1 of credit."** Or SN28 gamma signed with a hotkey (no account). | Roughly 48% below list. Example: Claude Sonnet 5.5 at $1.03 in / $5.15 out per 1M tokens. | Not published | `/v1/models` returned 200 in 2.7 s with 66 models. 127 miners and about 31k requests per epoch. | VERIFIED-LIVE (catalog) + REQUIRES-CREDENTIALS (free $1) | [llms.txt](https://saygm.com/llms.txt), [miners](https://saygm.com/miners) |
| 53 | engy | OpenAI and Anthropic compatible | `https://api.engy.ai/v1` | Bearer `sk-engy-`. Prepaid from **$1** by card, USDC, TAO, alpha or gamma. | Example: qwen3.6-35b-a3b at $0.045 in / $0.30 out per 1M tokens. | 429 on capacity or concurrency | `/v1/models` returned 200 in 0.87 s (12 models). /status is up. | VERIFIED-LIVE (catalog) + REQUIRES-CREDENTIALS | [quickstart](https://engy.ai/docs/get-started/quickstart), [limits](https://engy.ai/docs/using-the-api/errors-and-limits) |
| 132 | kitani | OpenAI-compatible; OpenAPI; Python SDK; CLI | `https://api.kitani.ai/v1` | Key. Top-up $5–1,000 via PayPal, TAO or alpha. | Example: qwen4-35b-a3b at $0.04 in / $0.30 out per 1M tokens. | 1,800 req/min per IP | `/v1/models` returned 200 in 0.66 s (59 models). Subnet registered 2026-12-02, so very new. | VERIFIED-LIVE (catalog) + REQUIRES-CREDENTIALS | [llms.txt](https://kitani.ai/llms.txt) |
| 46 | Instant | OpenAI-compatible | `https://router.instantnetwork.ai/v1` | Key from the JS portal | Not published | Not published | `/v1/models` returned 200 in 0.65 s (4 models). On-chain repo is archived; miners earn 0 TAO/day. | VERIFIED-LIVE (catalog) + REQUIRES-CREDENTIALS | [llms-full.txt](https://instantnetwork.ai/llms-full.txt) |
| 70 | Fugal | OpenAI and Anthropic compatible router (`fugal/auto`) | `https://api.fugalai.com/v1` | Google or GitHub login gives **$1 credit, no card**. Card prepay from $5. | Supplier cost plus a fee of at most 5% | Not published | `/v1/models` returned 200 in 1.75 s | VERIFIED-LIVE (catalog) + REQUIRES-CREDENTIALS (free $1) | [fugalai.com](https://www.fugalai.com), [github](https://github.com/fugal-ai/fugal-subnet) |
| 110 | Green Compute | OpenAI-compatible, plus GPU rental | `https://api.green-compute.com/v1` | Account key, or wallet challenge (EIP-4361 or sr25519) with no email. Card, USDC, TAO, alpha or gamma. | Example: Qwen2-VL-7B at $0.20 in / $0.60 out per 1M tokens. RTX 4090 at $0.50/h. | 8 concurrent requests; 120 s timeout | Pricing JSON returned 200 in 1.8 s | VERIFIED-LIVE (pricing) + REQUIRES-CREDENTIALS | [llms.txt](https://www.green-compute.com/llms.txt), [pricing](https://api.green-compute.com/platform/pricing) |
| 103 | Terza | OpenAI-style multi-modal | `https://terza.si/v1` | Key. **$5 minimum** in USDC, USDT or TAO. | Live per-miner quotes | — | `/v1/models` returns 401. "Early access". | REQUIRES-CREDENTIALS | [quickstart](https://terza.si/docs/quickstart/) |
| 34 | Yugos | OpenAI-compatible LLM router | `https://api.yugos.ai/v1` | Key, $10 minimum top-up | — | — | `/v1/models` returns 401 | REQUIRES-CREDENTIALS | [docs](https://www.yugos.ai/docs) |
| 96 | Verathos | "System One" decision API | `https://api.verathos.ai` (`POST /v1/systemone`) | Key (verathos.ai/account/keys); x402 mentioned | $0.015 per 1M input tokens; output free | — | `/v1/models` returned 200 in 1.75 s. requests_1h = 0, i.e. little traffic. | VERIFIED-LIVE (catalog) + REQUIRES-CREDENTIALS | [github](https://github.com/verathos-ai/verathos-decide) |
| 92 | REAX (via decisionmodels.io) | Decision-model API | `https://api.decisionmodels.io/v1` | Key. **Free starter credit for EUR accounts**; top-up from €1. | — | — | `/v1/models` returned 200 in 2.2 s | VERIFIED-LIVE (catalog) + REQUIRES-CREDENTIALS | [reax.co](https://reax.co/) |
| 127 | Zils | Decision-model API | `https://training.zils.ai/decision/v1/...` | Prepaid from $5 | $0.06 per 1M input tokens | — | not probed | REQUIRES-CREDENTIALS | [quickstart](https://docs.zils.ai/getting-started/quickstart) |
| 90 | KubeTEE | OpenAI-compatible, `/v1/messages`, MCP | `https://llm.kubetee.ai/v1` | `sk-` key, issued only after spending **gamma** (minimum 0.1 gamma). No card. | [pricing.json](https://llm.kubetee.ai/gamma/pricing.json) | — | `/health/liveliness` returned 200 | REQUIRES-CREDENTIALS (TAO/gamma) | [llms.txt](https://kubetee.ai/llms.txt) |
| 2 | DaniLabs | REST | `https://api.danilabs.ai/glm/v1/chat/completions` (from site JS, not docs) | Key | Not found | — | Returns 401. Very low traffic. | EXPERIMENTAL | [github](https://github.com/DaniLabsAI/subnet) |
| 4 | Targon | GPU workloads REST, CLI, SDK (**not inference**) | `https://api.targon.com/tha/v3/orgs/{org}/workloads` | Bearer token, paid | Hourly GPU prices | — | **Old `/v1/models` returns 410 Gone** | REQUIRES-CREDENTIALS (compute only) | [docs](https://docs.targon.com/api/workloads) |

### A2. Search / data / research / RAG

| SN | Name | Access method | Base URL | Auth | Pricing | Rate limits | Latency / reliability | Classification | Sources |
|---|---|---|---|---|---|---|---|---|---|
| 22 | Desearch | REST, `desearch-py` / `desearch-js` SDKs, MCP (`https://mcp.desearch.ai/mcp`) | `https://api.desearch.ai` (`/search`, `/web`, `/web/extract`, `/twitter`, Reddit, YouTube…) | `Authorization: <key>` (no "Bearer"); a custom User-Agent is required. **$5 free credit after attaching a card.** | $0.30 per 1k results (about $0.003 per call) | Not published | `openapi.json` returned 200 in 3.2 s (about 15 s in another run). Public task log at `api-22.desearch.ai/v1/tasks`. | VERIFIED-LIVE (OpenAPI) + REQUIRES-CREDENTIALS (card) | [docs](https://www.desearch.ai/docs/guide/introduction/desearch-ai), [pricing](https://desearch.ai/pricing), [llms.txt](https://www.desearch.ai/llms.txt) |
| 13 | Data Universe (Macrocosmos) | Python/JS SDK `macrocosmos` (3.1.0, released 2026-12-08), Connect/REST, MCP, `dv` CLI | `https://constellation.api.cloud.macrocosmos.ai/sn13.v1.Sn13Service/OnDemandData` | Bearer key from app.macrocosmos.ai. Docs conflict: "free tier with $5 of credits" vs. "add a credit card first". | Credits | ≤1,000 posts per OnDemand call | Host responds | REQUIRES-CREDENTIALS | [llms-full.txt](https://docs.macrocosmos.ai/llms-full.txt), [github](https://github.com/macrocosm-os/data-universe) |
| 31 | rec4ll (Recall) | REST plus memory MCP | `https://rec4ll.com/api/db` → `/api/db/:id/store`, `/query`, `/generate`; MCP at `https://rec4ll.com/mcp` | `X-API-Key: rk_live_…`. **Free tier for every account** (sign-in only). | Free tier: 20 DBs, 8M records, 1k embeddings/h, 10k queries/h | As listed | `/api/health` returned 200 in 1.2 s | VERIFIED-LIVE (health) + REQUIRES-CREDENTIALS (free) | [docs](https://rec4ll.com/docs), [validator](https://github.com/rec4ll-main/recall-validator) |
| 67 | Harnyx | Async REST plus MCP | `https://api.harnyx.ai/v1/research/tasks` (POST returns 202, then poll; SSE optional) | Bearer. Human sign-up is **waitlisted**. Agent self-signup (proof-of-work) gives $1, or $4 once claimed with Google/GitHub; credits expire in 30 days. x402 in Base USDC. | **$0.10 per completed task** | — | Public `/v1/research/wsdm/bonuses` returned 200 | EXPERIMENTAL / REQUIRES-CREDENTIALS | [docs](https://harnyx.ai/docs), [skill.md](https://harnyx.ai/skill.md) |
| 32 | ItsAI | REST plus SDK `its-ai` | `https://api.its-ai.org/api/v2/text`, `/api/v2/batch` | `Authorization: APIKey <key>`. API free tier not stated (the web app gives 4k words). | From $7.5 per 100k words | Batch ≤2,000 texts/min | `/api/v2/text` returns 403 without a key | REQUIRES-CREDENTIALS | [docs](https://docs.its-ai.org), [engineers](https://its-ai.org/en/engineers) |
| 118 | Ditto | MCP plus CLI | `https://api.heyditto.ai/mcp` | Bearer key or OAuth. **Free plan, no card.** | Free; Plus is $19/month | — | Returns 401 without a key | REQUIRES-CREDENTIALS (free) | [llms.txt](https://heyditto.ai/llms.txt) |
| 71 | Leadpoet | REST plus MCP | `https://leadpoet.com/api/v1` | Bearer. AI calls are blocked on the free plan. | **$500/month** | — | `openapi.json` returned 200 | REQUIRES-CREDENTIALS (expensive) | [docs](https://leadpoet.com/docs), [pricing](https://leadpoet.com/pricing) |
| 33 | ReadyAI | Static datasets | GitHub `afterpartyai/llms_txt_store` plus HF | None | Free | — | Datasets are public; API "coming soon" | VERIFIED-LIVE (data dumps only) | [docs](https://readyai.ai/docs) |
| 19 | blockmachine | JSON-RPC (Bittensor substrate, ETH, BNB and 7 more chains) | `https://rpc.blockmachine.io` (also wss), `https://rpc-eth.blockmachine.io` | **None for the free tier** (60 RU/min per IP). Archive access needs a key. Plans $9–25/month. | 1 RU per method | 60 RU/min free | Free JSON-RPC calls returned valid results; `/performance` dashboard | **VERIFIED-LIVE (keyless)** | [bittensor-rpc](https://blockmachine.io/bittensor-rpc), [incentive](https://blockmachine.io/incentive-mechanism) |

### A3. Media / voice / video

| SN | Name | Access method | Base URL | Auth | Pricing | Rate limits | Latency / reliability | Classification | Sources |
|---|---|---|---|---|---|---|---|---|---|
| 117 | EveryFrame | Async REST (`/render/models`, `/render/quote`, `POST /render`, `GET /render/:id`), MCP | `https://api.everyframe.studio/v1` | Bearer `ef_live_…`. **Card top-up from $5**, or TAO, alpha, crypto. | Public: flux-3.1 at $0.022 per image; Seedance 2.0 Mini 480p 4 s at $0.094 | 40 renders and 60 uploads per 15 min | `/v1/render/models` returned 200 in 2.3 s (44 models with prices) | VERIFIED-LIVE (catalog) + REQUIRES-CREDENTIALS | [docs](https://platform.everyframe.studio/docs), [how it works](https://docs.everyframe.studio/mining/how-it-works/) |
| 85 | Vidaio | Async REST (OpenAPI, signed callbacks, idempotency), MCP | `https://api.vidaio.io` | `X-API-Key` or Bearer. **10 free credits after email verification.** Bundles from $5 (200 credits). | 40 credits per $1. 2x upscale $0.25/min; 4x $0.625/min; compression $0.083/min; transcription $0.125/min. | 3 task starts plus 30 other requests per minute; clips ≤200 s | `/health` returned 200 in 1.1 s | VERIFIED-LIVE (health) + REQUIRES-CREDENTIALS (free trial) | [build with API](https://platform.vidaio.io/articles/build-with-the-api), [api docs](https://api.vidaio.io/docs) |
| 126 | Attelier | Async REST (models → quotes → requests → content), CLI, MCP | `https://inference.attelier.ai` | Bearer `atai_`. Card, TAO or SN126 gamma. | Quote per request | Read 120/min, quote 30/min, write 10/min | `/health` ok; status page at attelier.ai/status. Miners earn 0 TAO/day. | REQUIRES-CREDENTIALS | [docs](https://docs.attelier.ai) |
| 84 | Soren | OpenAI-shaped `/audio/speech`, `/music`, `/chat/completions` (audio in) | `https://sorenlabs.io/v1` | Bearer `sk_soren_…`. **TAO top-up only**; no card, no free tier. | Speech $0.02–0.04 per 1k characters; music $0.30 per request (2 tracks) | 120 req/min plus a daily cap | `/api/catalog` returned 200 in 1.5 s | VERIFIED-LIVE (catalog) + REQUIRES-CREDENTIALS (TAO) | [docs](https://sorenlabs.io/docs), [catalog](https://sorenlabs.io/api/catalog) |
| 42 | CADmind | REST (`POST /api/jobs`) | `https://platform.cadmind.ai/api` | Bearer `cmk_…`. **API credits are not on sale** (`usd_per_credit: null`). | — | 60 req/min per key; jobs up to 240 min | Engines endpoint is live | UNAVAILABLE (API) / web app only | [dev docs](https://platform.cadmind.ai/api/developers/docs) |
| 17 | 404—GEN | Self-host the winning model on RunPod (vLLM) | — | Your own GPU account; the HF weights are gated | About $1.99/h of GPU | — | Web app offline | REQUIRES-INFRA | [recipe](https://github.com/404-Repo/404-game-recipe/blob/main/404.md) |

### A4. Prediction / forecasting / time series

| SN | Name | Access method | Base URL | Auth | Pricing | Rate limits | Latency / reliability | Classification | Sources |
|---|---|---|---|---|---|---|---|---|---|
| 6 | Numinous | REST plus OpenAPI | `https://api.numinouslabs.io/api/...`. Keyless reads include `/api/health`, `/api/v3/dkg/board`, rounds, calls, `graph/companies` and miner forecasts. | **No key needed for public reads.** `/api/v1/forecasters/predictions` needs `X-API-Key`, and how to get one is not documented. | Free (public reads) | Not published | `/api/health` returned 200 in 1.1 s; other reads took 0.6–1.5 s | **VERIFIED-LIVE (keyless)** | [api docs](https://api.numinouslabs.io/api/docs), [github](https://github.com/numinouslabs/numinous) |
| 18 | Zeus | REST ("BOREAS Edge API": `/v1/forecast/point`, `/v1/forecast/area`) | `https://api.zeussubnet.com`; `https://free-api.zeussubnet.com` for `free_` keys | `X-API-Key`. **Free Research tier** with a verified email. | $0 Research; $99/month Standard | Research: 5 calls/min | `/v1/health` returned 200 in 0.94 s. HF archive dataset updated daily (7-day delay). | VERIFIED-LIVE (health) + REQUIRES-CREDENTIALS (free) | [docs](https://docs.zeussubnet.com/docs/introduction), [pricing](https://www.zeussubnet.com/pricing) |
| 91 | cascade (Ephemeris) | REST, MCP, CLI | `https://ephemeris.cascade.industries/api/v1` | Bearer `pc_live_…`. **2,000 free credits.** | $0.001 per series per 64 steps; $0.005 for the ensemble | 10/min, burst 20 | `/pricing` returned 200 in 1.2 s. **The served models are third-party** (Chronos, TimesFM…), not the subnet's own king model. | VERIFIED-LIVE (pricing) + REQUIRES-CREDENTIALS (free), with a weak subnet link | [docs](https://ephemeris.cascade.industries/docs) |
| 50 | Synth | REST, WebSocket, MCP | `https://api.synthdata.co` | `Authorization: Apikey KEY` | **$49/month minimum** (100 credits); $199 Pro | 10 req/s | Public validator endpoints work, but the leaderboard was last updated 2026-11-27 (stale) | REQUIRES-CREDENTIALS (paid) | [getting started](https://docs.synthdata.co/getting-started), [pricing](https://docs.synthdata.co/getting-started/credits-and-pricing.md) |
| 30 | Endure | REST | `https://api.testnet.endure.network/risk/v1/subnets` | None | Free | — | `/health` returned 200 in 2.2 s (v0.1.4). One validator; testnet-labelled host. | VERIFIED-LIVE but EXPERIMENTAL | [github](https://github.com/Endure-Network/endure-subnet) |
| 123 | MANTIS | Wallet-signed POST after winning an auction | `https://mantis123.com/api/v1/signal` | Win an hourly USDC auction on Arbitrum (minimum 10 USDC) | Auction | — | Returns 403 without a signature | REQUIRES-CREDENTIALS (crypto) | [marketplace](https://mantis123.com/marketplace/) |
| 8 | Vanta | Prop-firm trading API (HMAC) | app.vantatrading.io | Purchased prop account | — | 120 reads/min | No public signal feed; request.taoshi.io returns 404 | REQUIRES-CREDENTIALS / REQUIRES-INFRA | [docs](https://app.vantatrading.io/docs) |

### A5. Compute / storage / bandwidth

| SN | Name | Access method | Base URL | Auth | Pricing | Rate limits | Latency / reliability | Classification | Sources |
|---|---|---|---|---|---|---|---|---|---|
| 75 | Hippius | **S3-compatible** (boto3, aws-cli, rclone, presigned URLs) plus account REST | `https://s3.hippius.com` (region `decentralized`, path-style); `https://api.hippius.com/api` | `hip_` S3 keys. Top-up: card ($10 minimum), USDC ($5), TAO ($20), gamma. Drive has a free 10 GB plan. | $6/TB-month pay-as-you-go | — | `/api/s3/plans/` returned 200 in 0.84 s; status page reports operational | VERIFIED-LIVE (catalog) + REQUIRES-CREDENTIALS | [llms.txt](https://docs.hippius.com/llms.txt), [s3 llms.txt](https://raw.githubusercontent.com/thenervelab/hippius-s3/staging/llms.txt) |
| 51 | lium.io | REST (OpenAPI), CLI/SDK `pip install lium.io`, MCP | `https://lium.io/api` | `X-API-Key` (`lium signup`). Card, stablecoins, TAO or alpha; a balance of about 15 minutes of the pod price. | RTX 4090 about $0.30/h; H100 about $1.39–1.99/h | Public nodes feed: 60/min | `pricing.json` returned 200 in 0.63 s (fresh, `stale:false`). Rank 1. | VERIFIED-LIVE (pricing) + REQUIRES-CREDENTIALS | [llms-full.txt](https://docs.lium.io/llms-full.txt) |
| 94 | Cathedral | REST plus `ctcli` | `https://cathedral.computer/v1` | Device-login key or gamma | **$0.01/h** for 2 vCPU / 4 GiB | 2 live sandboxes | Gamma pricing endpoint shows `available:true`. README says access is "by request". | EXPERIMENTAL / REQUIRES-CREDENTIALS | [llms.txt](https://cathedral.computer/llms.txt) |
| 56 | Gradients | REST plus `gradientsio` SDK | `https://api.gradients.io` | Free account (username only) → key. **TAO deposit** to fund. | $10–25/h of training | — | `/health` returned 200 in 0.88 s | VERIFIED-LIVE (health) + REQUIRES-CREDENTIALS (TAO) | [api docs](https://api.gradients.io/docs), [pypi](https://pypi.org/project/gradientsio) |
| 105 | Beam | SDKs (Python, TS, Go, Rust), CLI | `https://beamcore.b1m.ai` | `b1m_` key; $10 minimum card pack | $0.10 per transfer + $0.01/GB | — | `/health` returned 200 | REQUIRES-CREDENTIALS | [docs](https://docs.b1m.ai/llms.txt) |
| 106 | Nodexo | REST plus x402 | `https://nodexo.ai/api` | `vc_` key or x402 USDC | RTX 4090 $0.31/h | — | `/inventory` returned 200; repo stale | REQUIRES-CREDENTIALS | [docs](https://nodexo.ai/docs) |
| 11 | TrajectoryRL | CLI, SDK, HTTP, MCP (TDX sandboxes) | trajrl.com | Prepaid | Per second | — | — | REQUIRES-CREDENTIALS | [trajrl.com](https://trajrl.com) |
| 25 | UR | MCP | `https://mcp.bringyour.com` | OAuth, free account | Free plan; x402 beyond its limits | — | — | REQUIRES-CREDENTIALS (free) | [agents.md](https://ur.io/agents.md) |

### A6. UNAVAILABLE or EXPERIMENTAL for app integration

These have no app-callable access today.

| Status | Subnets |
|---|---|
| UNAVAILABLE | SN1 Apex (now optimisation competitions); SN44 Score (no subnet API); SN20 Witness; SN41 Almanac (web only); SN45 AlphaRidge; SN15 ORO; SN26 Pocket; SN114 bitts; SN121 sundae_bar; SN133 signet (ASL demo only); SN101 Tag101 (planned); SN111 Claims; SN104 TAOstatus; SN68 NOVA; SN55 NIOME; SN116 Carbon; SN93 Bitcast; SN98 NeverPlayAlone; SN54 Yanez (enterprise); SN69 Herald; SN72 coldev; SN74 Gittensor; SN95 Actual; SN120 Affine; SN29 hotfloat; the robotics subnets (58, 80, 112, 124, 131); SN128 ByteLeap (site down); SN135 Layer 1; SN36 Weir (web console only); SN130 Atlas (web only) |
| EXPERIMENTAL | SN113 Elo ("coming soon"); SN78 Sentinel (pilots only); SN100 Cortex; SN87 Provenonce (testnet 582); SN10 Pareton (site disabled); SN24 ms.computer (CLI not distributed); SN27 Komms; SN73 Elenost; SN115 MoirAI; SN81 Reliquary (approval-gated batch API) |

See `BITTENSOR_ECOSYSTEM_MAP.md` for the source link on each of these.

---

## B. Calling subnets directly through the Bittensor SDK (no operator API)

**Short answer: not realistic for a solo dev in 2 weeks. Use operator APIs, or the new gamma path in section C.**

1. **The dendrite path no longer exists.** Bittensor SDK v11 (current PyPI release 11.3.8, 2026-12-03) removed `bt.Axon`, `bt.Dendrite`, `bt.Synapse`, `bt.StreamingSynapse` and `bt.SubnetsAPI`. Validators now reach miners over plain HTTP, signing each request with `bt.http_auth.sign(...)` (wire format `btauth/1`). Miners verify with `bt.http_auth.verify(...)` and apply their own "metagraph caller policy (registered / validator permit / min stake)".
   - Sources: [migration guide](https://www.bittensor.com/llms.mdx/docs/migration/content.md), [signed requests](https://www.bittensor.com/llms.mdx/docs/guides/signed-requests/content.md).
2. **The docs say external apps can only query miners through a validator hotkey:** "external applications can only query miners through a validator's registered hotkey … on some subnets miners ignore weak validators entirely" ([Validating guide](https://www.bittensor.com/llms.mdx/docs/guides/validating/content.md)).
3. **What a permit takes:**
   - Register a hotkey on the subnet with `burned-register`. Today's burn ranges from 0.0005 TAO (e.g. SN64, SN22, SN53) to about 1 TAO (SN18, SN19, SN75, SN84), per TaoMarketCap.
   - Land in the top-K by stake weight. K = `max_allowed_validators`, which is 64 on most subnets today and 128 on SN1.
   - Clear the chain-wide `StakeThreshold`, about 1,000 TAO-equivalent on mainnet.
   - Stake weight is alpha on that subnet plus TAO × `TaoWeight` (0.18).
   - Per the docs, serious validating "typically needs five figures of TAO-equivalent stake (\~20k+)".
   - On top of that, you must speak each subnet's own miner protocol, which is undocumented for outsiders and differs per subnet.
4. **What the SDK *is* useful for without stake:** chain reads. These include metagraph, subnet hyperparameters, alpha prices, identities and published services, through `bt.Subtensor()` or any RPC (blockmachine SN19 offers a free one). They are good for dashboards, e.g. combining Endure risk tiers with on-chain alpha data. Chain reads alone are not a "subnet commodity" integration, though.
5. **Testnet** (`bt.Subtensor("test")`) is where Track 1 teams deploy. A Track 3 app could additionally call a hackathon peer's testnet subnet, but that is not mainnet commodity access.

## C. The Bittensor-native payment path: gamma + on-chain services (optional differentiator)

- **What it is.** In 2026, a subnet validator or owner can publish a **service document** on chain (`set-service`). The document points to an OpenAPI or MCP spec, pricing, and accepted payments (`gamma` with `btauth/1`, and/or `x402`).
- **How it works.** Customers mint the subnet's **gamma** (USD-denominated credit, at least 0.1 gamma) by burning that subnet's alpha bought with TAO: `btcli gamma mint --netuid N --hotkey H --amount-tao X`. They then sign each HTTP request with that hotkey. Discovery is `btcli query services --netuid N`, or `client.subnets.services(netuid=N)` in Python.
  - Sources: [Gamma](https://www.bittensor.com/llms.mdx/docs/guides/gamma/content.md), [Subnet services](https://www.bittensor.com/llms.mdx/docs/guides/services/content.md).
- **Who accepts it** (documented on their sites): SayGM SN28, engy SN53, Green Compute SN110, KubeTEE SN90 (gamma only), Hippius SN75, Lium SN51, Cathedral SN94, Attelier SN126.
- **Why it matters for Track 3.** Paying subnets in their own gamma (instead of a Stripe card) makes the integration visibly Bittensor-native, which supports the "effective use of subnets" and "competitive advantage" criteria.
- **Cost.** It needs a few TAO, roughly $150 per TAO at today's ~$149 price.
- **Not verified.** We did not mint gamma or run `btcli query services`: no wallet, no SDK install. Verify with a funded hotkey before relying on it.

---

## D. Best candidates for a multi-subnet product (solo dev, ≤2 weeks, free or cheap)

Selection criteria:
1. A documented, self-serve API that a public GET showed is live today.
2. Free or ≤$10 entry.
3. The commodity is genuinely produced or served by that subnet's miners, so it holds up to "meaningful integration" scrutiny.
4. Each subnet adds a distinct capability, so no two are redundant.

| # | Subnet | Role in the product | Access | Entry cost | Why it's safe |
|---|---|---|---|---|---|
| 1 | **SN64 Chutes**, or **SN28 SayGM** as the free alternative | LLM brain: synthesis, agent reasoning, summaries | OpenAI SDK with `base_url` swapped | Chutes: card top-up (a few $). SayGM: **$1 free** credit. | Largest live catalog. One-line swap. Chutes serves open models on miner GPUs (more "Bittensor-native" than SayGM's resold Claude/GPT). |
| 2 | **SN22 Desearch** | Live web, X, Reddit and YouTube search; grounding and citations | REST or `desearch-py` | $5 free credit after adding a card; about $0.003 per call | Mature SDK, OpenAPI and MCP |
| 3 | **SN6 Numinous** | Forward-looking probabilities: company/geopolitical relationship forecasts | Keyless REST | **$0** | Verified live with no key; miner forecasts are public |
| 4 | **SN18 Zeus** | Weather/climate forecasts at any lat/long, up to 15 days | REST, free key | **$0** (email) | Free tier documented; health verified |
| 5 | **SN31 rec4ll** | Memory: vector DB, embeddings, rerank, RAG over everything the app collects | REST or MCP | **$0** (free tier) | Health verified; generous free limits |
| 6 | **SN85 Vidaio** or **SN117 EveryFrame** | Media output: upscale or compress video (Vidaio), or generate image/video briefings (EveryFrame) | Async REST | Vidaio: 10 free credits. EveryFrame: $5 card. | Both have public catalogs or health endpoints. Vidaio's upscaling is the subnet's own miner commodity. |
| 7 | **SN75 Hippius** | Storage of generated reports and media, via presigned URLs to share | Standard S3 client | $10 card minimum; $6/TB-month | Drop-in S3, so near-zero integration risk |
| 8 | **SN13 Data Universe** (alternative to or complement of #2) | Bulk social datasets: X/Reddit sentiment time series | `macrocosmos` SDK | $5 credits (a card may be required) | Official SDK, released yesterday |

**Zero-card variant (all free today):** Numinous (keyless) + Zeus (free key) + rec4ll (free) + SayGM ($1 credit) or Fugal ($1 credit) + Vidaio (10 credits) + blockmachine (keyless RPC). That is **6 distinct subnets at $0**, enough for the full +10 bonus.
- Cascade Ephemeris (2,000 free credits) and Harnyx (agent self-signup credit) are possible extras, but each has a "meaningfulness" caveat. Cascade's served models are third-party. Harnyx is waitlisted for humans.

**How they complement each other.** An example product is a "Risk & Opportunity Radar" that answers questions like "How will X affect my business or location next month?":
1. **Desearch** and/or **Data Universe** pull fresh web and social evidence.
2. **Numinous** supplies crowd-of-agents probability forecasts on company and geopolitical relationships.
3. **Zeus** adds physical-world risk (weather) for the user's locations.
4. **rec4ll** stores and retrieves everything as the user's long-term memory/RAG.
5. **Chutes/SayGM** reasons over it and writes a cited brief.
6. **EveryFrame** or **Vidaio** turns the brief into a short video or visual.
7. **Hippius** stores and shares the artifacts.

Each subnet does a job the others cannot, which is what the bonus rule asks for.

### Risks and mitigations

- **Fragility.** Several subnets changed purpose in the last 6 months (Targon, Apex, Yugos, Numinous, Verathos, 404-GEN). Pin each integration behind an adapter, run a daily health check (the URLs below), and keep a fallback subnet per capability:
  - LLM: Chutes → engy → kitani
  - Search: Desearch → Data Universe
  - Media: EveryFrame → Vidaio
- **"Meaningful integration" optics.** SayGM, Instant, Soren, EveryFrame and Attelier route to centralized upstream models through TEE-sealed miner keys. Prefer Chutes, engy or kitani (open models on miner GPUs) for the LLM slot, and state in the README what each subnet's miners actually produce.
- **Payments.** Soren, KubeTEE and Gradients need TAO. Budget about 1 TAO if you want the gamma/`btauth` demo.
- **Stale data.** Synth's public validator data was 12 days old. Endure runs on one validator. Don't make them core.

### Health-check commands (unauthenticated GETs, all returned HTTP 200 on 2026-12-09)

```bash
curl -s https://llm.chutes.ai/v1/models                 # SN64
curl -s https://api.saygm.com/v1/models                  # SN28
curl -s https://api.engy.ai/v1/models                    # SN53
curl -s https://api.kitani.ai/v1/models                  # SN132
curl -s https://api.fugalai.com/v1/models                # SN70
curl -s https://api.desearch.ai/openapi.json             # SN22
curl -s https://api.numinouslabs.io/api/health           # SN6
curl -s https://api.zeussubnet.com/v1/health             # SN18
curl -s https://rec4ll.com/api/health                    # SN31
curl -s https://api.vidaio.io/health                     # SN85
curl -s https://api.everyframe.studio/v1/render/models   # SN117
curl -s https://sorenlabs.io/api/catalog                 # SN84
curl -s https://api.hippius.com/api/s3/plans/            # SN75
curl -s https://lium.io/pricing.json                     # SN51
curl -s https://api.gradients.io/health                  # SN56
curl -s https://ephemeris.cascade.industries/api/v1/pricing  # SN91
curl -s https://api.testnet.endure.network/health        # SN30
# SN4 Targon legacy inference, for contrast: returns HTTP 410 Gone
curl -s -o /dev/null -w "%{http_code}\n" https://api.targon.com/v1/models
```
