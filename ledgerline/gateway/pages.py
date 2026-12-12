"""The gateway's HTML pages. Every value that reaches a page goes through `esc` (spec §7: miner
strings are HTML-escaped on every page); the pages load no scripts and nothing off-site."""

from __future__ import annotations

import html
import json
from collections.abc import Mapping, Sequence
from typing import Any

from .inputs import MAX_SIDE, MAX_UPLOAD_BYTES

BANNER = ("Demo service on Bittensor testnet: do not upload sensitive documents (no IDs, bank "
          "statements, medical or personal records).")
PRIVACY = (
    "Your file is handled in memory and is never written to disk or to logs on this server. "
    "We keep only the time, the schema, the file's size, type and SHA-256, which miner answered "
    "and how long it took. Your IP address is held in memory for the hourly limit and is never "
    "stored. Photo metadata (EXIF, GPS) is removed and the image is scaled to at most "
    f"{MAX_SIDE} pixels before it leaves this server. The miner sends that image to its "
    "third-party vision-model API to read it, and keeps the extracted JSON (not the image) in "
    "memory for up to 30 minutes, so the same upload again is answered from memory.")
CSS = ("body{font:15px/1.5 system-ui,sans-serif;max-width:56rem;margin:1rem auto;padding:0 1rem}"
       ".banner{background:#fff3cd;border:1px solid #e0c25c;padding:.6rem .8rem}"
       "table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:.2rem .5rem;"
       "text-align:left}pre{background:#f6f6f6;padding:.6rem;overflow:auto}"
       ".err{color:#a00}code{background:#f0f0f0}")


def esc(x: Any) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def _num(x: Any, digits: int = 3) -> str:
    return "n/a" if x is None else esc(f"{x:.{digits}f}" if isinstance(x, float) else x)


def page(title: str, body: str) -> str:
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{esc(title)}</title>'
            f"<style>{CSS}</style></head><body><p class=\"banner\"><b>{esc(BANNER)}</b></p>"
            f"<h1>{esc(title)}</h1>{body}"
            '<p><a href="/">Upload</a> | <a href="/leaderboard">Leaderboard</a> | '
            '<a href="/rounds">Round logs and recompute</a></p></body></html>')


def upload_page(schema_ids: Sequence[str], miners: Sequence[Mapping[str, Any]],
                ip_per_hour: int) -> str:
    opts = "".join(f'<option value="{esc(s)}">{esc(s)}</option>' for s in schema_ids)
    rows = "".join(f"<tr><td><code>{esc(m['hotkey'])}</code></td><td>{_num(m['skill'])}</td>"
                   "</tr>" for m in miners)
    return page("Ledgerline document extraction", (
        "<p>Upload a photo (PNG or JPEG) or a one-page PDF of a receipt or invoice and get the "
        "fields back as JSON, read by a miner on the Ledgerline subnet.</p>"
        '<form method="post" action="/extract" enctype="multipart/form-data">'
        f'<p><label>Document type <select name="schema_id">{opts}</select></label></p>'
        '<p><input type="file" name="file" required '
        'accept="image/png,image/jpeg,application/pdf"></p>'
        '<p><button type="submit">Extract</button></p></form>'
        f"<p>Limits: {MAX_UPLOAD_BYTES // (1024 * 1024)} MB per file, one page, "
        f"{ip_per_hour} uploads per hour from one address, and a daily budget for the whole "
        "service.</p>"
        f"<h2>Privacy</h2><p>{esc(PRIVACY)}</p>"
        "<h2>Who answers</h2><p>Only the subnet operator's own miners (the trusted lane), the "
        "best published skill first. Skill comes from the validator's published rounds.</p>"
        f"<table><tr><th>Miner hotkey</th><th>Published skill</th></tr>{rows}</table>"
        "<h2>API</h2><p>With an API key (free daily quota):</p><pre>"
        + esc('curl -H "Authorization: Bearer $KEY" -H "Content-Type: image/jpeg" \\\n'
              '  --data-binary @photo.jpg \\\n'
              '  "http://HOST:8101/v1/extract?schema_id=receipt.v1"') + "</pre>"))


def _accuracy(ctx: Mapping[str, Any]) -> str:
    out = f"<h2>How accurate is this miner?</h2><p>{esc(ctx['basis'])}</p>"
    m = ctx.get("miner")
    if m is None:
        return out + "<p>No published round scores this miner yet.</p>"
    out += ("<table>"
            f"<tr><th>Published round</th><td>{_num(ctx['published_round'])} "
            f"(formula {esc(ctx['formula'])})</td></tr>"
            f"<tr><th>Skill</th><td>{_num(m['skill'])}</td></tr>"
            f"<tr><th>EMA on generated documents</th><td>{_num(m['ema_syn'])}</td></tr>"
            f"<tr><th>Rounds scored</th><td>{_num(m['rounds_scored'])}</td></tr>"
            f"<tr><th>Median latency (s)</th><td>{_num(m['median_latency_s'], 2)}</td></tr>"
            f"<tr><th>Latest round</th><td>{_num(m['latest_round_valid_docs'])} valid of "
            f"{_num(m['latest_round_docs'])} documents</td></tr></table>")
    s = ctx.get("schema")
    if s is None:
        return out + "<p>No published scores for this miner on this document type yet.</p>"
    fields = "".join(f"<tr><td><code>{esc(p)}</code></td><td>{_num(f['n'])}</td>"
                     f"<td>{_num(f['exact'], 2)}</td><td>{_num(f['mean_value'], 2)}</td></tr>"
                     for p, f in s["fields"].items())
    return out + (
        f"<p>On <code>{esc(s['schema_id'])}</code> in published rounds {_num(s['rounds'][0])} to "
        f"{_num(s['rounds'][-1])}: {_num(s['docs'])} documents, {_num(s['valid_docs'])} valid "
        f"answers, mean document accuracy {_num(s['mean_doc_acc'])}, line-item F1 "
        f"{_num(s['line_items_f1'])}.</p><p>Per field: how often the answer was exact, and the "
        "mean field value (+1 exact, down to -3 for a wrong critical field).</p>"
        "<table><tr><th>Field</th><th>Answers</th><th>Exact share</th><th>Mean value</th></tr>"
        f"{fields}</table>")


def result_page(schema_id: str, answer: Mapping[str, Any]) -> str:
    sb = answer["served_by"]
    conf = answer["confidence"]
    tried = "".join(f"<li><code>{esc(a['hotkey'])}</code>: {esc(a['outcome'])} "
                    f"({_num(a['latency_s'], 2)} s)</li>" for a in sb["attempts"])
    return page("Extraction result", (
        f"<p>Document type <code>{esc(schema_id)}</code>, answered by miner "
        f"<code>{esc(sb['hotkey'])}</code> (uid {_num(sb['uid'])}) in "
        f"{_num(sb['latency_s'], 2)} s.</p><p>Miners asked, in order:</p><ul>{tried}</ul>"
        "<h2>Extracted fields</h2><pre>"
        + esc(json.dumps(answer["result"], indent=2, ensure_ascii=False, sort_keys=True))
        + "</pre><h2>Confidence</h2>"
        + (f"<pre>{esc(json.dumps(conf, indent=2, sort_keys=True))}</pre>" if conf else
           "<p>The miner gave no per-field confidence.</p>")
        + _accuracy(answer["accuracy"])))


def error_page(status: int, code: str, detail: str) -> str:
    return page(f"Not extracted ({status})", f'<p class="err">{esc(detail)}</p>'
                f"<p>Reason code: <code>{esc(code)}</code></p>")
