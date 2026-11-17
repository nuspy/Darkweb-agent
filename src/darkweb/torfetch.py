"""The fetch that goes over Tor: a SOCKS5 connection to the local Tor port, the onion name given to Tor to resolve (never resolved here), one HTTP GET, a size cap, no redirect followed and no
cookie kept. It refuses everything that is not an onion address before a socket is opened. Standard library only."""
from __future__ import annotations

import http.client
import socket
import struct
from typing import Callable, Tuple
from urllib.parse import urlsplit

from darkweb.tor import SOCKS_PORT, require_onion

MAX_BYTES = 2_000_000
AGENT = "Mozilla/5.0 (Windows NT 10.0; rv:128.0) Gecko/20100101 Firefox/128.0"


class SocksError(OSError):
    pass


_REPLIES = {1: "general failure", 2: "not allowed", 3: "network unreachable", 4: "host unreachable", 5: "connection refused", 6: "TTL expired", 7: "command not supported", 8: "address type not supported"}


def socks5_connect(host: str, port: int, socks_port: int = SOCKS_PORT, timeout: float = 60.0) -> socket.socket:
    """A socket connected to `host:port` through the Tor SOCKS5 port on this PC. The host name is sent to Tor as a name."""
    s = socket.create_connection(("127.0.0.1", socks_port), timeout=timeout)
    try:
        s.sendall(b"\x05\x01\x00")
        if s.recv(2) != b"\x05\x00":
            raise SocksError("Tor did not accept the connection")
        name = host.encode("ascii")
        s.sendall(b"\x05\x01\x00\x03" + bytes([len(name)]) + name + struct.pack(">H", port))
        head = s.recv(4)
        if len(head) < 4 or head[0] != 5:
            raise SocksError("Tor answered in a way that is not SOCKS5")
        if head[1] != 0:
            raise SocksError(f"Tor could not reach {host}: {_REPLIES.get(head[1], 'error ' + str(head[1]))}")
        skip = {1: 4, 4: 16}.get(head[3])
        if skip is None:
            skip = s.recv(1)[0]
        s.recv(skip + 2)
        return s
    except BaseException:
        s.close()
        raise


class _Conn(http.client.HTTPConnection):
    def __init__(self, host: str, port: int, socks_port: int, timeout: float) -> None:
        super().__init__(host, port, timeout=timeout)
        self._socks_port = socks_port

    def connect(self) -> None:
        self.sock = socks5_connect(self.host, self.port, self._socks_port, self.timeout)


def make_fetch(socks_port: int = SOCKS_PORT, timeout: float = 60.0, max_bytes: int = MAX_BYTES) -> Callable[[str], Tuple[int, str, bytes]]:
    """`fetch(url) -> (status, content type, body)` for the text reader. An address that is not an onion one raises before anything is sent; a redirect is returned as it is, not followed."""
    def fetch(url: str) -> Tuple[int, str, bytes]:
        require_onion(url)
        parts = urlsplit(url)
        if parts.scheme != "http":
            raise OSError("only http onion addresses are read (the onion address itself is the authentication)")
        conn = _Conn(parts.hostname or "", parts.port or 80, socks_port, timeout)
        try:
            conn.request("GET", (parts.path or "/") + (("?" + parts.query) if parts.query else ""), headers={"User-Agent": AGENT, "Accept": "text/html,text/plain;q=0.9,*/*;q=0.1", "Connection": "close"})
            resp = conn.getresponse()
            body = resp.read(max_bytes + 1)[:max_bytes]
            return resp.status, resp.getheader("Content-Type") or "", body
        finally:
            conn.close()
    return fetch
