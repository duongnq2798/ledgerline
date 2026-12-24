import asyncio
import base64
import copy
import io
import json
import logging
import tempfile

import httpx
import pytest
from PIL import Image, PngImagePlugin

from ledgerline.gateway.accuracy import BookCache
from ledgerline.gateway.app import Gateway, create_gateway_app
from ledgerline.gateway.inputs import MAX_UPLOAD_BYTES
from ledgerline.gateway.limits import IpLimiter, KeyStore, UsageLedger

MARKER = b"LL-PRIVATE-MARKER-7f3a9c"


def png_with_marker(w=600, h=400):
    info = PngImagePlugin.PngInfo()
    info.add_text("Comment", MARKER.decode())
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, "PNG", pnginfo=info)
    return buf.getvalue() + MARKER  # and once more after IEND


def multipart(schema_id, data, filename="doc.png", boundary="b0undary"):
    b = boundary.encode()
    body = (b"--" + b + b'\r\nContent-Disposition: form-data; name="schema_id"\r\n\r\n'
            + schema_id.encode() + b"\r\n--" + b
            + b'\r\nContent-Disposition: form-data; name="file"; filename="' + filename.encode()
            + b'"\r\nContent-Type: application/octet-stream\r\n\r\n' + data + b"\r\n--" + b
            + b"--\r\n")
    return body, {"content-type": f"multipart/form-data; boundary={boundary}"}


class Env:
    def __init__(self, tmp_path, fleet, *, backends=None, ip_per_hour=100, daily_cap=100,
                 keyed_reserve=0, public_url="http://203.0.113.7:8100"):
        self.fleet, self.dir = fleet, tmp_path / "gateway"
        self.backends = backends or [fleet.Fixed(fleet.truth)]
        trusted = tuple(fleet.add(f"hk{k}", 9101 + k, b) for k, b in enumerate(self.backends))
        self.keys = KeyStore(self.dir / "keys.json")
        usage = UsageLedger(self.dir / "usage.json", daily_cap, keyed_reserve=keyed_reserve)
        self.gw = Gateway(trusted=trusted,
                          book=BookCache(tmp_path / "public", [m.hotkey for m in trusted]),
                          keys=self.keys, usage=usage,
                          ips=IpLimiter(ip_per_hour), signer=fleet.signer, verify=fleet.verify,
                          public_url=public_url, transport=fleet.router, timeout_s=5.0)
        self.app = create_gateway_app(self.gw)

    def call(self, method, url, ip="198.51.100.1", **kw):
        async def go():
            t = httpx.ASGITransport(app=self.app, client=(ip, 5555))
            async with httpx.AsyncClient(transport=t, base_url="http://gw") as c:
                return await c.request(method, url, **kw)
        return asyncio.run(go())

    def page(self, data, schema_id="receipt.v1", **kw):
        body, headers = multipart(schema_id, data)
        return self.call("POST", "/extract", content=body, headers=headers, **kw)

    def api(self, data, key, schema_id="receipt.v1", **kw):
        return self.call("POST", f"/v1/extract?schema_id={schema_id}", content=data,
                         headers={"authorization": f"Bearer {key}"}, **kw)


@pytest.fixture
def env(tmp_path, fleet):
    return Env(tmp_path, fleet)


def test_upload_page_has_the_banner_privacy_note_and_no_scripts(env):
    r = env.call("GET", "/")
    assert r.status_code == 200 and "do not upload sensitive documents" in r.text
    assert "never written to disk" in r.text and 'name="file"' in r.text
    assert 'value="receipt.v1"' in r.text and "<script" not in r.text
    assert r.text.index('value="receipt.v2"') < r.text.index('value="receipt.v1"')
    assert "schema_id=receipt.v2" in r.text  # the curl example shows the current schema
    assert r.headers["content-security-policy"].startswith("default-src 'none'")


def test_pages_cannot_be_framed_and_no_response_is_sniffed(env):
    for r in (env.call("GET", "/"), env.page(b"GIF89a" + b"\x00" * 64)):  # page, error page
        assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
        assert r.headers.get_list("x-content-type-options") == ["nosniff"]  # set once
    for r in (env.call("GET", "/health"), env.call("POST", "/v1/extract"),
              env.call("GET", "/rounds/x"), env.call("GET", "/rounds/7"),
              env.call("GET", "/no-such-page"), env.call("DELETE", "/health")):
        assert r.headers.get_list("x-content-type-options") == ["nosniff"], r.request.url


