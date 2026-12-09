# Ledgerline: Document AI research input

> Compiled 2026-12-09 to support `DESIGN_DRAFT.md`.
> **Labels:** **[C]** means confirmed: I read it at the linked source (arXiv, GitHub, official page or API). **[C-s]** means confirmed only from a search-engine snippet of the official page, because the page itself would not render. **[I]** means inferred: my own reasoning, recall or a calculation, and it needs verification before anyone quotes it as fact.

---

## 0. TL;DR: what this means for the draft

| # | Draft item | Evidence | Recommended change |
|---|---|---|---|
| 1 | VN e-invoice basis "Decree 123/2020 + Circular 78/2021" | **Both were superseded.** Decree 254/2026/NĐ-CP and Circular 91/2026/TT-BTC took effect on 1 Jul 2026. They replace Decree 123 (as amended by Decree 70/2025) and Circular 32/2025, which had itself replaced Circular 78 on 1 Jun 2025 [C] | Cite 254/2026 + 91/2026 in the pitch and in the generator spec. Model the new optional or null cases, for example the buyer block omitted under "bán cho người tiêu dùng" [C, EY]. |
| 2 | "~20% real labelled anchor docs" | Of the public KIE sets checked, only **CORD (CC BY 4.0)** is clearly usable. FUNSD, XFUND and DocILE are research or non-commercial only. SROIE, WildReceipt, Kleister and MC-OCR state no license (§3). Public test labels are also downloadable, so a miner can memorize them. | Use public anchors **only for offline sim-to-real validation**, never in the reward. For reward anchors, use **private, freshly contributed real VN e-invoices whose official XML serves as exact ground truth** (§4), plus print-and-photograph captures of generated invoices. |
| 3 | Field metric: custom typed and CER-based | The KIE literature uses field-level F1 (SROIE, CORD), TED accuracy (Donut), and now **ANLS\***, which handles dicts and lists with Hungarian matching and has an Apache-2.0 `pip install anls_star` [C] | Keep the typed leaf comparators, but **aggregate them with ANLS\* tree semantics**. Also publish plain ANLS\* and field F1 so judges can compare against the literature. |
| 4 | Null / abstention not specified | In ANLS\*, ground-truth None plus any answer scores 0. A missing key and a wrong value are penalized identically, so the metric does not reward abstention [C] | Treat null as a first-class value. Add **per-field confidence scored with the Brier score** and charge confident-wrong more than an abstain (§1.4). |
| 5 | Consistency credit (sum checks) | On generated documents the arithmetic always holds, so the credit only re-rewards fields that are already correct [I] | Shrink or drop it, and spend that weight on calibration. Keep the arithmetic as a *validator-side sanity check* on miner output. |
| 6 | Weights ∝ S^p, p = 4 | A convex payout makes miners seek risk, which weakens the properness of any confidence score [I] | Apply the Brier term linearly *inside* S and average it over many fields per round, so noise stays low. |
| 7 | "Accuracy per cost" narrative | APIs charge about **$0.01 per page** (Textract AnalyzeExpense, Azure prebuilt, Google invoice parser) up to **$0.08–0.16** per document (Veryfi). A self-hosted 7B VLM runs at about **$0.0002–0.001 per page** [C prices, I throughput] | Make this cost gap the headline number of the pitch. |

---

## 1. Evaluation metrics

### 1.1 Metrics in the literature

