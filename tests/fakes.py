"""Fake sr25519 and document fixtures shared by the end-to-end tests."""

import hashlib

import httpx

from ledgerline.gen.augment import TIERS
from ledgerline.gen.round import (
    FAMILIES,
    RenderedDoc,
    build_truth,
    doc_id,
    plan_round,
    truth_sha256,
)
from ledgerline.protocol.auth import AuthFailed
from ledgerline.protocol.signing import response_message

TRUTH: dict[bytes, dict] = {}


def make_docs(seed, tiers=TIERS, families=FAMILIES, n=4):
    out = []
    for p in plan_round(seed, n, tiers, families):
        truth = build_truth(p).truth
        did = doc_id(seed, p.doc_idx)
        img = b"img/" + did.encode()
        TRUTH[img] = truth
        out.append(RenderedDoc(did, p, truth, img, "image/png", hashlib.sha256(img).hexdigest(),
                               truth_sha256(truth)))
    return out


class KeyedSigner:
    """Fake sr25519: signatures bind hotkey + message (sha512); request headers carry a keyed
    sha512 over sender, receiver, path and body."""

    def __init__(self, hk):
        self.hotkey = hk

    def sign(self, message):
        return hashlib.sha512(self.hotkey.encode() + message).digest()

    def headers(self, *, path, body, receiver):
        mac = hashlib.sha512(self.hotkey.encode() + receiver.encode() + path.encode()
                             + body).hexdigest()
        return {"x-test-sender": self.hotkey, "x-test-receiver": receiver, "x-test-mac": mac}


class HeaderVerifier:
    def __init__(self, me):
        self.me = me

    def claimed_sender(self, headers):
        if headers.get("x-test-receiver") != self.me or not headers.get("x-test-sender"):
            raise AuthFailed("WrongReceiver")
        return headers["x-test-sender"]

    def verify(self, headers, body, *, path):
        sender = self.claimed_sender(headers)
        mac = hashlib.sha512(sender.encode() + self.me.encode() + path.encode()
                             + body).hexdigest()
        if headers.get("x-test-mac") != mac:
            raise AuthFailed("BadSignature")
        return sender


def verify(hk, rid, body, sig):
    return sig == "0x" + hashlib.sha512(hk.encode() + response_message(rid, body)).hexdigest()


class Router(httpx.AsyncBaseTransport):
    """Routes requests to ASGI apps by port; `.calls` records the ports asked, in order."""

    def __init__(self):
        self.apps, self.calls = {}, []

    async def handle_async_request(self, request):
        self.calls.append(request.url.port)
        return await self.apps[request.url.port].handle_async_request(request)
