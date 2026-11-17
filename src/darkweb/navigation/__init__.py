"""The navigation engines: one interface, two implementations chosen by a setting.

`own`: the author's DevTools driver (`darkweb.navigation.pilot`, a standalone copy of TaDaMoo's pilot without its tool layer; the fixed consent rules are in `consent`).
`agent-browser`: the program of Vercel Labs, run as it is, through `darkweb.navigation.agentbrowser` (the program itself is not bundled).
`cancel.install(check)` tells the engines how the caller stops work.
The caller supplies the decisions (permissions, confirmations, the vault) as functions; the engine only drives the browser.
"""
from __future__ import annotations

from typing import Protocol

ENGINES = ("own", "agent-browser")


class Navigator(Protocol):
    """What a navigation engine does for an agent (the tool names of TaDaMoo's browser tools)."""

    def open(self, url: str) -> dict: ...
    def read(self, **options) -> dict: ...
    def click(self, ref: int) -> dict: ...
    def type(self, ref: int, text: str) -> dict: ...
    def close(self) -> None: ...