| Metric | Definition | Used by | Source |
|---|---|---|---|
| **Field-level P/R/F1 (exact match)** | A predicted field is correct only if both its value and its key match the ground truth. Micro P/R/F1 is computed over all fields. | SROIE Task 3: a result is correct only if content and category match, ranked by F1 (Hmean). The best F1 was 90.49% [C]. CORD/Donut: "F1 checks whether the extracted field information is in the ground truth" [C] | [SROIE report, arXiv 2103.10213](https://arxiv.org/abs/2103.10213), [Donut arXiv 2111.15664](https://arxiv.org/html/2111.15664v5) |
| **TED-based accuracy** | `max(0, 1 − TED(pr, gt) / TED(∅, gt))` over the JSON tree. It gives partial credit for nested structure such as line items. | Donut on CORD: 90.9 accuracy vs 84.1 F1 [C] | [Donut](https://arxiv.org/html/2111.15664v5) |
| **ANLS** | Normalized Levenshtein similarity, set to 0 when it falls below τ = 0.5. Scalar answers only. | DocVQA, ST-VQA | Biten et al. 2019, arXiv 1905.13648 [I: not re-read] |
| **ANLS\*** | Extends ANLS to **dicts** (missing and hallucinated keys both penalized) and **lists** (Hungarian matching; unmatched items on either side count against the score). Where plain ANLS applies, ANLS\* gives the same score. | Generative LLM extraction (DocVQA, SROIE, CORD and others) | [arXiv 2402.03848](https://arxiv.org/html/2402.03848v10) [C]; code is Apache-2.0, [`anls_star`](https://github.com/deepopinion/anls_star_metric) [C] |
| **CER** | Character error rate | MC-OCR 2021 (VN receipts) KIE task [C] | [MC-OCR preprint](https://people.cs.umu.se/sonvx/files/MCOCR_Preprint.pdf) |
| **DocILE KILE / LIR** | KILE: AP over localized fields. LIR: F1 over fields grouped into line items, with matched line items. | DocILE benchmark [C: tasks; I: exact matching rule] | [DocILE arXiv 2302.05658](https://arxiv.org/abs/2302.05658) |

**Null semantics in ANLS\*** [C]:
- If both sides are None, the score is 1.
- If the ground truth is None and the prediction is anything, the score is 0.
- A predicted key whose value is None and that is absent from the ground truth is ignored.
- A missing key counts against the score exactly like a wrong value.

**Comparability pitfall** [C]: LayoutLMv3's CORD F1 of 96.56 (base) / 97.46 (large) ([paper](https://arxiv.org/html/2204.08387v3)) is entity labeling on *given OCR tokens*. Donut's 84.1 F1 / 90.9 TED is end-to-end image→JSON. Never put the two side by side in a table without a footnote.

### 1.2 Recommended Ledgerline scorer

1. **Gate.** Valid JSON that conforms to the schema; otherwise the score is 0. This matches the draft.
2. **Leaf comparators (typed).** Each returns s ∈ [0, 1].
   - Amounts: Decimal-exact after normalizing VN formats ("1.234.567", "1,234,567.00", "₫"). No float tolerance; use Decimal and compare exactly at the currency's precision [I].
   - Dates: ISO exact.
   - IDs (MST, ký hiệu, số HĐ, mã CQT): exact after stripping whitespace and separators. An MST check digit can serve as a validity hint but must not grant credit [I].
   - Free text (names, addresses, item names): NFC normalization, then ANLS-style NLS with τ = 0.5. This is equivalent in spirit to the draft's `1 − 2·CER`, but it is the standard form and cheaper to defend [I].
   - Enums (thuế suất 0/5/8/10/KCT/KKKNT, currency): exact.
3. **Aggregation = ANLS\* tree semantics.**
   - Dict: sum of leaf scores divided by the union of keys. Hallucinated keys are penalized; a None-valued extra key is ignored.
   - Line items: Hungarian matching on row similarity, then the row score is divided by max(|gt|, |pred|). This is what ANLS\* does, and it equals the draft's "Hungarian + row F1" intent.
   - Critical-field ×2 weighting can be implemented as weights inside the dict aggregation [I].
4. **Report three numbers** per miner and round:
   - `ledgerline_score` (typed, weighted, used for weights);
   - plain ANLS\* (literature-comparable);
   - field-level exact F1 (SROIE/CORD-comparable).

   This answers the judges' question "is your metric standard?" [I].

### 1.3 Pitfalls

| Pitfall | Mitigation |
|---|---|
| ANLS's τ = 0.5 gives partial credit to a **wrong amount or ID** (for example, "1.250.000" vs "1.230.000" scores about 0.89) | Never use NLS for numeric or ID fields; use exact match only [I] |
| Missing key = wrong value, so there is no incentive to abstain | Use the explicit null and confidence channel (§1.4) |
| GT-null fields: the generator must create them (buyer omitted, discount absent), or hallucination is never tested | Generator emits explicit nulls. Decree 254 newly allows the buyer to be omitted for consumers and at supermarkets and cinemas [C, EY] |
| Format-only differences ("01/07/2026" vs "2026-07-01") | Schema fixes the output format and the validator normalizes [I] |
| Line-item order and split rows | Hungarian matching is order-invariant [C, ANLS\*] |
| Mixing OCR-given and end-to-end numbers | See §1.1 [C] |

### 1.4 Per-field confidence and calibration

**Is there a standard?** There is **no formal IDP standard**, but the practice is consistent:
- Vendors return per-field confidence in [0, 1] and recommend thresholds for routing to human review. Azure documents field, row and cell confidence and says confidence "can be used to determine whether to automatically accept the prediction or flag it for human review" [C, [MS Learn](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/concept/accuracy-confidence)].
- Mindee charges 1.5 credits instead of 1 for pages with confidence scores. The market pays for confidence [C, [Mindee pricing](https://www.mindee.com/pricing)].

Research:
- **Kivimäki, Lebedev & Nurminen, COMPSAC 2023.** Post-hoc calibrated confidence for 2D document IE, aimed at failure prediction [C: existence/abstract, [HELDA](https://helda.helsinki.fi/server/api/core/bitstreams/66f035d7-78bc-42bb-b6be-912895dfbf06/content)]. A search summary claims automated invoice coverage rose from 65.6% to 73.2% at constant error [I: not read in the full text].
- **Jin et al., arXiv 2609.20110 (Sep 2026)**, "Calibrated Confidence for Reliable Straight-Through Processing of Financial Documents" [C, [abstract](https://arxiv.org/abs/2609.20110)]:
  - VLM verbalized confidence is weak: AUROC 0.54–0.74.
  - Under conformal risk control at <10% error, native VLM confidence auto-approves only **0.1–7%** of fields.
  - Their decomposed score auto-approves **49–72%** of fields.
  - The standard STP metrics are AUROC, coverage at a target error, and the empirical error of the accepted tier.
- LLM self-reported confidence is often badly calibrated; one KPI-extraction study measured ECE up to 0.684 [C-s, [arXiv 2512.24289](https://arxiv.org/pdf/2512.24289)].

**Proposal: return confidence `c_f ∈ [0, 1]` for every field.**
- Score a calibration term `1 − (c_f − 1[correct_f])²` (Brier). The **Brier score is strictly proper and bounded** (Gneiting & Raftery 2007, JASA 102(477)) [I: standard result, not re-read].
- Avoid the **log score**: it is unbounded, so one confident miss gives −∞, and clipping breaks properness [I].
- Suggested composition:

  ```
  doc = 0.8·field_acc + 0.2·mean_f Brier_f
  ```

  - Fields where the miner returns `null` with `c = 0` get 0 field credit but a perfect Brier. Abstention is therefore cheaper than a confident error.
  - **Optional:** report "coverage@1%-error". Sort a miner's fields by c, then take the largest accepted fraction with ≤1% errors. This is the metric an STP buyer actually purchases, and it makes a strong dashboard number [I].

| Pros | Cons / risks |
|---|---|
| Matches how IDP is bought: STP rate at a fixed error budget | Properness holds only if the payout is **linear** in Brier. With `weights ∝ S^p` (p = 4), a miner prefers variance. Mitigate by averaging Brier over many fields per round (K = 4 docs × ~30 fields), and consider lowering p [I] |
| Makes the heavy-noise tier informative even for perfect-accuracy models, so the miner's *risk ranking* still differentiates them | Miners can trivially output c = 1 everywhere; that is fine, because the Brier score then punishes every error fully [I] |
| Gives sybil detection extra signal: identical confidence vectors are a fingerprint [I] | More schema surface and a slightly harder demo [I] |
| Differentiates the subnet from "just another OCR leaderboard" [I] | |

---

## 2. Synthetic generation and sim-to-real

| Tool / work | What it is | License | Source |
|---|---|---|---|
| **SynthDoG** (Donut) | Backgrounds from ImageNet; paper textures from collected photos; Wikipedia text in Noto fonts; random grid-stacking layout; blur, elastic distortion, noise and perspective. 0.5M samples each for en/zh/ja/ko. | Code MIT; license of generated data not stated | [Donut paper](https://arxiv.org/html/2111.15664v5), [repo](https://github.com/clovaai/donut) [C] |
| **DocSynth** | Generates document images from a layout (boxes + categories), for augmenting layout analysis | Repo: [biswassanket/synth_doc_generation](https://github.com/biswassanket/synth_doc_generation) | [arXiv 2107.02638](https://arxiv.org/abs/2107.02638), ICDAR 2021 [C] |
| **Genalog** (Microsoft) | HTML templates → document images with synthetic scan/OCR noise, plus label propagation | MIT; maintenance mode | [github.com/microsoft/genalog](https://github.com/microsoft/genalog) [C] |
| **DocILE synthetic** | 100k documents. Fully annotated templates from 100 layouts → rule-based content and style generators → HTML → PDF. | See §3 | [arXiv 2302.05658](https://arxiv.org/abs/2302.05658) [C] |
| **FlexDoc** (2025) | Parameterized multilingual synthetic documents | — | [arXiv 2510.02133](https://arxiv.org/html/2510.02133v1) [C] |
| **Domain randomization** | Randomize non-realistic parameters so the network learns essential features | — | Tobin et al. arXiv 1703.06907 [I]; Tremblay et al. [arXiv 1804.06516](https://arxiv.org/abs/1804.06516) [C] |

Ledgerline's own design (HTML/CSS template → PNG → scan augmentation) is the **DocILE / Genalog pattern**: HTML is the source of truth and the labels are exact. Cite these works as precedent.

### Documented gap (numbers)

**FlexDoc**, KIE F1 [C]:

| Training data | DocILE LayoutLM | DocILE Phi-4-MM | IDSEM LayoutLM | IDSEM Phi-4-MM |
|---|---|---|---|---|
| Synthetic only (5k) | 54.1 | 53.3 | 47.3 | 44.4 |
| Real only | 72.7 | 74.6 | 65.5 | 71.2 |
| Real + 5k synthetic | **82.9** | **85.6** | 75.6 | 79.5 |

- The sim-to-real gap is **18–27 F1** [C table; I subtraction].
- Synthetic data is most valuable as **augmentation**, at up to +11 F1 [C].

Other evidence:
- **Donut:** "synthetic images were enough for the document IE task in our analysis", **but** Donut is still fine-tuned on the 800 real CORD training receipts. Synthetic data replaced *pre-training* corpora, not task labels [C].
- **DocILE:** synthetic pre-training improved KILE and LIR in all baselines except one [C]. Synthetic documents were generated only for few- and many-shot layouts, not zero-shot ones [C].
- **Tremblay et al. 2018:** "with additional fine-tuning on real data, the network yields better performance than using real data alone" [C].

**What fraction of real data is needed?** No paper gives a universal ratio [I].
- The pattern across these works: synthetic-only reaches roughly 70–75% of real-only F1. A *small* real set (hundreds of documents, as in CORD's 800 or SynJAC's "small manually annotated" calibration set, [arXiv 2410.01609](https://arxiv.org/abs/2410.01609)) closes most of the gap [C for the figures; I for the generalization].
- **For Ledgerline the question is different.** Miners train themselves, and the subnet needs **its synthetic score to rank miners the way real documents would**.
  - Recommend a published validity check: the **Kendall τ between miner rankings on synthetic rounds and on a held-out real set** (CORD test plus private VN invoices), reported on the dashboard [I].
  - Also run a "generator-overfit detector": the per-miner gap between synthetic and real score [I].

**Cheap mitigations** [I]:
1. **Print-and-capture.** Print a sample of generated invoices, photograph them with phones (lighting, perspective), and keep the exact ground truth. This is the MC-OCR capture style.
2. Render the *official* e-invoice look: providers render the bản thể hiện (human-readable PDF) from the XML, so the generator can render many provider-style templates from the same XML.
3. Randomize fonts, locales, number formats, stamps and signatures, and handwriting annotations.
4. Hold out whole template families (the draft already has this).

---

## 3. Public labeled datasets: licenses (as checked at source)

| Dataset | Size / fields | License (as stated at source) | Commercial use? | Download | Usable in a public validator? |
|---|---|---|---|---|---|
| **CORD** (v2) | 1,000 Indonesian receipts (800/100/100); 30+ menu, subtotal and total subclasses | **CC BY 4.0** [C, [repo](https://github.com/clovaai/cord), [HF](https://huggingface.co/datasets/naver-clova-ix/cord-v2)] | Yes, with attribution | `naver-clova-ix/cord-v2` on HF | **Yes, legally.** But the test labels are public, so it is memorizable: use for offline validation only |
| **SROIE** (ICDAR 2019) | 1,000 scanned receipts (600 trainval / 400 test); company, date, address, total | **No license found.** Registration needed on RRC. HF mirrors claim CC BY 4.0, OpenRAIL or "unknown", and none are authoritative [C: absence in paper and mirrors; RRC page unreachable] | Unclear | [rrc.cvc.uab.es/?ch=13](https://rrc.cvc.uab.es/?ch=13) | **No** (unverified terms) |
| **FUNSD** | 199 forms; entity linking | "solely for **non-commercial**, research and educational purposes" [C, [terms](https://guillaumejaume.github.io/FUNSD/work/)] | No | guillaumejaume.github.io/FUNSD | **No** |
| **XFUND** | Forms in 7 languages (zh, ja, es, fr, it, de, pt), no Vietnamese | **CC BY-NC-SA 4.0** [C, [repo](https://github.com/doc-analysis/XFUND)] | No | GitHub release v1.0 | **No** |
| **DocILE** | 6,680 annotated + 100k synthetic + ~932k unlabeled business documents (UCSF IDL + FCC PIF); 55 classes; KILE + LIR | Access by request form "for research purposes". Repo code is MIT, but no data license is stated [C, [site](https://docile.rossum.ai/), [repo](https://github.com/rossumai/docile)] | Not granted | Token after request form | **No** |
| **Kleister** Charity / NDA | 2,788 charity reports / 540 NDAs; 8 keys (Charity) | **No license stated** in the repo; data from the UK Charity Commission [C, [repo](https://github.com/applicaai/kleister-charity)] | Unclear | GitHub | **No** (and off-domain: long documents) |
| **WildReceipt** | ~69k text boxes, 25 key categories [C, [arXiv 2103.14470](https://arxiv.org/abs/2103.14470)]; ~1.7k images [I] | **No license stated** in the paper or the MMOCR docs; HF mirrors say Apache-2.0, which is not authoritative [C] | Unclear | download.openmmlab.com (via MMOCR) | **No** |
| **MC-OCR 2021** (VN receipts) | 2,436 mobile-captured VN receipts; SELLER, SELLER_ADDRESS, TIMESTAMP, TOTAL_COST; CER metric [C, [preprint](https://people.cs.umu.se/sonvx/files/MCOCR_Preprint.pdf)] | **No license stated.** The challenge site (rivf2021-mc-ocr.vietnlp.com) no longer resolves [C] | Unclear | Defunct; derivative [5CD-AI/Viet-Receipt-VQA](https://huggingface.co/datasets/5CD-AI/Viet-Receipt-VQA) is gated | **No** (unless the organizers grant permission; contact Xuan-Son Vu, Umeå) |
| **VNDoc** | 226 VN documents (legal, invoices, CVs); text detection | Not stated [C, survey [arXiv 2506.05061](https://arxiv.org/html/2506.05061v1)] | Unclear | — | No |
| **Dedicated VN e-invoice KIE dataset** | None found; a 2025 survey of VN document analysis lists none [C] | — | — | — | Gap that Ledgerline fills |

**Conclusions.**
- **CORD is the only clean public anchor.**
- Because every public set is downloadable, public anchors give **zero anti-memorization value**. Reward-bearing real anchors must be **private and rotating** (§4).
- This is also a good pitch point: no open, licensed Vietnamese e-invoice KIE dataset exists [I].

---

## 4. Vietnamese e-invoice standard

### 4.1 Legal basis (state on 2026-12-09)

| Instrument | Status | Source |
|---|---|---|
| Decree 123/2020/NĐ-CP | Original e-invoice decree; amended by Decree 70/2025 (issued 20 Mar 2025, effective 1 Jun 2025) | [C, luatvietnam / PwC](https://www.pwc.com/vn/en/publications/2025/250416-changes-to-invoicing-regulations.pdf) |
| Circular 78/2021/TT-BTC | **Replaced** by Circular 32/2025/TT-BTC (issued 31 May 2025, effective 1 Jun 2025) | [C, luatvietnam](https://luatvietnam.vn/thue/thong-tu-32-2025-tt-btc-huong-dan-luat-quan-ly-thue-va-nghi-dinh-ve-hoa-don-chung-tu-401781-d1.html) |
| **Decree 254/2026/NĐ-CP** | Issued 30 Jun 2026, **effective 1 Jul 2026**. **Replaces Decree 123/2020** (as amended). Implements the Law on Tax Administration 108/2025/QH15 | [C, EY](https://www.ey.com/vi_vn/technical/tax/tax-and-law-updates/nghi-dinh-254-2026-nd-cp-ve-hoa-don-dien-tu-va-chung-tu-dien-tu) |
| **Circular 91/2026/TT-BTC** | Issued 30 Jun 2026, effective 1 Jul 2026. **Repeals Circular 32/2025.** Defines the e-invoice format as the technical standard for data types and field lengths (Art. 3(1)). Invoice symbols move to Appendix I; replacement-reason codes are in Appendix XVII | [C-s, thuvienphapluat/MISA](https://thuvienphapluat.vn/ma-so-thue/phap-luat-thue/da-co-thong-tu-912026ttbtc-huong-dan-ve-hoa-don-dien-tu-chung-tu-dien-tu-227794.html); [C, MISA help](https://helpact.misa.vn/?p=115519) |
| XML data-component spec | Historically Decision 1450/QĐ-TCT (7 Oct 2021, amended by 1510/QĐ-TCT 2022). MISA references a new **Decision 1233/QĐ-CT (27 Aug 2026)** in the new-XML context | [C-s] for 1450/1510; [I] that 1233/QĐ-CT is the new XML spec, **verify** |

Decree 254 changes that affect the generator [C, EY]:
- Buyer info may be omitted ("bán cho người tiêu dùng"; supermarkets, cinemas).
- Per-dish detail is not required for meals sold by portion.
- Extra mandatory fields apply to car and motorbike sales.
- Plate number and route apply only to road transport.
- Coded invoices are the general rule, with non-code invoices allowed for listed B2C sectors (electricity, petroleum, telecoms, banking, insurance, healthcare, e-commerce, supermarkets, transport).

### 4.2 XML structure (field names)

This tree is **[I]**, from the 1450/QĐ-TCT structure as I recall it. Verify it against the Circular 91/2026 annex or the GDT XSD before coding.

```
HDon
 └ DLHDon
    ├ TTChung: PBan, THDon (invoice name), KHMSHDon (form-number symbol, 1 digit),
    │          KHHDon (invoice symbol, 6 chars, e.g. C26TAA), SHDon (invoice number),
    │          NLap (issue date), DVTTe (currency), TGia (exchange rate), HTTToan (payment method)
    └ NDHDon
       ├ NBan: Ten, MST, DChi, SDThoai, STKNHang ...      (seller)
       ├ NMua: Ten, MST, DChi, MKHang, HVTNMHang ...      (buyer; may be omitted for consumers)
       ├ DSHHDVu/HHDVu*: TChat, STT, MHHDVu, THHDVu, DVTinh, SLuong, DGia,
       │                  TLCKhau, STCKhau, ThTien, TSuat  (line items)
       └ TToan: THTTLTSuat/LTSuat*(TSuat, ThTien, TThue), TgTCThue (pre-tax total),
                TgTThue (tax total), TTCKTMai (trade discount), TgTTTBSo (grand total, digits),
                TgTTTBChu (grand total in words)
 ├ DSCKS: NBan, NMua, CQT ...   (XML digital signatures)
 └ MCCQT                         (tax-authority code, coded invoices only)
```

- The XML has two components: business data and digital signature. Coded invoices add the tax-authority-code component [C, meinvoice].
- **Mã của cơ quan thuế:**
  - Per Decree 254 Art. 3(1), it is a unique transaction number generated by the tax-authority system plus a character string the tax authority encodes from the seller's information [C-s, quoted by meinvoice].
  - Under 1450/QĐ-TCT it was a **34-character** string [C-s, secondary sources].
- **Implication** [I]:
  - Every real VN e-invoice is a *(rendered PDF or paper, signed XML)* pair, so real ground truth comes free and is verifiable through the signature and MCCQT.
  - The `TgTTTBChu` (amount in words) field is a nice VN-specific extraction challenge, since it is redundant with the digits and can be cross-checked.
  - **Privacy:** invoices carry MST, names and addresses. Household-business and individual data are personal data under VN data-protection law (Decree 13/2023; a 2025 Personal Data Protection Law). [I: verify current law.] Private anchors need contributor consent, or pseudonymization by re-rendering the XML with swapped identities. Even then the image stops being "real", so keep a small consented set.

### 4.3 Market size (volumes)

| Metric | Value | Source |
|---|---|---|
| Cumulative received and processed, to 19 Jul 2025 | >15.8B (3.4B coded, 9.5B non-coded, ~2.9B cash-register) | [C, Nhân Dân](https://nhandan.vn/post-903159.html) |
| Cumulative to 15 Sep 2025 | >17.5B (3.65B coded, 10.32B non-coded, ~3.58B cash-register) | [C, VCCI, 9 Oct 2025](https://vcci.com.vn/tin-tuc/hoa-don-dien-tu-giai-phap-chuyen-doi-so-khong-the-dao-nguoc) |
| Cumulative, as reported 26 Dec 2025 | **>20.3B**, including 4.8B from cash registers | [C, NSO](https://www.nso.gov.vn/tin-tuc-khac/2026/01/day-manh-chuyen-doi-so-toan-dien-tao-buoc-dot-pha-trong-quan-ly-thue/) |
| Calendar 2025 alone | "nearly 8.5B" invoices | [C-s, search summary of the GDT 2025 review; not read in full] |
| Cumulative to 19 Aug 2024 | 9.6B | [C-s, Hải quan](https://english.haiquanonline.com.vn/tax-authority-handles-96-billion-of-e-invoices-31485.html) |
| Cash-register e-invoices, 2024 | >1.3B (13× 2023) | [C-s, VOV](https://english.vov.vn/en/economy/e-invoices-from-cash-registers-surge-13-fold-year-on-year-post1146166.vov) |

Cross-check [I]: (20.3 − 9.6)B over about 16 months comes to roughly 8B per year, consistent with "~8.5B in 2025". **Pitch figure: about 8 billion e-invoices per year in Vietnam, every one with machine-readable XML.**

---

## 5. Market sizing and API pricing

### 5.1 IDP market (analyst estimates; scopes differ widely)

| Publisher | Figure | Source |
|---|---|---|
| Grand View Research (Jun 2026) | $3.0B (2025) → $29.7B (2033), 33.8% CAGR; APAC is the fastest-growing region | [C](https://www.grandviewresearch.com/industry-analysis/intelligent-document-processing-market-report) |
| Grand View Research, APAC | ~$683.6M (2025) → ~$7.85B (2033) | [C-s](https://www.grandviewresearch.com/horizon/outlook/intelligent-document-processing-market/asia-pacific) |
| Mordor Intelligence | $2.69B (2025) → $7.18B (2031), 17.8% CAGR | [C-s](https://www.mordorintelligence.com/industry-reports/intelligent-document-processing-market) |
| Technavio (Jul 2026) | +$10.51B, 2025–2030, 35.9% CAGR | [C-s](https://technavio.com/report/intelligent-document-processing-market-analysis) |
| MarketsandMarkets ("Document AI", broader scope) | $14.66B (2025) → $27.62B (2030), 13.5% CAGR | [C-s](https://www.marketsandmarkets.com/Market-Reports/document-ai-market-195513136.html) |

- **SEA:** no public SEA-only figure was found. Only APAC or country pages exist (for example, MarketsandMarkets cites a 15.8% CAGR for Singapore Document AI) [C-s].
- For the pitch, quote "~$3B in 2025, growing 18–34% per year (Grand View, Mordor)" and pair it with the VN volume of ~8B invoices per year [I].

### 5.2 Extraction API pricing (list price, pay-as-you-go)

| API | Price | Per page | Source |
|---|---|---|---|
| AWS Textract **AnalyzeExpense** | $0.01 per page for the first 1M pages, then $0.008 (us-west-2 example); free tier 100 pages per month for 3 months | **$0.010** | [C, aws.amazon.com/textract/pricing](https://aws.amazon.com/textract/pricing/) |
| Azure Document Intelligence **prebuilt (invoice/receipt)** | $10 per 1K pages; Read $1.50 per 1K; custom $30 per 1K (eastus) | **$0.010** | [C, Azure Retail Prices API](https://prices.azure.com/api/retail/prices?$filter=productName%20eq%20%27Azure%20Document%20Intelligence%27%20and%20armRegionName%20eq%20%27eastus%27) |
| Google Document AI **Invoice parser** | $0.10 per count (1 count = up to 10 pages of a document); $0.09 / $0.08 with 1- or 3-year commitments; Form parser $30 per 1K pages | ~$0.01 | [C-s, cloud.google.com/document-ai/pricing](https://cloud.google.com/document-ai/pricing) (the page would not render for me) |
| Veryfi | $0.08 per receipt, $0.16 per invoice; $500 per month minimum (Starter) | $0.08–0.16 per document | [C, veryfi.com/pricing](https://www.veryfi.com/pricing/) |
| Mindee | Starter 44 per month / Pro 116 per month (annual billing) for 6,000 credits; 1 credit per page, 1.5 with confidence scores; overage +20%, "from $0.05 per credit" | ~0.007–0.05 | [C, mindee.com/pricing](https://www.mindee.com/pricing); the page is internally inconsistent |

---

## 6. Open-source baselines for miners

| Model | Size / license | Reported doc / KIE accuracy | Vietnamese | Notes |
|---|---|---|---|---|
| **Qwen2.5-VL-7B-Instruct** | 7B, Apache-2.0 | DocVQA 95.7, OCRBench 864, CC-OCR 77.8. Card claims "structured outputs" for invoices and forms [C, [HF](https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct)] | Qwen2-VL lists Vietnamese among supported in-image text languages [C, [blog](https://qwenlm.github.io/blog/qwen2-vl/)] | **Recommended reference miner** |
| Qwen2-VL-7B (prior generation) | 7B | Zero-shot ANLS: SROIE 94.1, CORD 91.2, FUNSD 77.9; WildReceipt F1 54.9; ~0.3–0.5 s per sample on A100s [C, [arXiv 2601.19613](https://arxiv.org/html/2601.19613v1)] | yes | Useful published KIE numbers |
| **Qwen3-VL** (2B–235B, dense and MoE) | Apache-2.0 | OCR in "32 languages (up from 19)" [C, [HF](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct)] | likely [I] | Stronger tier |
| **PaddleOCR 3.x / PaddleOCR-VL** | VL 0.9B (ERNIE-4.5-0.3B decoder), Apache-2.0. Latest: PaddleOCR 3.7.0, PaddleOCR-VL-1.8 (Dec 2026); PP-OCRv5 covers 109 languages | SOTA claims on OmniDocBench (parsing, not KIE) [C, [repo](https://github.com/PaddlePaddle/PaddleOCR), [HF](https://huggingface.co/PaddlePaddle/PaddleOCR-VL)] | Not explicitly listed [C]; Latin-script models likely cover it [I] | OCR + rules baseline, or OCR → small LLM |
| **olmOCR-2** | 7B (FP8), Apache-2.0; ≥12 GB VRAM | PDF/image → Markdown; **no KIE**; "<$200 per million pages" [C, [repo](https://github.com/allenai/olmocr)] | — | Shows the cost floor for a 7B VLM |
| **Donut** | ~200M, code MIT | CORD: 84.1 F1 / 90.9 TED-acc; v2 checkpoint 91.3 at 0.7 s per image [C] | needs fine-tuning (SynthDoG covers en/zh/ja/ko only) | Fine-tune on Ledgerline synthetic data: a nice "generator works" demo |
| **LayoutLMv3** | base/large, **CC BY-NC-SA 4.0** [C, [HF](https://huggingface.co/microsoft/layoutlmv3-base)] | CORD F1 96.56 / 97.46 (gold OCR) [C] | via OCR | Non-commercial weights: don't ship it as the reference miner |
| **VietOCR** | VGG + Transformer/Seq2Seq, Apache-2.0 | 0.88 full-sequence precision on the author's 10M-image set; 86 ms (Transformer) vs 12 ms (Seq2Seq) per line on a 1080 Ti [C, [repo](https://github.com/pbcquoc/vietocr)] | **yes** (line recognition) | Pair with a detector plus rules for the OCR+rules baseline |
| Vintern-1B (5CD-AI) | 1B, InternVL-based, Vietnamese-tuned | No MC-OCR score published [C, [arXiv 2408.12480](https://arxiv.org/abs/2408.12480)] | **yes** | Lightweight VN VLM option |

### Miner cost per page

| Setup | Assumption | Cost per page |
|---|---|---|
| Qwen2.5-VL-7B on an RTX 4090 with vLLM | $0.34–0.89/hr (RunPod community or secure) [C, [RunPod](https://www.runpod.io/pricing)]; ~0.5–2 pages/s with ~300 output tokens [I] | **~$0.00005–0.0005** |
| olmOCR-2 vendor claim (7B FP8) | <$200 per 1M pages [C] | ≤$0.0002 |
| PaddleOCR + rules on CPU or small GPU | [I] | <$0.0001 |
| Commercial API passthrough | §5.2 | $0.01–0.16 |

- **Conclusion** [I]: a self-hosted 7B VLM is about **20–200× cheaper** than cloud extraction APIs.
- The 20 s timeout is generous: a 7B VLM needs well under 2 s per receipt on one GPU. Consider T = 10 s so latency matters, or keep 20 s to admit API-backed miners.

---

## Open items to verify before submission
1. Exact XML tag table in the Circular 91/2026 annex or the new GDT XML decision (1233/QĐ-CT?), and the 34-character MCCQT layout.
2. The SROIE terms on rrc.cvc.uab.es (the TLS error blocked access).
3. Ask the MC-OCR organizers for permission (it is the only real VN receipt KIE set).
4. Current VN personal-data law before collecting real invoices.
5. The Google Document AI price, from the live page or the Billing Catalog API.
