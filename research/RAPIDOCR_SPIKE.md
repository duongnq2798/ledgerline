# RapidOCR 3.x spike (run-verified, 2026-12-09)

Env: Windows 10, 8 logical CPUs, Python 3.12, scratch venv (not the project venv).
`rapidocr==3.10.1`, `onnxruntime==1.32.0`, `opencv-python-headless 5.1`, numpy 2.5, Pillow 13.
Scripts and results: `C:/Users/eric/AppData/Local/Temp/claude/s/223279979235/scratchpad/ocrspike/`
(`dump.py`, `bench.py`, `an.py`, `pin.py`, `res_default.json`, `res_latin5.json`, `imgs/`).
Corpus: `render_round` seeds `bytes([1])*32` and `bytes([2])*32`, k=8 each = 16 docs
(5 commercial_invoice, 5 receipt, 6 vn_einvoice), tiers clean/scan/camera, images ~1240 px wide.

## 1. API

```python
from rapidocr import RapidOCR, LangRec, OCRVersion, ModelType
eng = RapidOCR()                      # or RapidOCR(params={...}) - see section 3
out = eng(path_or_bytes_or_ndarray)   # -> rapidocr.utils.output.RapidOCROutput
```

- Accepted inputs (source `utils/load_image.py`, all run-verified except URL): `str`/`Path` (file or URL), `bytes`
  (encoded PNG/JPEG), `numpy.ndarray` (used as-is, so pass **RGB or BGR consistently**; we passed RGB), `PIL.Image.Image`.
  `bytes` is the right type for `RenderedDoc.image`: `eng(doc.image)` works directly.
- Output (`RapidOCROutput`, dataclass):
  - `.boxes`: `np.ndarray` float32 shape `(N,4,2)`; quad corners TL,TR,BR,BL in input-pixel coords.
    Example: `[[95,67],[229,63],[230,90],[96,94]]`.
  - `.txts`: `tuple[str]` length N; `.scores`: `tuple[float]` length N (0..1).
  - `.elapse_list` = `[det, cls, rec]` seconds, `.elapse` = sum. `len(out)` = N. `.to_json()` -> list of `{box, txt, score}`.
  - **Empty page: `.boxes/.txts/.scores` are `None`** (guard with `if out.txts:`).
- `onnxruntime` is **NOT** a dependency of `rapidocr` (METADATA Requires-Dist has opencv, numpy, pyclipper,
  shapely, pyyaml, pillow, omegaconf, requests, colorlog, tqdm, six). Install `onnxruntime` separately
  (we used `uv pip install rapidocr onnxruntime`). Default `engine_type` is `onnxruntime`.
- Call kwargs: `use_det/use_cls/use_rec, return_word_box, text_score (default 0.5), box_thresh, unclip_ratio`.
  Note `text_score=0.5` silently drops low-confidence lines.
- Windows gotcha: set `PYTHONIOENCODING=utf-8` (or `sys.stdout.reconfigure(encoding="utf-8")`) or printing Vietnamese
  raises `UnicodeEncodeError` (cp1252). Logging is verbose INFO on every construction; silence with
  `params={"Global.log_level": "warning"}`.

## 2. Models

- **Default models ship inside the wheel**: `site-packages/rapidocr/models/` contained
  `PP-OCRv6_det_small.onnx` (9.9 MB), `PP-OCRv6_rec_small.onnx` (21.2 MB), `ch_ppocr_mobile_v2.0_cls_mobile.onnx` (0.6 MB)
  right after `pip install`; no network at first run (log: "File exists and is valid").
- Non-default models are **downloaded on first use** from ModelScope
  (`https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/...`, URLs in `rapidocr/default_models.yaml`)
  into the same package `models/` dir, sha-checked. Observed for the PP-OCRv5 latin config:
  `ch_PP-OCRv5_det_mobile.onnx` 4.8 MB + `latin_PP-OCRv5_rec_mobile.onnx` 7.9 MB (it worked in this sandbox).
  Subsequent runs: "File exists and is valid", no network.