def test_page_upload_returns_the_answer_and_its_accuracy_basis(env):
    r = env.page(png_with_marker())
    assert r.status_code == 200, r.text
    assert env.fleet.truth["invoice_number"] in r.text
    assert "There is no ground truth for your upload" in r.text
    assert "No published round scores this miner yet" in r.text
    assert "do not upload sensitive documents" in r.text


def test_api_works_without_a_key_but_refuses_a_wrong_one(env):
    data = png_with_marker()
    r = env.api(data, "llk_" + "x" * 32)
    assert (r.status_code, r.json()["error"]) == (401, "api_key")
    assert env.call("POST", "/v1/extract?schema_id=receipt.v1", content=data,
                    headers={"authorization": "Basic eDp5"}).status_code == 401
    assert env.fleet.router.calls == []
    r = env.call("POST", "/v1/extract?schema_id=receipt.v1", content=data)
    assert r.status_code == 200 and r.json()["result"] == env.fleet.truth


def test_api_with_a_key_returns_json(env):
    data = png_with_marker()
    key, kid = env.keys.add("judge", 5)
    r = env.api(data, key)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["result"] == env.fleet.truth and j["confidence"] == {}
    assert j["served_by"]["hotkey"] == "hk0" and j["served_by"]["attempts"][0]["outcome"] == "ok"
    assert j["accuracy"]["basis"].startswith("There is no ground truth")
    assert j["upload"]["bytes"] == len(data) and len(j["upload"]["sha256"]) == 64
    assert "do not upload sensitive documents" in j["notice"]
    assert env.gw.usage.key_used(kid) == 1


@pytest.mark.parametrize("data,status,code", [
    (b"\x00\x00\x00\x18ftypheic" + b"\x00" * 64, 415, "heic"),
    (b"GIF89a" + b"\x00" * 64, 415, "unsupported_type"),
    (b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, 422, "undecodable"),
])
def test_bad_uploads_never_reach_a_miner(env, data, status, code):
    key, _ = env.keys.add("judge", 50)
    r = env.api(data, key)
    assert (r.status_code, r.json()["error"]) == (status, code)
    assert env.fleet.router.calls == [] and env.gw.usage.remaining() == 100
    assert env.gw.inflight == 0


def test_oversize_uploads_are_refused_before_reading(env):
    key, _ = env.keys.add("judge", 50)
    r = env.api(b"\x89PNG\r\n\x1a\n" + b"\x00" * MAX_UPLOAD_BYTES, key)
    assert (r.status_code, r.json()["error"]) == (413, "too_large")
    r = env.page(b"\xff\xd8\xff" + b"\x00" * MAX_UPLOAD_BYTES)
    assert r.status_code == 413 and env.fleet.router.calls == []
    assert env.gw.inflight == 0


def test_unknown_schema_is_422_and_escaped(env):
    r = env.page(png_with_marker(), schema_id="<script>alert(1)</script>")
    assert r.status_code == 422 and "<script>alert" not in r.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in r.text and env.fleet.router.calls == []
    assert env.gw.inflight == 0


def test_miner_strings_are_escaped_on_the_result_page(tmp_path, fleet):
    evil = copy.deepcopy(fleet.truth)
    evil["seller"]["name"] = '<img src=x onerror="alert(1)"><script>alert(2)</script>'
    e = Env(tmp_path, fleet, backends=[fleet.Fixed(evil)])
    r = e.page(png_with_marker())
    assert r.status_code == 200, r.text
    assert "<script>alert" not in r.text and "<img src=x" not in r.text
    assert "&lt;script&gt;alert(2)&lt;/script&gt;" in r.text


def test_per_ip_rate_limit(tmp_path, fleet):
    e = Env(tmp_path, fleet, ip_per_hour=2)
    assert [e.page(png_with_marker()).status_code for _ in range(3)] == [200, 200, 429]
    assert e.page(png_with_marker(), ip="198.51.100.2").status_code == 200
    assert len(fleet.router.calls) == 3 and e.gw.inflight == 0


