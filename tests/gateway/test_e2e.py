"""Validator rounds on FakeChain -> published logs -> gateway -> real miner apps over ASGI.

The fleet: "star" scores best but is not on the trusted list (it would even accept the
gateway); "vlmb" is trusted and scores better than "vlm" but forgot to allowlist the gateway
(403); "vlm" is trusted and allowlists it. The gateway must try vlmb, fall back to vlm, and
never call star; its accuracy context must be vlm's numbers from the published logs.
"""

import asyncio
import io

import httpx
from PIL import Image

from ledgerline.gateway.accuracy import BookCache
from ledgerline.gateway.app import Gateway, create_gateway_app, identity_problem
from ledgerline.gateway.limits import IpLimiter, KeyStore, UsageLedger
from ledgerline.gateway.route import TrustedMiner
from ledgerline.validator.logs import leaderboard_rows, load_index, log_name, read_log


def upload_png():
    buf = io.BytesIO()
    Image.new("RGB", (900, 1200), "white").save(buf, "PNG")
    return buf.getvalue()


def test_gateway_routes_on_published_skill_within_the_trusted_lane_only(tmp_path, fleet):
    answer = fleet.truth
    b = {"vlm": fleet.Oracle(answer, fail_every=2), "vlmb": fleet.Oracle(answer),
         "star": fleet.Oracle(answer)}
    cfg = fleet.run_rounds(tmp_path, {"vlm": (2, 9102, b["vlm"], ("vali", "gw")),
                                      "vlmb": (3, 9103, b["vlmb"], ("vali",)),
                                      "star": (5, 9105, b["star"], ("vali", "gw"))})
    latest = max(int(i) for i in load_index(cfg.public_dir / "rounds"))
    log = read_log(cfg.public_dir / "rounds" / log_name(latest))
    assert log["skills"]["star"] > log["skills"]["vlm"]  # off-list scores best
    assert log["skills"]["vlmb"] > log["skills"]["vlm"]

    book = BookCache(cfg.public_dir, ["vlm", "vlmb"])
    assert identity_problem("vali", ["vlm", "vlmb"], book.get())  # the validator's hotkey
    assert identity_problem("gw", ["vlm", "vlmb"], book.get()) == ""
    trusted = (TrustedMiner("vlm", "http://127.0.0.1:9102"),
               TrustedMiner("vlmb", "http://127.0.0.1:9103"))
    gw = Gateway(trusted=trusted, book=book, keys=KeyStore(tmp_path / "gateway" / "keys.json"),
                 usage=UsageLedger(tmp_path / "gateway" / "usage.json", 50), ips=IpLimiter(10),
                 signer=fleet.signer, verify=fleet.verify, transport=fleet.router, timeout_s=5.0)
    key, _ = gw.keys.add("e2e", 5)

    async def call():
        t = httpx.ASGITransport(app=create_gateway_app(gw), client=("198.51.100.9", 1))
        async with httpx.AsyncClient(transport=t, base_url="http://gw") as c:
            return await c.post("/v1/extract?schema_id=receipt.v1", content=upload_png(),
                                headers={"authorization": f"Bearer {key}"})

    r = asyncio.run(call())
    assert r.status_code == 200, r.text
    j = r.json()
    assert [(a["hotkey"], a["outcome"]) for a in j["served_by"]["attempts"]] == [
        ("vlmb", "http_403"), ("vlm", "ok")]
    assert j["result"] == answer and j["served_by"]["uid"] == 2
    assert fleet.router.calls == [9103, 9102]  # star (9105): never
    assert b["star"].uploads == 0 and b["vlm"].uploads == 1
    row = next(x for x in leaderboard_rows(log) if x["hotkey"] == "vlm")
    acc = j["accuracy"]
    assert acc["published_round"] == latest and acc["formula"] == log["formula"]
    assert acc["miner"]["skill"] == round(row["skill"], 4)
    assert acc["miner"]["rounds_scored"] == row["rounds"]
    assert gw.usage.remaining() == 48  # the 403 attempt counts: it was a call
