# Ledgerline: GTM market reality check

> Compiled 2026-12-09. Builds on `DOC_AI_RESEARCH.md` §4–§5 (global IDP sizing and API prices are not repeated here) and `MECHANISM_THREAT_MODEL.md` §11.
> **Tags:**
> - **CONFIRMED**: read at the linked source.
> - **SNIPPET**: seen only in a search-engine snippet or summary.
> - **INFERRED**: my reasoning; verify before quoting.
>
> Currency: 26,000 VND ≈ 1 USD.

---

## 0. Verdict: what the current GTM story gets wrong

| # | Current claim (§11 / pitch) | Problem | Change |
|---|---|---|---|
| 1 | "~8B VN e-invoices/yr" is the market | Every one of those invoices already **is** structured XML. Buyers pull it from the tax portal, or from MISA meInvoice and Bizzi, which sync with it. Nobody pays to OCR a document whose XML they can download (§1) | Use the 8B figure as a **ground-truth source** (free, signed XML for every rendered PDF), **not** as the addressable market |
| 2 | Headline benchmark is $0.01/page (AWS/Azure/Google) | In VN, local incumbents sell invoice capture at **250–1,000 VND ($0.01–0.04) per invoice**, bundled with legality checks (§2). Ledgerline is not cheap against that; it is only cheap against Veryfi, Affinda and Nanonets | Compare against VN prices, and sell on **measured accuracy, confidence and a self-serve API**, not on price alone |
| 3 | "No one does this on Bittensor" (implicit) | **Tatsu ran a Document Understanding subnet on SN84 in 2025 and archived it.** "DocuNet" pitched a near-identical invoice-JSON subnet in the 2025–26 Bittensor Ideathon (§5) | Address this head-on in the pitch, and state why Ledgerline survives where Tatsu didn't: a paying API, a fixed schema, and scored calibration |
| 4 | Customer documents go to miners | Bank statements and ID images are **sensitive personal data** under Decree 356/2025 Art. 4. A subnet operator that sells processing is **excluded from the SME exemption** (Art. 41). Sending documents to permissionless miners abroad counts as a cross-border transfer (Art. 17) (§4) | Run a **two-lane architecture**: an open lane gets synthetic or redacted documents only; a trusted lane serves production (§4.3) |
| 5 | Lead families: VN VAT e-invoice, retail receipt, EN commercial invoice | The VAT e-invoice has the weakest real demand. The under-served families are the **non-XML** ones | Lead with: (a) **cross-border trade docs** (foreign commercial invoice, packing list, B/L) and (b) **non-XML expense evidence** (receipts, foreign SaaS/vendor invoices). Make (c) **bank statements (sao kê)** the V1 family, trusted lane only. Keep the VN e-invoice as the *benchmark* family |

---

## 1. Does XML make OCR redundant for VN e-invoices?

**Short answer: mostly yes for domestic B2B purchase invoices. No for everything around them.**

### 1.1 Evidence that XML capture is already solved