def test_a_refusal_that_is_not_the_clients_doing_costs_none_of_its_hour(tmp_path, fleet):
    e = Env(tmp_path, fleet, ip_per_hour=1)
    e.gw.inflight = e.gw.max_inflight  # busy before the upload
    assert [e.page(png_with_marker()).status_code for _ in range(3)] == [503] * 3
    e.gw.inflight = 0

    async def fills_up_meanwhile():
        yield png_with_marker()
        e.gw.inflight = e.gw.max_inflight

    r = e.call("POST", "/v1/extract?schema_id=receipt.v1", content=fills_up_meanwhile())
    assert (r.status_code, r.json()["error"]) == (503, "busy")  # busy after the upload
    e.gw.inflight = 0
    assert [e.page(png_with_marker()).status_code for _ in range(2)] == [200, 429]


def test_another_sites_page_cannot_spend_its_visitors_extractions(tmp_path, fleet):
    e = Env(tmp_path, fleet, ip_per_hour=1)
    url = "/v1/extract?schema_id=receipt.v1"
    for origin in ("http://evil.example", "null", ""):
        r = e.call("POST", url, content=png_with_marker(), headers={"origin": origin})
        assert (r.status_code, r.json()["error"]) == (403, "cross_site")
        r = e.call("POST", "/extract", content=b"", headers={"origin": origin})
        assert r.status_code == 403
    assert fleet.router.calls == []
    # The gateway's own page. Its referrer policy makes browsers send its real origin, not "null".
    assert e.call("GET", "/").headers["referrer-policy"] == "same-origin"
    r = e.call("POST", url, content=png_with_marker(), headers={"origin": "http://gw"})
    assert r.status_code == 200


def test_the_sites_key_limits_each_visitor_and_spends_the_anonymous_share(tmp_path, fleet):
    e = Env(tmp_path, fleet, ip_per_hour=1, daily_cap=4, keyed_reserve=2)
    key, kid = e.keys.add("site", 5, site=True)

    def visit(visitor):
        return e.call("POST", "/v1/extract?schema_id=receipt.v1", content=png_with_marker(),
                      headers={"authorization": f"Bearer {key}", **visitor})

    a, b, c = ({"x-ledgerline-visitor": ch * 64} for ch in "abc")
    for bad in ({}, {"x-ledgerline-visitor": "A" * 64}, {"x-ledgerline-visitor": "198.51.100.9"}):
        r = visit(bad)
        assert (r.status_code, r.json()["error"]) == (400, "bad_visitor")
    assert visit(a).status_code == 200
    r = visit(a)
    assert (r.status_code, r.json()["error"]) == (429, "ip_rate")
    assert visit(b).status_code == 200  # same server address, another visitor
    r = visit(c)
    assert (r.status_code, r.json()["error"]) == (503, "daily_cap")  # the keyed reserve is kept
    assert e.gw.usage.key_used(kid) == 0 and e.gw.usage.remaining() == 2


def test_only_the_sites_key_may_name_a_visitor(tmp_path, fleet):
    e = Env(tmp_path, fleet, ip_per_hour=1)
    key, _ = e.keys.add("judge", 5)
    for headers, want in (({"authorization": f"Bearer {key}"}, 200), ({}, 429)):
        r = e.call("POST", "/v1/extract?schema_id=receipt.v1", content=png_with_marker(),
                   headers={**headers, "x-ledgerline-visitor": "d" * 64})
        assert r.status_code == want


def test_slow_uploads_do_not_hold_the_extraction_slots(env):
    async def go():
        release = asyncio.Event()

        async def slow():
            yield png_with_marker()
            await release.wait()

        t = httpx.ASGITransport(app=env.app, client=("198.51.100.1", 5555))
        async with httpx.AsyncClient(transport=t, base_url="http://gw") as c:
            url = "/v1/extract?schema_id=receipt.v1"
            stalled = [asyncio.create_task(c.post(url, content=slow())) for _ in range(3)]
            while env.gw.reading < 3:
                await asyncio.sleep(0.01)
            normal = await c.post(url, content=png_with_marker())
            env.gw.max_reading = 3
            refused = await c.post(url, content=png_with_marker())
            env.gw.max_inflight = 3
            release.set()
            return normal, refused, await asyncio.gather(*stalled)

    normal, refused, stalled = asyncio.run(go())
    assert normal.status_code == 200
    assert (refused.status_code, refused.json()["error"]) == (503, "busy")
    assert [r.status_code for r in stalled] == [200] * 3
    assert env.gw.reading == env.gw.inflight == 0


