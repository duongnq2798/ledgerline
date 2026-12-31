"""An OpenAI-compatible model server that costs nothing: standard library only, so that CI can run
it on a machine where nothing is installed yet.

    python3 tests/start/fake_model.py 18000

It answers every page of a schema with the truth of one sample page: exactly right for that page,
partly right for the others. The key is checked (`KEY`), and GET /calls says how many pages it was
asked for.
"""

from __future__ import annotations

import base64
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

KEY = "test-key-not-a-real-one"
MODEL = "fake-vision-1"
PAGES = json.loads((Path(__file__).resolve().parents[2] / "ledgerline" / "start" / "pages.json")
                   .read_text(encoding="utf-8"))


def answer(schema: str) -> dict:
    """The truth of the first sample page of this schema's family."""
    want = {"commercial_invoice": 135, "receipt": 730, "vn_einvoice": 691}[schema.split(".")[0]]
    row = next(p for p in PAGES if p["round"] == want and (want != 691 or p["doc_index"] == 3))
    return {**row["truth"], **({"service_charge": None} if schema == "receipt.v2" else {})}


class Handler(BaseHTTPRequestHandler):
    calls = 0

    def send(self, status: int, body: dict) -> None:
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path == "/calls":
            self.send(200, {"calls": Handler.calls})
        elif self.path == "/v1/models":
            self.send(200, {"data": [{"id": MODEL}]})
        else:
            self.send(404, {"error": {"message": "not here"}})

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        if self.headers.get("authorization") != f"Bearer {KEY}":
            return self.send(401, {"error": {"message": "wrong key"}})
        if body.get("model") != MODEL:
            return self.send(404, {"error": {"message": "no such model"}})
        text, image = body["messages"][1]["content"]
        schema = re.fullmatch(r"Extract this document as (\S+)\.", text["text"]).group(1)
        head, _, data = image["image_url"]["url"].partition(",")
        assert head in ("data:image/jpeg;base64", "data:image/png;base64") and base64.b64decode(data)
        Handler.calls += 1
        reply = json.dumps(answer(schema), ensure_ascii=False)
        return self.send(200, {"choices": [{"message": {"content": reply}}],
                               "usage": {"prompt_tokens": 2000, "completion_tokens": 500}})

    def log_message(self, *_a: object) -> None:
        pass


def serve(port: int) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    serve(int(sys.argv[1])).serve_forever()