| Fact | Tag | Source |
|---|---|---|
| A buyer logged in to hoadondientu.gdt.gov.vn can look up purchase invoices ("Tra cứu hóa đơn mua vào") and export Excel or XML in bulk | SNIPPET | [thuvienphapluat guide](https://thuvienphapluat.vn/ma-so-thue/phap-luat-thue/cach-tra-cuu-hoa-don-dau-vao-tren-tong-cuc-thue-chi-tiet-nhat-682296-192294.html) |
| MISA meInvoice "Xử lý hóa đơn đầu vào" connects to the GDT account and auto-syncs input invoices. Its feature page does not mention OCR | CONFIRMED (via sub-agent) | [meinvoice.vn/xu-ly-hoa-don-dau-vao](https://meinvoice.vn/xu-ly-hoa-don-dau-vao/) |
| Third-party tools (e.g. NiBot) sync daily from the GDT portal and export original XML, PDF and Excel in bulk | SNIPPET | [NiBot manual](https://phanmemnangdong.com/wp-content/uploads/2023/06/Sach-huong-dan-Nibot-2023.pdf) |
| MISA states the PDF has no legal value; the XML is the legal record | SNIPPET | [meinvoice: hóa đơn điện tử file XML](https://www.meinvoice.vn/tin-tuc/9169/hoa-don-dien-tu-file-xml/) |
| Bizzi Bot reads input invoices (OCR plus legality check) for 250–1,000 VND per invoice | SNIPPET (price not found on a fetched page) | [bizzi.vn](https://bizzi.vn/en/electronic-invoice-software/) |

### 1.2 Residual gaps inside the e-invoice system (small)

| Gap | Tag | Source |
|---|---|---|
| **Non-coded invoices reported via summary table (bảng tổng hợp)**: petrol, electricity, telecoms and other B2C sectors. The tax authority holds no per-invoice XML, so the software cannot auto-download it. MISA tells users to fetch the PDF or XML from the seller, or ignore the warning | SNIPPET | [MISA help](https://helpact.misa.vn/?p=70963) |
| Sync failures or missing invoices, with users re-syncing by hand | CONFIRMED | [MISA FAQ](https://helpact.misa.vn/kb/mot-so-cau-hoi-thuong-gap-ve-tinh-nang-xu-ly-hoa-don-dau-vao-tren-phan-he-mua-hang/) |

INFERRED: these gaps are real but narrow, and MISA and Bizzi will close them inside their own products. **Do not build a business on OCR of VN VAT invoices.**

### 1.3 VN document families that still need image/PDF extraction

| Family | Why there is no XML | Demand signal | Volume/buyer | Tag |
|---|---|---|---|---|
| **Foreign supplier invoices** (SaaS, ads, imported goods, services) | Issued outside the VN e-invoice system as PDF | Every importer and every SME that buys foreign SaaS. Needed for FCT/VAT and cost records | Large but diffuse | INFERRED |
| **Commercial invoice, packing list, B/L, C/O** (import/export) | Foreign counterparties issue PDFs. VNACCS declarations are electronic, but data is keyed in from these PDFs | VN has **>45,000 logistics firms, >5,000 international forwarders**. Customs officers still attach paper forms via the HYS function | High per-shipment page count; clear workflow (pre-fill the declaration) | SNIPPET: [The Investor](https://theinvestor.vn/logistics-set-to-become-super-sector-in-vietnam-association-chairman-d17787.html), [VietnamPlus](https://en.vietnamplus.vn/vietnam-hosts-2025-fiata-world-congress-highlighting-green-resilient-logistics-post330044.vnp), [CV 6110/TCHQ-GSQL](https://thuvienphapluat.vn/cong-van/Xuat-nhap-khau/Cong-van-6110-TCHQ-GSQL-2023-thuc-hien-thu-tuc-hai-quan-hang-hoa-chuyen-phat-nhanh-588256.aspx); workflow claim INFERRED |
| **Bank statements (sao kê)** | Customers export PDF statements. Bank Open API (Circular 64/2024, effective 1 Mar 2025) exists, but third-party access is still early | No VN vendor publishes sao kê extraction. A lender notes that an invoice does not prove payment; a statement does. Fineksi is running a statement-underwriting PoC with Shinhan VN | High willingness to pay (lenders), but sensitive data and a long sales cycle | SNIPPET: [vcci](https://vcci.com.vn/news/du-lieu-thanh-toan-mo-duong-cho-vay-theo-dong-tien), [vietnamfinance](https://vietnamfinance.vn/nhung-thu-nghiem-cong-nghe-dinh-hinh-tuong-lai-dich-vu-ngan-hang-d135817.html), [Circular 64](https://english.luatvietnam.vn/tai-chinh/circular-64-2024-tt-nhnn-deployment-of-open-application-programming-interfaces-in-the-banking-sector-387124-d1.html) |
| **Retail receipts, phiếu thu/chi, bảng kê thu mua, travel/meal slips** (expense evidence) | Paper or photo; sellers below the e-invoice threshold | Bizzi built its Expense product because collecting travel and meal documents is still manual | Medium | SNIPPET: [Vietcetera](https://vietcetera.com/vn/chuyen-doi-so-trong-bo-phan-ke-toan-cai-kho-lo-cai-khon) |
| **Household-business (hộ kinh doanh) records** | Lump-sum tax (thuế khoán) is abolished from **1 Jan 2026** (Res. 198). Households now self-declare and must keep records of revenue, costs and goods. **E-invoices are mandatory only at ≥1B VND/yr revenue.** The tax threshold is 500M VND/yr. MoF expects **~2.3M households (~90%) to owe no tax** | Real but **low willingness to pay**. Most households fall below the thresholds, and those above them buy from e-invoiced suppliers | Many units, tiny ARPU | CONFIRMED: [VOH](https://voh.com.vn/kinh-te/tu-112026-chinh-thuc-bo-thue-khoan-chuyen-sang-ke-khai-thue-642709.html); ARPU INFERRED |
| ID / CCCD / business registration | Paper and image | Commodity eKYC at ~800–1,000 VND per request (VNPT, FPT), owned by telcos | Don't compete | CONFIRMED (sub-agent): [VNPT eKYC price](https://ekyc.vnpt.vn/en/price-12) |
| Contracts, delivery notes (biên bản giao nhận) | Paper | Weak, no structured target | Skip for MVP | INFERRED |

**Conclusion for families:**
- **MVP:** (1) VN e-invoice, **as the benchmark family**, because the PDF/XML pairs give exact ground truth; (2) **EN/ZH commercial invoice plus packing list**; (3) **receipt / expense slip**.
- **V1:** sao kê, trusted lane only.
- **Drop** ID documents and household-business records as revenue lines.

---

## 2. VN/SEA competitors and prices (detail from sub-agent; tags as reported)

| Competitor | Product | Published price | ≈ USD/unit | Families | VN | Tag |
|---|---|---|---|---|---|---|
| VNPT | eKYC (OCR + face) | 9.6M VND for 12k requests … 80M for 100k (12-month packs) | $0.031/request | ID docs | Native | CONFIRMED [ekyc.vnpt.vn](https://ekyc.vnpt.vn/en/price-12) |
| VNPT | SmartReader | Request packs; price not seen (site returned 503) | — | Pre-trained doc library | Native | SNIPPET [smartreader.vnpt.vn](https://smartreader.vnpt.vn/en) |
| FPT.AI | Reader / OCR Platform | Driving licence 1,000 (VND assumed) per request below 10k/month; others by contact | ~$0.038 | ID, licence, finance templates, custom OCR | VN + EN | CONFIRMED [docs.fpt.ai](http://docs.fpt.ai/docs/en/vision/documentation/license-recognition-pricing/); "up to 98%" claim is SNIPPET |
| Viettel AI | OCR / IDP | Not public | — | 50+ types | Native | SNIPPET [viettelai.vn](https://viettelai.vn/en/tin-tuc/cong-nghe-nhan-dang-ky-tu-quang-hoc-ocr-la-gi) |
| Zalo (VNG) | eKYC OCR | Not public | — | ID | Native | SNIPPET [mini.zalo.me](https://mini.zalo.me/documents/ekyc/apis/ocrResult) |
| Bizzi | Bizzi Bot (input invoices) | 250–1,000 VND per invoice | $0.010–0.038 | VN VAT invoices, PO/GR matching, expense | Native | SNIPPET [bizzi.vn](https://bizzi.vn/en/electronic-invoice-software/) |
| MISA | meInvoice input-invoice processing | 3M VND/yr for 5k invoices; 5M VND/yr for 10k (public-sector quote, 2024) | $0.019–0.023 | E-invoice XML sync, risk checks; **no OCR mentioned** | Native | CONFIRMED feature page; price SNIPPET [meinvoice.vn](https://meinvoice.vn/xu-ly-hoa-don-dau-vao/) |
| VinBigData | OCR/IDP | Not public | — | Insurance claims, handwriting, stamps | Native | SNIPPET [vneconomy](https://vneconomy.vn/tu-dong-hoa-xu-ly-tai-lieu-mang-den-trai-nghiem-vuot-troi-cho-nganh-bao-hiem.htm) |
| Glair.ai (ID) | Paperless | Not public | — | Invoice, receipt, **bank statement**, KTP; on-prem | No | SNIPPET (page now 404) |
| Xendit (ID) | KTP OCR | IDR 500 per request | ~$0.03 | KTP | No | SNIPPET [docs.xendit.co](https://docs.xendit.co/docs/id/pricing) |
| Mekari Expense (ex-Jojonomic) | Receipt OCR | Enterprise only | — | Receipts | No | SNIPPET [expense.mekari.com](https://expense.mekari.com/en/feature/ocr) |
| Brankas / Perfios / Fineksi | Bank-statement analysis | Quote only | — | Statements | No VN banks named | SNIPPET / CONFIRMED [perfios.ai/vn](https://perfios.ai/vn/products/document-analysers/) |
| Affinda | Document AI | $0.15 per page pay-as-you-go | $0.15 | Custom | n/s | CONFIRMED [affinda.com/pricing](https://www.affinda.com/pricing) |
| Nanonets | Workflow blocks | $0.30 per AI block; "<$2/invoice" | ~$1–2 per doc | Invoices | — | CONFIRMED [nanonets.com/pricing](https://nanonets.com/pricing) |
| Rossum | Aurora | From $18k/yr | — | AP docs | — | CONFIRMED [rossum.ai/pricing](https://rossum.ai/pricing/) |
| Docsumo, Klippa | IDP | Quote only | — | Statements; logistics/B/L | — | CONFIRMED / SNIPPET |

**Takeaways** [INFERRED from the above]:
- The local price ceiling for invoice-like documents is **~$0.01–0.04 per document**.
- **Almost no VN vendor publishes a self-serve, per-page developer API with accuracy numbers.** The only accuracy figure found is FPT's marketing "up to 98%". A public, re-measured benchmark is Ledgerline's clearest differentiator.
- **Sao kê and trade documents have no visible VN-specialised vendor.**

---

## 3. Buyer segments and willingness to pay

### 3.1 Market counts

| Count | Value | Tag | Source |
|---|---|---|---|
| Active enterprises (2026 economic census, as of 31 Dec 2025) | **859,048** operating (876k including co-ops). MoF counts ~1.06M "active" on 30 Jun 2026 (different definition) | SNIPPET | [VietnamPlus census](https://en.vietnamplus.vn/businesses-continue-to-drive-vietnams-economic-growth-census-post348263.vnp), [VnEconomy](https://en.vneconomy.vn/vietnam-records-63-million-active-economic-establishments-nationwide.htm) |
| Non-agricultural household businesses | **~5.3M** (census); VCCI estimates 6.1M | SNIPPET | same; [VnEconomy VCCI report](https://en.vneconomy.vn/vcci-unveils-2025-vietnam-private-economic-report-launches-pci-20-and-bpi.htm) |
| Tax-registered household businesses expected to owe no tax after 2026 | ~2.3M (~90%) | CONFIRMED | [VOH](https://voh.com.vn/kinh-te/tu-112026-chinh-thuc-bo-thue-khoan-chuyen-sang-ke-khai-thue-642709.html) |
| Qualified tax-agent firms (đại lý thuế) | **912** (May 2026; +~100 in 2025) | SNIPPET (VTCA via VCCI) | [vcci.com.vn](https://vcci.com.vn/tin-tuc/18-nam-vtca-canh-tay-noi-dai-cua-nganh-thue-truoc-buoc-ngoat-ky-nguyen-so) |
| Logistics firms / international forwarders | >45,000 / >5,000 | SNIPPET | [The Investor](https://theinvestor.vn/logistics-set-to-become-super-sector-in-vietnam-association-chairman-d17787.html) |
| Accounting-service platform | MISA ASP connects SMEs with accounting-service firms; no user count published | SNIPPET | [Tiền Phong](https://tienphong.vn/nen-tang-ke-toan-dich-vu-misa-asp-tai-xuat-sao-khue-voi-nhung-diem-sang-an-tuong-post1531612.tpo) |

### 3.2 Segment assessment

| Segment | Pain (non-XML docs) | WTP | Sales cycle | Privacy load | Reachable by a solo founder in 3 months? |
|---|---|---|---|---|---|
| **Accounting-service firms and tax agents** (912 agents plus many small service firms) | Client receipts, foreign invoices, statements, keyed into MISA or Fast by hand | Medium (per-page, priced vs. staff time) | Weeks | Medium | **Yes: best first pilot** |
| **SME forwarders / customs brokers** | Commercial invoice and packing list → declaration pre-fill | Medium–high per shipment | Weeks–months | Low (B2B trade data, mostly not personal) | **Yes: second pilot; lowest privacy risk** |
| Fintech / consumer lenders (sao kê) | Statement parsing for underwriting | **High** | Months, plus security review | **High (sensitive data)** | No. Use a design partner and an LOI only |
| Expense-management SaaS (Bizzi, Base, Mekari) as API resellers | Receipt OCR for their users | Low–medium (they already have OCR vendors) | Months | Medium | Unlikely |
| Household businesses directly | Bookkeeping after the end of thuế khoán | Very low | — | Medium | No (B2C distribution) |

**Pilot shape** [INFERRED]:
- **Who:** 1–2 accounting-service firms plus 1 forwarder.
- **What:** take one month of real non-XML documents (~500–2,000 pages) through the **trusted lane**.
- **Report:** field-level accuracy against their manual entry, % of fields auto-accepted at confidence ≥ τ, and minutes saved.
- **Deliverable:** a MISA/Fast import Excel (or an ECUS import sheet for the forwarder).
- **Price:** free for the pilot, then ~300–800 VND per page (≈ $0.012–0.03), under Bizzi's top tier.
- **Success metric for judges:** one signed LOI plus a published accuracy report.

---

## 4. Privacy and legal constraint (likely judge objection)

### 4.1 Current law (Decree 13/2023 is no longer the reference)

| Rule | Detail | Tag | Source |
|---|---|---|---|
| PDPL **Law 91/2025/QH15** and **Decree 356/2025/NĐ-CP** | Both effective **1 Jan 2026**. Decree 356 **replaces Decree 13/2023** and has since been amended by Decree 392/2026 | CONFIRMED | [luatvietnam: Decree 356](https://luatvietnam.vn/dan-su/nghi-dinh-356-2025-nd-cp-quy-dinh-chi-tiet-luat-bao-ve-du-lieu-ca-nhan-422896-d1.html) |
| What counts as cross-border transfer (Decree 356 Art. 17(1)) | (a) storing VN-collected data on servers or cloud abroad; (b) transfer from a VN entity to a foreign party; (c) sending it to a platform abroad for processing | CONFIRMED | same |
| Cross-border transfer impact assessment (CTIA) (Art. 18) | File within **60 days** of the first transfer; update every 6 months when purposes or parties change. Exemptions cover contracts, logistics, payments, bookings and similar; **document-processing services are not listed** | CONFIRMED | same |
| Sensitive data (Art. 4(1)(k)) | Includes **bank account and card data, transaction history, and financial and credit information** held by credit institutions. ID-card images and eID credentials are also listed | CONFIRMED | same |
| SME exemption (Art. 41) | Small enterprises and startups may skip Law Arts. 21–22 for 5 years; household and micro businesses are exempt indefinitely. **Except** businesses that *sell personal-data processing services*, those that process **sensitive data**, or those reaching **≥100k data subjects** | CONFIRMED | same |
| Penalty | Up to **5% of prior-year revenue** for cross-border violations | SNIPPET | [lsvn.vn](https://lsvn.vn/tuan-thu-phap-luat-bao-ve-du-lieu-ca-nhan-tai-doanh-nghiep-co-von-dau-tu-nuoc-ngoai-nhung-van-de-phap-ly-tu-thuc-tien-tu-van-a182811.html) |
| Practice | Fewer than 20% of CTIA dossiers filed by FDI firms were accepted | SNIPPET | same |

**Implication** [INFERRED]:
- The Ledgerline operator is a *personal-data processing service*, so it gets **no SME exemption**.
- Routing customer pages to anonymous miners in unknown jurisdictions is a cross-border transfer to unidentifiable processors. A CTIA cannot honestly describe the recipients, and Decree 356 Art. 23(8) requires processors to verify the identity of organisations they deal with.
- **Sao kê and ID images on the open lane would be indefensible.**

### 4.2 Concrete answer for judges: a two-lane design

| Lane | Who sees documents | Content | Purpose |
|---|---|---|---|
| **Open lane** (permissionless miners, emissions) | Any miner | **Only synthetic documents** (generated from XML/schema) plus print-and-photo captures of synthetic documents. No customer data, ever | Competition that improves models and measures accuracy |
| **Trusted lane** (production) | (a) Top-ranked miners that opt in, are KYC'd, sign a **processor agreement under Decree 356**, and run in-region (VN or in the customer's cloud region), registered by hotkey allowlist; or (b) the operator's own in-region inference using **the open model weights the top miners must publish** (license condition) | Real customer pages | Serves the API |
| **On-prem / customer-hosted** (enterprise, lenders) | Nobody outside the customer | The customer runs the published winning model; Ledgerline sells benchmark, updates and support | Sao kê and ID documents |

Extra mitigations:
- **PII redaction pre-pass** at the gateway before the trusted lane, for fields the customer does not request (individual names, CCCD, phone numbers, account numbers). Masked fields cannot be extracted, so this is per-schema.
- **Page or field cropping**: no single miner sees the whole document.
- **Zero retention**: validator-signed deletion receipts.
- **B2B trade documents first**: company data is not personal data under the PDPL. INFERRED: contact names on invoices still are, so redact them.

**Pitch sentence:** "Emissions buy better models trained and scored on synthetic data; customer documents never touch the permissionless network. They run in-region on a vetted lane or on-prem using the open winning model."

---

## 5. Bittensor-native demand and prior art (from sub-agent)

| ID | Name | What | External API | Relevance | Tag |
|---|---|---|---|---|---|
| SN84 (2025), testnet 236 | **Tatsu Document Understanding** | Synthetic docs with ground truth; checkbox detection, classification, Donut parsing; bbox + text scoring | No | **Direct predecessor, archived.** The team pivoted to ChipForge; SN84 is now another project | CONFIRMED [GitHub](https://github.com/TatsuProject/Document_Understanding_Subnet), [rootdata](https://www.rootdata.com/projects/detail/Ta%CF%84su?k=MTY2Mjg%3D), [taostats SN84](https://taostats.io/subnets/84) |
| tutorial | OpenTensor `ocr_subnet` | Faker synthetic invoices, pytesseract miner | No | A known teaching pattern, so "synthetic invoice ground truth" alone is not novel | CONFIRMED [learnbittensor](https://guides.learnbittensor.org/tutorials/ocr-subnet-tutorial) |
| ideathon | **DocuNet** | Invoice JSON plus confidence; 0.7 accuracy / 0.2 throughput / 0.1 reputation | Planned | **Near-identical pitch.** Judges may have seen it | CONFIRMED [hackquest DocuNet](https://hackquest.io/projects/DocuNet) |
| SN64 | Chutes "vonkaiser-docuextract" | LightOnOCR-2-1B + NuExtract (template → JSON) | Yes | Live raw inference with no measured accuracy. Also a **possible miner backend** | CONFIRMED [chutes docs](https://chutes.ai/docs/models/vonkaiser-docuextract) |
| SN33 | ReadyAI | Structured annotation of web pages and conversations; Jobs API | Yes | Adjacent; no documents or OCR | CONFIRMED [taodaily](https://taodaily.io/readyai-is-transforming-fragmented-websites-into-agent-ready-intelligence) |
| SN13 | Data Universe | Social scraping | Yes | Not a consumer | SNIPPET |

**Assessment:**
- **Native demand is weak.** No subnet consumes invoice or receipt extraction. RWA and invoice-financing projects in the ecosystem are design-stage only (e.g. AssetFlow, [hackquest](https://hackquest.io/projects/AssetFlow)).
- Pitch **composability, not consumers**: Chutes or Targon as cheap VLM backends for miners; Gradients-style fine-tuning (unverified for VLMs); agents calling the API over MCP or x402.
- **Differentiation from Tatsu, DocuNet and Chutes:**
  1. fixed business schemas with typed, exact-match field scoring;
  2. scored per-field calibration (confident-wrong is penalised);
  3. Sybil-resistant cluster rewards;
  4. paid API from day 1, routed through the trusted lane;
  5. VN and trade-document specialisation, with a public re-measured accuracy leaderboard.

Tatsu's archival is the cautionary tale; INFERRED cause: no external revenue anchoring the emissions.

---

## 6. Open items
1. Read Bizzi's and MISA's price tables at source (currently SNIPPET only).
2. Verify the scope of Law 91 Arts. 21–22 (DPIA/CTIA?) referenced by Decree 356 Art. 41, and what Decree 392/2026 amended.
3. Check Circular 64/2024 Art. 15 transition timeline. If banks expose statement APIs to third parties soon, sao kê OCR demand shrinks.
4. Interview 3 accounting-service firms and 2 forwarders. Ask what share of their monthly pages have no XML. **This one number decides the lead family.**
5. Look at Tatsu's repo and history for why it was archived, and cite the lesson in the pitch.

---

## 7. Tatsu post-mortem (verified by the main session via `gh api`, 2026-12-09)

**Repo status.** github.com/TatsuProject/Document_Understanding_Subnet was created 2024-10-16. It is **not archived on GitHub**, but the last push was 2025-07-02. It has 3 stars and 4 forks.

**Mechanism (README).**
- Tasks: checkbox detection, document classification (Donut) and document parsing.
- Validator-generated synthetic images with ground truth.
- Scoring by bounding-box overlap plus text match.
- **Winner-take-all:** "rewards top performing miner when it is 5% better than the second best miner".

**Emission history (from `template/base/validator.py` `set_weights`).**
- `subnet_weight = 0.70`: a fixed 70% of weight went to UID 0, i.e. it was burned.
- Commit 2025-05-25 "miners' emissions further increased".
- **The final commit, 2025-07-02, was titled "100% burn"** and set `subnet_weight = 1.0`, so miners received nothing.
- After that the team pivoted (to ChipForge, per §5).

**Lessons for Ledgerline** (the facts above are CONFIRMED; the causes are INFERRED):
1. The owner burned 70–100% of miner emission. That suggests the work produced no value worth paying for: no external buyer, and capability tasks (checkboxes, classification) rather than a sellable output schema. **Ledgerline must anchor emissions to paid usage (gateway API) and a business schema.**
2. Winner-take-all with a 5% margin, on synthetic-only data, invites overfitting to the generator and discourages participation. Ledgerline instead uses the geometric mean over photo anchors, a 40/60 winner pool and proportional split, and paired hysteresis (MECHANISM_THREAT_MODEL §3).
3. There was no public accuracy record. Ledgerline publishes recomputable round logs and a leaderboard as its product proof.