def test_key_quota_and_daily_cap(tmp_path, fleet):
    e = Env(tmp_path, fleet, daily_cap=3)
    k1, _ = e.keys.add("one", 1)
    k2, _ = e.keys.add("two", 10)
    assert e.api(png_with_marker(), k1).status_code == 200
    r = e.api(png_with_marker(), k1)
    assert (r.status_code, r.json()["error"]) == (429, "key_quota")
    assert e.api(png_with_marker(), k2).status_code == 200
    assert e.page(png_with_marker()).status_code == 200
    r = e.api(png_with_marker(), k2)
    assert (r.status_code, r.json()["error"]) == (503, "daily_cap")
    assert len(fleet.router.calls) == 3 and e.gw.inflight == 0


def test_page_uploads_stop_at_their_share_and_api_keys_keep_working(tmp_path, fleet):
    e = Env(tmp_path, fleet, daily_cap=4, keyed_reserve=2,
            backends=[fleet.Fails(), fleet.Fixed(fleet.truth)])  # every answer costs 2 calls
    key, _ = e.keys.add("judge", 10)
    assert e.page(png_with_marker()).status_code == 200  # calls 1-2: the anonymous share
    r = e.page(png_with_marker())
    assert r.status_code == 503 and "daily_cap" in r.text and "API key still work" in r.text
    assert e.call("GET", "/health").json()["budget_left_today"] == 2  # the total left
    assert e.api(png_with_marker(), key).status_code == 200  # calls 3-4: the reserve
    r = e.api(png_with_marker(), key)
    assert (r.status_code, r.json()["error"]) == (503, "daily_cap")
    assert "used up; it resets" in r.json()["detail"]
    assert len(fleet.router.calls) == 4 == e.gw.usage.calls and e.gw.inflight == 0


def test_an_anonymous_fallback_never_spends_the_reserve(tmp_path, fleet):
    e = Env(tmp_path, fleet, daily_cap=3, keyed_reserve=2,
            backends=[fleet.Fails(), fleet.Fixed(fleet.truth)])
    r = e.page(png_with_marker())  # call 1 fails; the fallback would be call 2: reserved
    assert r.status_code == 503 and "API key still work" in r.text
    assert len(fleet.router.calls) == 1 and e.gw.usage.remaining() == 2


def test_busy_gateway_is_503(env):
    env.gw.inflight = env.gw.max_inflight
    r = env.page(png_with_marker())
    assert r.status_code == 503 and "busy" in r.text and env.fleet.router.calls == []
    assert env.gw.inflight == env.gw.max_inflight  # refused before it took a slot


def test_fallback_and_no_answer(tmp_path, fleet):
    e = Env(tmp_path, fleet, backends=[fleet.Fails(), fleet.Fixed(fleet.truth)])
    key, _ = e.keys.add("judge", 10)
    j = e.api(png_with_marker(), key).json()
    assert j["served_by"]["hotkey"] == "hk1"
    assert [a["outcome"] for a in j["served_by"]["attempts"]] == ["http_500", "ok"]
    assert e.gw.usage.remaining() == 98  # a fallback is a second paid call
    e2 = Env(tmp_path / "2", fleet, backends=[fleet.Fails()])
    r = e2.page(png_with_marker())
    assert r.status_code == 502 and "no trusted miner" in r.text
    assert e.gw.inflight == 0 and e2.gw.inflight == 0


