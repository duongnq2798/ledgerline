"""Connection guards for the gateway's uvicorn server (final review I1).

uvicorn 0.56 with h11 counts every open connection toward `limit_concurrency` (256 here), and
it arms its keep-alive timeout only after a response. A client that opens connections and
never sends a byte, trickles a request head a byte at a time, or sends requests and never reads
the replies (asyncio then pauses writing and uvicorn waits on a drain, with no timer running),
holds them for as long as it likes. Once 256 are held, every real request gets a 503, and the
per-IP extraction limiter never sees such connections.
`GuardedH11Protocol` (uvicorn's `http=`) adds three limits:
- Wait timer: the client gets HEAD_TIMEOUT_S to send what the server waits for, and the
  connection is closed when the timer runs out. Partial data never resets it. It runs from the
  connection opening, or from the first byte of a later request on a kept-alive connection,
  until that request's head is complete. It also runs from a response that went out before its
  request body was read (a 401, a 413), until the connection closes: uvicorn discards the rest
  of that body, and the first byte of it cancels the keep-alive timer, so nothing else would
  ever close the connection.
- At most MAX_CONN_PER_IP connections are open from one client address (the transport's peer:
  proxy headers are off). One over the cap is closed at once, before anything is read.
- Write-stall timer: when asyncio pauses writing (the client is not reading and the buffers are
  full), the client gets WRITE_STALL_S to drain them. Resuming cancels the timer; if it runs out
  the connection is aborted (not closed: a close would wait to flush what the client never
  reads). The transport's write high-water mark is 0, so any byte the kernel will not take
  counts as paused, and the timer also covers a connection uvicorn is already closing (a close
  waits for a non-empty buffer forever, and connection_lost would never run).
All three values are read when they are used, so tests can lower them.

This hooks H11Protocol.connection_made, data_received, on_response_complete, pause_writing,
resume_writing and connection_lost. uvicorn is pinned (deploy/requirements.lock.txt); a
version bump must re-read them.
"""

from __future__ import annotations

import asyncio

import h11
from uvicorn.protocols.http.h11_impl import H11Protocol

HEAD_TIMEOUT_S = 10.0
WRITE_STALL_S = 10.0
MAX_CONN_PER_IP = 16

# client address -> open connections. One process, one event loop: only the loop touches it.
open_per_ip: dict[str, int] = {}


class GuardedH11Protocol(H11Protocol):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._wait_timer: asyncio.TimerHandle | None = None
        self._stall_timer: asyncio.TimerHandle | None = None  # separate from _wait_timer
        self._ip: str | None = None  # set while this connection is counted in open_per_ip

    def connection_made(self, transport: asyncio.Transport) -> None:  # type: ignore[override]
        super().connection_made(transport)
        ip = self.client[0] if self.client else ""
        if open_per_ip.get(ip, 0) >= MAX_CONN_PER_IP:
            transport.abort()  # over the cap: closed at once, nothing read
            return
        open_per_ip[ip] = open_per_ip.get(ip, 0) + 1
        self._ip = ip
        transport.set_write_buffer_limits(high=0)  # pause on any unsent byte (see docstring)
        self._arm()

    # uvicorn starts a new RequestResponseCycle (self.cycle) for each complete request head.

    def data_received(self, data: bytes) -> None:
        if self._wait_timer is None and self.conn.their_state is h11.IDLE:
            self._arm()  # the first byte of a new request on a kept-alive connection
        cycle = self.cycle
        super().data_received(data)
        if self.cycle is not cycle:
            self._cancel()  # a complete request head arrived

    def on_response_complete(self) -> None:
        cycle = self.cycle
        super().on_response_complete()  # may start a pipelined request already buffered
        if self.cycle is not cycle:
            self._cancel()
        elif self.conn.their_state is h11.SEND_BODY and not self.transport.is_closing():
            self._arm()  # answered before its body was read: finish sending, then close

    def pause_writing(self) -> None:
        super().pause_writing()
        if self._stall_timer is None:
            self._stall_timer = self.loop.call_later(WRITE_STALL_S, self._stalled)

    def resume_writing(self) -> None:
        super().resume_writing()
        self._cancel_stall()

    def connection_lost(self, exc: Exception | None) -> None:
        self._cancel()
        self._cancel_stall()
        if self._ip is not None:
            ip, self._ip = self._ip, None
            if open_per_ip.get(ip, 0) > 1:
                open_per_ip[ip] -= 1
            else:
                open_per_ip.pop(ip, None)
        super().connection_lost(exc)

    def _arm(self) -> None:
        self._cancel()
        self._wait_timer = self.loop.call_later(HEAD_TIMEOUT_S, self._timed_out)

    def _cancel(self) -> None:
        if self._wait_timer is not None:
            self._wait_timer.cancel()
            self._wait_timer = None

    def _timed_out(self) -> None:
        self._wait_timer = None
        if not self.transport.is_closing():
            self.transport.close()

    def _cancel_stall(self) -> None:
        if self._stall_timer is not None:
            self._stall_timer.cancel()
            self._stall_timer = None

    def _stalled(self) -> None:
        self._stall_timer = None
        self.transport.abort()  # close() would wait to flush a buffer the client never reads
