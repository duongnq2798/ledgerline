"""The gateway's connection guards on a real uvicorn server (final review I1)."""

import contextlib
import socket
import threading
import time

import pytest
import uvicorn

from ledgerline.gateway import app as app_module
from ledgerline.gateway import conn
from ledgerline.gateway.accuracy import BookCache
from ledgerline.gateway.app import Gateway, create_gateway_app
from ledgerline.gateway.limits import IpLimiter, KeyStore, UsageLedger

ATTACKER, VISITOR = "127.0.0.2", "127.0.0.1"
CLIENTS = []  # every client socket a test opens; closed at teardown whatever happened


@pytest.fixture
def serve(tmp_path, monkeypatch):
    """serve(limit_concurrency=256) -> port: the gateway app on uvicorn with GuardedH11Protocol,
    in a thread; a 0.5 s head timeout and 3 connections per address. Stopped at teardown."""
    monkeypatch.setattr(conn, "HEAD_TIMEOUT_S", 0.5)
    monkeypatch.setattr(conn, "MAX_CONN_PER_IP", 3)
    gw = Gateway(trusted=(), book=BookCache(tmp_path / "public", []),
                 keys=KeyStore(tmp_path / "keys.json"),
                 usage=UsageLedger(tmp_path / "usage.json", 5), ips=IpLimiter(10),
                 signer=None, verify=None)
    running = []

    def start(limit_concurrency=256):
        sock = socket.socket()
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 8192)  # accepted sockets inherit it:
        sock.bind(("127.0.0.1", 0))  # no autotuning: buffers fill alike everywhere
        cfg = uvicorn.Config(create_gateway_app(gw), log_level="warning", access_log=False,
                             proxy_headers=False, server_header=False, lifespan="off",
                             limit_concurrency=limit_concurrency, timeout_keep_alive=5,
                             http=conn.GuardedH11Protocol, ws="none")
        srv = uvicorn.Server(cfg)
        th = threading.Thread(target=srv.run, kwargs={"sockets": [sock]}, daemon=True)
        th.start()
        running.append((srv, th, sock))
        deadline = time.monotonic() + 10
        while not srv.started:
            assert th.is_alive() and time.monotonic() < deadline, "uvicorn did not start"
            time.sleep(0.01)
        return sock.getsockname()[1]

    yield start
    while CLIENTS:
        CLIENTS.pop().close()
    for srv, th, sock in running:
        srv.should_exit = True
        th.join(10)
        sock.close()
        assert not th.is_alive()
    assert conn.open_per_ip == {}


def connect(port, src, rcvbuf=None):
    """A client socket bound to `src`. `rcvbuf` is set before connect(), so the SYN advertises a
    small window (Linux never shrinks a window it has advertised)."""
    s = socket.socket()
    CLIENTS.append(s)
    if rcvbuf:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, rcvbuf)
    s.bind((src, 0))
    s.connect(("127.0.0.1", port))
    return s


def closed_within(s, seconds):
    """True once the server has closed `s` (EOF or reset), False if still open after
    `seconds`."""
    s.settimeout(seconds)
    try:
        return s.recv(1) == b""
    except TimeoutError:
        return False
    except OSError:  # reset or aborted
        return True


def status(port, src=VISITOR):
    with contextlib.closing(connect(port, src)) as s:
        s.settimeout(5)
        s.sendall(b"GET /health HTTP/1.1\r\nHost: gw\r\nConnection: close\r\n\r\n")
        return int(s.recv(64).split(b" ")[1])


def test_silent_connections_are_closed_after_the_head_timeout(serve):
    port = serve()
    socks = [connect(port, ATTACKER) for _ in range(3)]
    t = time.monotonic()
    assert all(closed_within(s, 3.0) for s in socks)
    assert 0.3 < time.monotonic() - t < 2.5
    for s in socks:
        s.close()