def test_upload_bytes_never_touch_disk_or_logs(tmp_path, fleet, monkeypatch, caplog):
    spool = tmp_path / "tmpdir"
    spool.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(spool))
    caplog.set_level(logging.DEBUG)
    backend = fleet.Fixed(fleet.truth)
    e = Env(tmp_path, fleet, backends=[backend])
    key, _ = e.keys.add("judge", 10)
    data = png_with_marker()
    big = data + b"\x00" * (2 * 1024 * 1024)  # over Starlette's 1 MiB spool threshold
    assert e.page(big).status_code == 200 and e.api(data, key).status_code == 200
    forms = [MARKER, MARKER.hex().encode(), base64.b64encode(MARKER)]
    for p in tmp_path.rglob("*"):
        if p.is_file():
            content = p.read_bytes()
            assert not any(f in content for f in forms), p
    assert list(spool.iterdir()) == []
    assert not any(f.decode() in caplog.text for f in forms)
    assert key not in caplog.text and "198.51.100.1" not in caplog.text
    assert all(MARKER not in job.image for job in backend.jobs)  # metadata stripped
    lines = [json.loads(r.getMessage()[len("gateway "):]) for r in caplog.records
             if r.name == "ledgerline.gateway" and r.getMessage().startswith("gateway {")]
    assert [ln["status"] for ln in lines] == [200, 200]
    assert lines[1]["miner"] == "hk0" and lines[1]["bytes"] == len(data)


def test_links_go_to_the_public_log_server(env, tmp_path, fleet):
    r = env.call("GET", "/rounds/7")
    assert r.status_code == 307
    assert r.headers["location"] == "http://203.0.113.7:8100/rounds/round-000007.html"
    assert env.call("GET", "/leaderboard").headers["location"] == "http://203.0.113.7:8100/"
    assert env.call("GET", "/health").json()["budget_left_today"] == 100
    bare = Env(tmp_path / "bare", fleet, public_url="")
    assert bare.call("GET", "/leaderboard").status_code == 404
    assert env.call("GET", "/docs").status_code == 404


def test_a_bad_round_number_is_a_404_without_a_traceback(env, caplog):
    caplog.set_level(logging.DEBUG)
    for path in ["/rounds/" + "9" * 5000, "/rounds/1234567890", "/rounds/-1", "/rounds/1e3",
                 "/rounds/%2e%2e", "/rounds/٣", "/rounds/7?x=1%00"]:
        r = env.call("GET", path)
        assert r.status_code == (307 if path.startswith("/rounds/7") else 404), path
    assert "Traceback" not in caplog.text
    assert not [rec for rec in caplog.records if rec.levelno >= logging.WARNING]
    assert env.call("GET", "/rounds/123456789").headers["location"].endswith(
        "/rounds/round-123456789.html")


def test_unreadable_key_store_is_503_without_echoing_the_key(env):
    env.dir.mkdir(parents=True, exist_ok=True)
    (env.dir / "keys.json").write_text("{garbage", encoding="utf-8")
    key = "llk_" + "y" * 32
    r = env.api(png_with_marker(), key)
    assert (r.status_code, r.json()["error"]) == (503, "keys_unavailable")
    assert key not in r.text and env.fleet.router.calls == []
    assert env.call("GET", "/").status_code == 200  # the page takes no key
    assert env.gw.inflight == 0


def wide_png():
    buf = io.BytesIO()
    Image.new("RGB", (900, 100), "white").save(buf, "PNG")
    return buf.getvalue()


def many_scans_jpeg():
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (200, 120, 40)).save(buf, "JPEG", progressive=True)
    data = buf.getvalue()
    k, eoi = data.rindex(b"\xff\xda"), data.rindex(b"\xff\xd9")
    return data[:eoi] + data[k:eoi] * 100 + data[eoi:]


@pytest.mark.parametrize("data,status,code", [
    (wide_png(), 422, "bad_aspect"),
    (many_scans_jpeg(), 422, "jpeg_structure"),
    (b"%PDF-1.4\n" + b"\x00" * 64, None, None),  # pdf_unavailable (415) or pdf_unreadable (422)
])
def test_every_intake_code_reaches_the_api_and_the_page(env, data, status, code):
    key, _ = env.keys.add("judge", 50)
    r = env.api(data, key)
    p = env.page(data)
    assert r.status_code == p.status_code and r.json()["error"] in p.text
    if code:
        assert (r.status_code, r.json()["error"]) == (status, code)
    else:
        assert (r.status_code, r.json()["error"]) in {(415, "pdf_unavailable"),
                                                      (422, "pdf_unreadable")}
    assert env.fleet.router.calls == [] and env.gw.inflight == 0
