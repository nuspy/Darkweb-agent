"""The registry of onion search engines: which there are, how reliable each has been, and which are worth asking now.

An engine is a name, an onion address and an adapter that turns a query into results. The list a person gives is a starting point, never a limit: engines found later by the crawler are added
to it. Reliability is kept per engine as what happened when it was asked (answered, answered with nothing, failed), so a dead engine is left alone for a while and a good one is asked first."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from darkweb.tor import is_onion

COOLDOWN_S = 3600.0               # an engine that failed this many times in a row is not asked for this long
FAILS_BEFORE_REST = 3


@dataclass
class Result:
    title: str
    url: str
    snippet: str = ""
    engine: str = ""


Adapter = Callable[[str], List[Result]]


@dataclass
class Engine:
    name: str
    url: str
    adapter: Optional[Adapter] = None
    answered: int = 0
    empty: int = 0
    failed: int = 0
    streak: int = 0                       # failures in a row
    rested_until: float = 0.0
    seeded: bool = True                   # given by the person or the package; False: found by the crawler

    def reliability(self) -> float:
        """The share of asks that gave something, with one imagined good ask so a new engine is not at zero."""
        asks = self.answered + self.empty + self.failed
        return (self.answered + 1) / (asks + 1)


class Registry:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self.engines: Dict[str, Engine] = {}
        self.clock = clock

    def add(self, name: str, url: str, adapter: Optional[Adapter] = None, seeded: bool = True) -> Engine:
        if not is_onion(url):
            raise ValueError(f"{name}: an engine is an onion address")
        if name in self.engines:
            raise ValueError(f"there is already an engine called {name}")
        self.engines[name] = Engine(name, url, adapter, seeded=seeded)
        return self.engines[name]

    def record(self, name: str, outcome: str) -> None:
        """`answered`, `empty` or `failed`. Three failures in a row put the engine to rest for an hour; any answer ends the streak."""
        e = self.engines[name]
        if outcome == "failed":
            e.failed += 1
            e.streak += 1
            if e.streak >= FAILS_BEFORE_REST:
                e.rested_until = self.clock() + COOLDOWN_S
        else:
            if outcome not in ("answered", "empty"):
                raise ValueError("outcome: answered, empty or failed")
            setattr(e, outcome, getattr(e, outcome) + 1)
            e.streak, e.rested_until = 0, 0.0

    def ready(self) -> List[Engine]:
        """The engines worth asking now, the most reliable first (ties by name)."""
        now = self.clock()
        live = [e for e in self.engines.values() if e.adapter is not None and e.rested_until <= now]
        return sorted(live, key=lambda e: (-e.reliability(), e.name))

    def status(self) -> List[Dict[str, object]]:
        now = self.clock()
        return [{"name": e.name, "url": e.url, "reliability": round(e.reliability(), 3), "answered": e.answered, "empty": e.empty, "failed": e.failed,
                 "resting": e.rested_until > now, "seeded": e.seeded} for e in sorted(self.engines.values(), key=lambda e: e.name)]
