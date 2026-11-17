"""Two lists the person keeps for the dark web, used automatically in every search: custom onion search engines and custom onion directories.

Both lists share the same shape (a name, an onion address with {query} where the words go, on or off) and the same mechanics as the seed engines in seed.py: a search asks the address with
the words filled in and keeps the onion links of the answer that are on another host, each with the text it is written with. They stay pinned (asked every time, no cooldown, no reliability
score) because the person chose them on purpose; the two lists are kept separate only so Settings shows them under different questions ("which engines" vs "which directories")."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

from darkweb.engines import Result
from darkweb.reader import Fetch
from darkweb.tor import is_onion

KINDS = ("engines", "directories")
MAX_PER_KIND = 40


class CustomSearchError(ValueError):
    pass


@dataclass
class Source:
    name: str
    url: str                   # onion address with {query} where the words go
    enabled: bool = True


def _check(name: str, url: str) -> Tuple[str, str]:
    name = (name or "").strip()[:80]
    if not name:
        raise CustomSearchError("a name")
    url = (url or "").strip()
    if len(url) > 500 or "{query}" not in url:
        raise CustomSearchError("an address with {query} where the search words go")
    if not is_onion(url.replace("{query}", "x")):
        raise CustomSearchError("an .onion address")
    return name, url


class Store:
    """The person's own onion engines and directories, in one small file next to the other dark web settings."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def _read(self) -> Dict[str, List[Dict[str, Any]]]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        return {k: [r for r in (raw.get(k) if isinstance(raw, dict) else None) or [] if isinstance(r, dict) and r.get("name") and r.get("url")] for k in KINDS}

    def _write(self, data: Dict[str, List[Dict[str, Any]]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)

    @staticmethod
    def _kind(kind: str) -> str:
        if kind not in KINDS:
            raise CustomSearchError("kind: engines or directories")
        return kind

    def list(self, kind: str) -> List[Source]:
        rows = self._read()[self._kind(kind)]
        return [Source(str(r["name"]), str(r["url"]), bool(r.get("enabled", True))) for r in rows]

    def list_all(self) -> Dict[str, List[Source]]:
        return {k: self.list(k) for k in KINDS}

    def add(self, kind: str, name: str, url: str) -> List[Source]:
        kind = self._kind(kind)
        name, url = _check(name, url)
        data = self._read()
        rows = [r for r in data[kind] if str(r["name"]).lower() != name.lower()]
        if len(rows) >= MAX_PER_KIND:
            raise CustomSearchError("too many: remove one first")
        rows.append({"name": name, "url": url, "enabled": True})
        data[kind] = rows
        self._write(data)
        return self.list(kind)

    def set_enabled(self, kind: str, name: str, enabled: bool) -> List[Source]:
        kind = self._kind(kind)
        data = self._read()
        found = False
        for r in data[kind]:
            if str(r["name"]).lower() == str(name or "").strip().lower():
                r["enabled"] = bool(enabled)
                found = True
        if not found:
            raise CustomSearchError("no such entry")
        self._write(data)
        return self.list(kind)

    def remove(self, kind: str, name: str) -> List[Source]:
        kind = self._kind(kind)
        data = self._read()
        keep = [r for r in data[kind] if str(r["name"]).lower() != str(name or "").strip().lower()]
        if len(keep) == len(data[kind]):
            raise CustomSearchError("no such entry")
        data[kind] = keep
        self._write(data)
        return self.list(kind)


def run(source: Source, query: str, fetch: Fetch) -> List[Result]:
    """The onion results of one custom engine or directory: the onion links of its answer that are on another host, each with their words."""
    from darkweb.seed import template_adapter
    return template_adapter(source.name, source.url, fetch)(query)


def search_custom(sources: List[Source], query: str, fetch: Fetch) -> Tuple[Dict[str, List[Result]], List[str]]:
    """Asks every enabled source; one that fails is named in the second list and does not stop the others."""
    answers: Dict[str, List[Result]] = {}
    failed: List[str] = []
    for s in sources:
        if not s.enabled:
            continue
        try:
            answers[s.name] = run(s, query, fetch)
        except Exception:                            # noqa: BLE001 - one source's failure is data, not a crash
            failed.append(s.name)
    return answers, failed
