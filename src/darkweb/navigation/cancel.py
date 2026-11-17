"""Whether the work a thread is doing has been told to stop. The caller of the library installs the check that fits it; by default nothing stops."""
from __future__ import annotations

from typing import Callable

_check: Callable[[], bool] = lambda: False


def install(check: Callable[[], bool]) -> None:
    global _check
    _check = check


def cancelled() -> bool:
    return bool(_check())