def test_a_trickled_request_head_is_closed_although_it_keeps_sending(serve):
    port = serve()
    s = connect(port, ATTACKER)
    s.sendall(b"GET /health HTTP/1.1\r\nHost: gw\r\n")
    t, gone = time.monotonic(), False
    while not gone and time.monotonic() - t < 3.0:
        try:
            s.sendall(b"X-Slow: 1\r\n")  # a header line every 50 ms, never the blank line
        except OSError:
            break
        gone = closed_within(s, 0.05)
    assert 0.3 < time.monotonic() - t < 2.5
    s.close()


def test_a_trickled_body_after_an_early_refusal_is_closed(serve):
    """The API refuses a wrong key (401) before it reads the body; uvicorn discards the rest, and its own
    keep-alive timer is cancelled by the next byte, so the guard must close the connection."""
    port = serve()
    s = connect(port, ATTACKER)
    s.sendall(b"POST /v1/extract HTTP/1.1\r\nHost: gw\r\n"
              b"Authorization: Bearer wrong\r\nContent-Length: 100000\r\n\r\nx")
    s.settimeout(5)
    assert s.recv(12).startswith(b"HTTP/1.1 401")
    t, gone = time.monotonic(), False
    while not gone and time.monotonic() - t < 3.0:
        try:
            s.sendall(b"x")
        except OSError:
            break
        gone = closed_within(s, 0.05)
    assert time.monotonic() - t < 2.5
    s.close()


def test_a_trickled_upload_without_a_key_is_refused_at_the_read_deadline(serve, monkeypatch):
    port = serve()
    monkeypatch.setattr(app_module, "READ_DEADLINE_S", 0.5)
    s = connect(port, ATTACKER)
    s.sendall(b"POST /v1/extract?schema_id=receipt.v1 HTTP/1.1\r\nHost: gw\r\n"
              b"Content-Length: 100000\r\n\r\nx")
    t, head = time.monotonic(), b""
    s.settimeout(0.05)
    while not head and time.monotonic() - t < 3.0:
        s.sendall(b"x")
        with contextlib.suppress(TimeoutError):
            head = s.recv(12)
    assert head.startswith(b"HTTP/1.1 408")
    assert 0.3 < time.monotonic() - t < 2.5
    s.close()


def test_the_connection_over_the_per_address_cap_is_closed_at_once(serve, monkeypatch):
    port = serve()
    monkeypatch.setattr(conn, "HEAD_TIMEOUT_S", 5.0)  # only the cap closes anything here
    held = [connect(port, ATTACKER) for _ in range(3)]
    assert not any(closed_within(s, 0.1) for s in held)
    t = time.monotonic()
    extra = connect(port, ATTACKER)
    assert closed_within(extra, 2.0) and time.monotonic() - t < 1.0
    assert not any(closed_within(s, 0.05) for s in held)
    assert status(port, VISITOR) == 200  # another address is not affected
    held.pop().close()  # one slot frees up for the attacker's address
    deadline = time.monotonic() + 2
    while conn.open_per_ip.get(ATTACKER) != 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert status(port, ATTACKER) == 200
    for s in [*held, extra]:
        s.close()


def test_health_answers_while_idle_connections_are_open_and_after_they_go(serve, monkeypatch):
    port = serve(limit_concurrency=8)
    monkeypatch.setattr(conn, "HEAD_TIMEOUT_S", 2.0)
    mine = [connect(port, VISITOR) for _ in range(2)]  # up to the cap with the request
    assert status(port, VISITOR) == 200
    idle = [connect(port, f"127.0.0.{k}") for k in (2, 3, 4) for _ in range(3)]
    time.sleep(0.2)
    assert status(port, "127.0.0.5") == 503  # 11 open >= 8: uvicorn's own limit refuses
    assert all(closed_within(s, 4.0) for s in idle + mine)  # the head timeout frees them
    assert status(port, "127.0.0.5") == 200
    for s in idle + mine:
        s.close()
    deadline = time.monotonic() + 2
    while conn.open_per_ip and time.monotonic() < deadline:
        time.sleep(0.01)
    assert conn.open_per_ip == {} and status(port, VISITOR) == 200