- Downside: that dir is inside the venv. For a miner, pin explicitly (verified, 48 lines OCR'd from local files):

```python
M = "/opt/models/"   # any dir you copied the .onnx files into
eng = RapidOCR(params={
    "Global.model_root_dir": M, "Global.log_level": "warning",
    "Det.model_path": M + "PP-OCRv6_det_small.onnx",
    "Rec.model_path": M + "PP-OCRv6_rec_small.onnx",
    "Cls.model_path": M + "ch_ppocr_mobile_v2.0_cls_mobile.onnx"})
```
  Character dictionary is read from ONNX metadata (`character` key), so no `rec_keys_path` was needed. Alternatively
  run `rapidocr.utils.download_models.download_models()` once at image-build time.

## 3. Language options

3.x selects models via a params dict (dotted keys override `config.yaml`) with enums:
`LangRec` (ch, ch_doc, en, latin, cyrillic, eslav, arabic, korean, japan, th, el, ta, te, devanagari, ka, chinese_cht),
`OCRVersion` (PP-OCRv4 / v5 / v6), `ModelType` (mobile, server, tiny, small, medium).
There is **no `vi` LangRec**. `default_models.yaml` lists `vi` under the PP-OCRv6 multilingual set, but the
default config (`lang_type: ch`, `ocr_version: PP-OCRv6`, `model_type: small`) is that same multi model.

```python
# A. default (PP-OCRv6 small, multilingual, bundled)
eng = RapidOCR()
# B. best Latin option in 3.x (PP-OCRv5 latin rec + v5 mobile det; downloads ~12.7 MB)
eng = RapidOCR(params={"Det.ocr_version": OCRVersion.PPOCRV5, "Det.model_type": ModelType.MOBILE,
                       "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.lang_type": LangRec.LATIN,
                       "Rec.model_type": ModelType.MOBILE})
```
(Not tried: v6 `medium`, v5 `server`, `ch_doc`; these would need extra downloads.)

### Vietnamese diacritic quality: BOTH options are lossy

Recognizer dictionaries checked from ONNX metadata (44 / 53 Vietnamese chars listed in the test string missing):

| model | dict size | Vietnamese letters missing from dict |
|---|---|---|
| v6 small multi (default) | 18708 | ảạấầẩẫậắằẳẵặẻẽẹếềểễệỉịỏọốổỗộớờởỡợủụứừửữựỳỷỹỵ (44) |
| v5 latin | 503 | the same family plus ăơưĂƠƯ ĩ ũ ồ (53) |

So stacked/dot-below tone marks (ế, ộ, ạ, ụ, ợ ...) can never be output; the char is dropped or replaced.
Sample `vn_einvoice` (`s1_7_vn_einvoice.v1_clean`), truth vs OCR:

| truth | default v6 | latin v5 |
|---|---|---|
| Công ty TNHH Xuất nhập khẩu Thuỷ Tiên | `ông ty TNH Xut nhp khu Thu Tin` | `Công ty TNHH Xuåt nhp khu Thuý Tin` |
| HÓA ĐƠN GIÁ TRỊ GIA TĂNG | `HÓA ĐON GIÁ TR! GIA TĂNG` | `HÓA DON GIÁ TRI GIA TNG` |
| Mã số thuế: 0871359745 | `Mã s thu: 0871359745` | `Mã só thué: 0871359745` |
| Địa chỉ: Số 446 Trần Hưng Đạo, Phường Hải Châu, TP. Hồ Chí Minh | `Đa chi: S 446 Trn Hưng Đo, Phưng Hi Châu, TP. H Chí Minh` | `Da chi: Sδ 446 Trân Hung Đąo, Phuòng Hi Chu, TP. Hô Chí Minh` |
| Đơn vị tiền tệ: VND | `Đơn v tin t: VND` | `Don v tin t: VND` |

Aggregate over the 6 vn_einvoice docs (seller name, buyer name, seller address vs best-matching OCR line,
char similarity with exact accents): **default 0.852, latin v5 0.795**. Exact seller/buyer name match: 0/11 for both.
Digits, ASCII, ids, dates and amounts are fine (see section 4). Latin v5 hallucinates Greek/odd glyphs (`Sδ`, `Đąo`)
and is slower; the default is better on Vietnamese here. Plan implication: any accent-sensitive Vietnamese text
field (names, addresses) needs a fuzzy/accent-folded match against OCR, or a different recognizer (e.g. a
Vietnamese-trained rec model converted to ONNX, passed through `Rec.model_path` + `Rec.rec_keys_path`); numeric/ID
fields are what this baseline can rely on.

## 4. Quality (default v6 / latin v5): `inv/total/date` = 1 if found

Checks: invoice_number substring (or its digit string) in OCR text; `str(total)` (minor units, digits only) found
in the digit-only form of some line (`480,722.47` -> `48072247`); date = year, month, day numbers all appear as
digit runs, **or** month name (receipts print `October 1, 2025` / `26-Jul-2025`).

| doc | tier | default | latin5 |
|---|---|---|---|
| s1_0 commercial_invoice | clean | 1/1/1 | 1/1/1 |
| s1_1 vn_einvoice | camera | 1/1/1 | 0/1/1 |
| s1_2 vn_einvoice | scan | 1/1/1 | 1/1/1 |
| s1_3 receipt | scan | 1/1/1 | 1/1/1 |
| s1_4 receipt | clean | 1/1/1 | 1/1/1 |
| s1_5 commercial_invoice | scan | 1/1/1 | 1/1/1 |
| s1_6 receipt | camera | 1/1/1 | 1/1/1 |
| s1_7 vn_einvoice | clean | 1/1/1 | 1/1/1 |
| s2_0 commercial_invoice | camera | 1/1/1 | 0/1/1 |
| s2_1 receipt | camera | 1/1/1 | 1/1/1 |
| s2_2 vn_einvoice | camera | 1/1/1 | 1/1/1 |
| s2_3 commercial_invoice | clean | 1/1/1 | 1/1/1 |
| s2_4 receipt | scan | 1/1/1 | 1/1/1 |
| s2_5 vn_einvoice | clean | 1/1/1 | 1/1/1 |
| s2_6 commercial_invoice | scan | 1/1/1 | 1/1/1 |
| s2_7 vn_einvoice | scan | 1/1/1 | 1/1/0 |

Default: **16/16 on all three** fields (even camera tier). Latin v5: 14/16 invoice_number, 16/16 total, 15/16 date.
Caveat: the corpus is small and totals are checked by digit-substring, not by locating the "Total" row.
(My first-pass date check showed 2 false misses for receipts because they print month names; fixed above.)

## 5. Speed (CPU, 8 threads, default ORT settings; machine had other load, so noisy)

- Per doc, warm, default v6 small: 1.2 s (27-line receipt) to 4.7 s (88-line invoice); camera docs with 100+
  lines 3.5-4.1 s. Mean about 2.9 s, per-stage example (123 lines): det 0.4-0.6 s, cls 0.4-0.6 s, rec ~2-6 s
  (rec dominates, scales with line count).
- Latin v5 mobile: 1.5 to 7.4 s, mean about 4.2 s (slower despite the "mobile" label).
- First call includes lazy model loading: 10-20 s in probe runs (cold disk + session creation); construct
  `RapidOCR()` once per process and warm it with one dummy image.
- Plan budget: assume ~3 s/doc, up to ~7 s on dense pages; k=8 docs per round is about 25 s sequential.

## 6. Output ordering and row grouping

- **Not reliable reading order.** Lines come out in detector order, which is roughly top-to-bottom but with
  jitter within a row (two boxes on the same visual row can be in either order, e.g. y 58, 64, 56) and larger
  inversions on rotated docs: lines whose y-center is more than 10 px above the previous line: clean docs 0, scan/camera
  docs up to 34 per doc (s1_1: 34, s1_5: 23, s2_0: 21).
- Use `boxes` for geometry: y-center `= box[:,1].mean()`, x-left `= box[:,0].min()`, height `= box[:,1].max()-box[:,1].min()`.
  Sort by y then greedy-cluster rows and order by x (verified; it rebuilds sensible rows):

```python
def rows(o, tol=0.6):
    items = sorted((b[:,1].mean(), b[:,0].min(), b[:,1].max()-b[:,1].min(), t)
                   for b, t in zip(o.boxes, o.txts))
    out, cur = [], []
    for it in items:
        if cur and abs(it[0] - sum(c[0] for c in cur)/len(cur)) > tol*it[2]:
            out.append(cur); cur = []
        cur.append(it)
    out.append(cur)
    return [" ".join(c[3] for c in sorted(r, key=lambda c: c[1])) for r in out]
```
  Output on `s1_7`: `Mã số thuế: 0871359745 Số: 7609161`, `Địa chỉ: ... 06/08/2026` (left label, right value merged
  into one row). Camera-tier skew will need a larger `tol` or deskew; not tuned here.

## Recommendations for the plan

1. `pip install rapidocr onnxruntime`; pin versions (`rapidocr==3.10.1`, `onnxruntime==1.32.0`).
2. Default PP-OCRv6 small config is the better choice here: bundled (no download), faster, higher quality than latin v5.
3. Pass `bytes` straight in; guard against `txts is None`; sort/cluster by box y-center.
4. Treat Vietnamese accent text as lossy; rely on digits/ids/amounts/dates, fuzzy-match names.
5. Pin model paths and silence logging for deterministic offline miners.
