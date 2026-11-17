"""The Tor fetch against a stand-in SOCKS5 server that records what it was asked."""
import socket
import struct
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from darkweb.tor import NotOnion                                   # noqa: E402
from darkweb.torfetch import SocksError, make_fetch, socks5_connect   # noqa: E402

ONION = "a" * 56 + ".onion"


class FakeTor:
    def __init__(self, reply=0, answer=b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 11\r\n\r\nhello onion"):
        self.asked, self.reply, self.answer, self.request = [], reply, answer, b""
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(5)
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            c.recv(3)
            c.sendall(b"\x05\x00")
            head = c.recv(4)
            n = c.recv(1)[0]
            host = c.recv(n).decode()
            port = struct.unpack(">H", c.recv(2))[0]
            self.asked.append((head[3], host, port))
            c.sendall(b"\x05" + bytes([self.reply]) + b"\x00\x01\x00\x00\x00\x00\x00\x00")
            if self.reply == 0:
                self.request = c.recv(4096)
                c.sendall(self.answer)
            c.close()

    def close(self):
        self.srv.close()


def test_the_name_is_given_to_tor_as_a_name_and_the_page_comes_back_with_its_type():
    tor = FakeTor()
    try:
        status, ctype, body = make_fetch(tor.port, timeout=5)(f"http://{ONION}/search?q=wind")
        assert (status, ctype, body) == (200, "text/html", b"hello onion")
        assert tor.asked == [(3, ONION, 80)]                                         # address type 3: a domain name, resolved by Tor and never here
        assert b"GET /search?q=wind HTTP/1.1" in tor.request and b"Cookie" not in tor.request
    finally:
        tor.close()


def test_only_onion_http_addresses_are_fetched_and_nothing_is_sent_for_any_other():
    tor = FakeTor()
    try:
        fetch = make_fetch(tor.port, timeout=5)
        for bad in ("https://example.org/", "http://127.0.0.1/", f"ftp://{ONION}/", "http://example.com/x"):
            with pytest.raises((NotOnion, OSError)):
                fetch(bad)
        with pytest.raises(OSError):
            fetch(f"https://{ONION}/")
        assert tor.asked == []
    finally:
        tor.close()


def test_a_refusal_from_tor_is_an_error_that_says_why_and_a_big_answer_is_cut():
    tor = FakeTor(reply=4)
    try:
        with pytest.raises(SocksError, match="host unreachable"):
            socks5_connect(ONION, 80, tor.port, 5)
    finally:
        tor.close()
    big = b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\n" + b"x" * 5000
    tor = FakeTor(answer=big)
    try:
        assert len(make_fetch(tor.port, timeout=5, max_bytes=1000)(f"http://{ONION}/")[2]) == 1000
    finally:
        tor.close()
