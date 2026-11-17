"""Tor for the dark web and for nothing else: a SOCKS port on this PC only, used for `.onion` addresses only. Nothing here is a general proxy."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlsplit

ONION = re.compile(r"^[a-z2-7]{16}\.onion$|^[a-z2-7]{56}\.onion$")          # version 2 and version 3 addresses
SOCKS_PORT = 9050


class NotOnion(ValueError):
    """The address is not an onion address: it must not go over Tor from here."""


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def is_onion(url: str) -> bool:
    """A web address whose host is a (version 2 or 3) onion name, directly or as a subdomain of one."""
    host = host_of(url)
    return urlsplit(url).scheme in ("http", "https") and bool(ONION.match(".".join(host.split(".")[-2:])))


def require_onion(url: str) -> str:
    if not is_onion(url):
        raise NotOnion("only .onion addresses go over Tor from here; anything else is not read by this option")
    return url


def proxies(port: int = SOCKS_PORT) -> Dict[str, str]:
    """The proxy settings for a client library: `socks5h` so that the name is resolved by Tor and never by this PC."""
    return {"http": f"socks5h://127.0.0.1:{port}", "https": f"socks5h://127.0.0.1:{port}"}


def torrc(data_dir: Path, port: int = SOCKS_PORT) -> str:
    """The configuration of the Tor process: SOCKS on 127.0.0.1 only, no control port, no relay, no exit."""
    return "\n".join([f"DataDirectory {Path(data_dir).as_posix()}", f"SocksPort 127.0.0.1:{port}", "SocksPolicy accept 127.0.0.1", "SocksPolicy reject *",
                      "ClientOnly 1", "ExitRelay 0", "AvoidDiskWrites 1", "Log notice stderr", ""])


class TorManager:
    """Starts and stops one Tor process. `launcher(command)` starts it and returns an object with `poll()` and `terminate()`; the host gives it, so a test can stand in."""

    def __init__(self, binary: Path, data_dir: Path, port: int = SOCKS_PORT, launcher: Optional[Callable[[List[str]], Any]] = None) -> None:
        self.binary, self.data_dir, self.port = Path(binary), Path(data_dir), port
        self._launcher = launcher
        self._proc: Any = None

    def command(self) -> List[str]:
        return [str(self.binary), "-f", str(self.data_dir / "torrc")]

    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def start(self) -> Dict[str, Any]:
        if self.running():
            return self.status()
        if self._launcher is None:
            raise RuntimeError("no way to start a process was given")
        if not self.binary.exists():
            raise FileNotFoundError(f"Tor is not installed at {self.binary}")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "torrc").write_text(torrc(self.data_dir / "data", self.port), encoding="utf-8")
        self._proc = self._launcher(self.command())
        return self.status()

    def stop(self) -> None:
        if self.running():
            self._proc.terminate()
        self._proc = None

    def status(self) -> Dict[str, Any]:
        return {"running": self.running(), "socks": f"127.0.0.1:{self.port}"}