GET_PAGE = b"GET / HTTP/1.1\r\nHost: gw\r\n\r\n"
GET_LAST = b"GET / HTTP/1.1\r\nHost: gw\r\nConnection: close\r\n\r\n"


@pytest.fixture
def pauses(monkeypatch):
    """A list that gets one item per pause_writing call on a guarded connection."""
    calls = []
    real = conn.GuardedH11Protocol.pause_writing
    monkeypatch.setattr(conn.GuardedH11Protocol, "pause_writing",
                        lambda self: (calls.append(1), real(self))[1])
    return calls


def flood_until_reset(s, request, limit):
    """Send `request` again and again on a non-blocking socket, never reading. Returns seconds
    from the first refused send (buffers full) to the reset, or None if the connection is still
    open `limit` seconds after that (or nothing was refused within 30 s)."""
    s.setblocking(False)
    full_at, start = None, time.monotonic()
    while time.monotonic() - start < 30:
        try:
            s.send(request)  # a small request goes whole or not at all
        except BlockingIOError:
            full_at = full_at or time.monotonic()
            time.sleep(0.01)
        except OSError:  # reset or aborted by the server
            return time.monotonic() - full_at if full_at else 0.0
        if full_at and time.monotonic() - full_at > limit:
            return None
    return None


def test_a_client_that_never_reads_is_aborted_after_the_write_stall(serve, monkeypatch, pauses):
    port = serve()
    monkeypatch.setattr(conn, "WRITE_STALL_S", 0.5)
    s = connect(port, ATTACKER, rcvbuf=4096)
    took = flood_until_reset(s, GET_PAGE, 5.0)
    assert took is not None, "the server never gave up on a client that does not read"
    assert pauses, "the abort did not come from the write-stall timer"
    s.close()
    assert status(port, VISITOR) == 200
    deadline = time.monotonic() + 2
    while conn.open_per_ip and time.monotonic() < deadline:
        time.sleep(0.01)
    assert conn.open_per_ip == {}


def test_a_closing_connection_with_unread_replies_is_still_aborted(serve, monkeypatch, pauses):
    """The replies overfill the kernel buffers by less than 64 KiB: without a zero
    high-water mark nothing pauses, uvicorn closes after the last reply and the close would wait
    for a buffer the client never reads, for ever."""
    port = serve()
    monkeypatch.setattr(conn, "WRITE_STALL_S", 0.5)
    s = connect(port, ATTACKER, rcvbuf=4096)
    s.settimeout(10)
    s.sendall(GET_PAGE * 19 + GET_LAST)  # 20 replies of 3 KB: past the kernel buffers, under 64 KiB
    deadline = time.monotonic() + 8
    gone = False
    while not gone and time.monotonic() < deadline:
        time.sleep(0.1)
        gone = not conn.open_per_ip
    assert pauses, "writing never paused"
    assert gone, "the connection was never released"
    s.close()
    assert status(port, VISITOR) == 200


def test_a_slow_client_that_does_read_gets_every_response(serve, monkeypatch, pauses):
    port = serve()
    monkeypatch.setattr(conn, "WRITE_STALL_S", 3.0)
    n = 1500
    s = connect(port, ATTACKER, rcvbuf=4096)
    payload = GET_PAGE * (n - 1) + GET_LAST
    sender = threading.Thread(target=s.sendall, args=(payload,), daemon=True)
    sender.start()
    deadline = time.monotonic() + 20
    while not pauses and time.monotonic() < deadline:  # wait until the server's writes stall
        time.sleep(0.01)
    assert pauses, "the server never pauses writing: the test does not exercise the timer"
    time.sleep(0.5)  # still not reading, but for less than the limit
    s.settimeout(10)
    got = b""
    while chunk := s.recv(1 << 16):  # reads to EOF (the last request closes the connection)
        got += chunk
    sender.join(10)
    assert got.count(b"HTTP/1.1 200") == n
    s.close()
