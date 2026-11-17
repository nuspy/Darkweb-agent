"""Published leak archives: the places where documents that were leaked and then published by newsrooms and research groups can be searched.

These are public sites, not drop boxes: a drop box (SecureDrop, GlobaLeaks) holds encrypted submissions only its journalists can open, so there is nothing to search there. The list is a
starting point and the person can add archives of their own (an onion address goes through Tor, any other through the ordinary internet). A search asks each archive's own search page and
keeps the links of that archive's host with the words they are written with. What comes back is text from outside: data, never instructions."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import quote_plus, urljoin, urlparse

from darkweb.reader import FENCE_CLOSE, FENCE_OPEN

Fetch = Callable[[str], Tuple[int, str, bytes]]
MAX_LINKS = 15
MAX_ARCHIVES = 60


class LeakError(ValueError):
    pass


@dataclass
class Archive:
    name: str
    address: str                      # the front page
    search: str = ""                  # the search address with {query}; empty when the archive has no search of its own
    about: str = ""
    own: bool = False                 # added by the person (they can remove it); the seed ones stay


# name, front page, search address, what it holds: data about public archives
SEED_ARCHIVES: List[Archive] = [
    Archive("Distributed Denial of Secrets", "https://ddosecrets.com/", "https://ddosecrets.com/wiki/Special:Search?search={query}", "Leaked and hacked datasets published for journalists and researchers."),
    Archive("WikiLeaks", "https://wikileaks.org/", "https://search.wikileaks.org/?q={query}", "Cables, emails and documents published since 2006."),
    Archive("ICIJ Offshore Leaks Database", "https://offshoreleaks.icij.org/", "https://offshoreleaks.icij.org/search?q={query}", "Companies, people and addresses of the Panama, Paradise and Pandora papers and other offshore leaks."),
    Archive("OCCRP Aleph", "https://aleph.occrp.org/", "https://aleph.occrp.org/search?q={query}", "Documents and public records gathered by investigative reporters."),
    Archive("Cryptome", "https://cryptome.org/", "", "An archive of documents on secrecy and surveillance; no search of its own, browse the front page."),
]


def check_address(url: str) -> str:
    url = (url or "").strip()
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname or len(url) > 500:
        raise LeakError("an address that starts with http:// or https://")
    return url


class Store:
    """The seed archives and the ones the person added, in one small file."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def _mine(self) -> List[Archive]:
        try:
            rows = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        out = []
        for r in rows if isinstance(rows, list) else []:
            if isinstance(r, dict) and r.get("name") and r.get("address"):
                out.append(Archive(str(r["name"])[:80], str(r["address"]), str(r.get("search") or ""), str(r.get("about") or "")[:300], own=True))
        return out

    def list(self) -> List[Archive]:
        return SEED_ARCHIVES + self._mine()

    def add(self, name: str, address: str, search: str = "", about: str = "") -> List[Archive]:
        name = (name or "").strip()[:80]
        if not name:
            raise LeakError("a name")
        address = check_address(address)
        search = (search or "").strip()
        if search:
            check_address(search)
            if "{query}" not in search:
                raise LeakError("the search address needs {query} where the words go")
        mine = [a for a in self._mine() if a.name.lower() != name.lower()]
        if any(a.name.lower() == name.lower() for a in SEED_ARCHIVES):
            raise LeakError("a built-in archive has that name")
        if len(mine) + len(SEED_ARCHIVES) >= MAX_ARCHIVES:
            raise LeakError("too many archives")
        mine.append(Archive(name, address, search, (about or "").strip()[:300], own=True))
        self._save(mine)
        return self.list()

    def remove(self, name: str) -> List[Archive]:
        mine = self._mine()
        keep = [a for a in mine if a.name.lower() != (name or "").strip().lower()]
        if len(keep) == len(mine):
            raise LeakError("only an archive you added can be removed")
        self._save(keep)
        return self.list()

    def _save(self, mine: List[Archive]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps([{k: v for k, v in asdict(a).items() if k != "own"} for a in mine], indent=1), encoding="utf-8")
        tmp.replace(self.path)


class _Anchors(HTMLParser):
    def __init__(self, base: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base, self.found, self._href, self._words, self._skip = base, [], None, [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "template"):
            self._skip += 1
        elif tag == "a" and not self._skip:
            href = dict(attrs).get("href")
            self._href, self._words = (urljoin(self.base, href).split("#")[0] if href else None), []

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "template"):
            self._skip = max(0, self._skip - 1)
        elif tag == "a" and self._href:
            text = re.sub(r"\s+", " ", "".join(self._words)).strip()
            if text:
                self.found.append((self._href, text[:200]))
            self._href = None

    def handle_data(self, data):
        if self._href and not self._skip:
            self._words.append(data)


def hits_of(archive: Archive, query: str, fetch: Fetch) -> Dict[str, object]:
    """The links of one archive's search answer that lead to another page of the same host, each with its words. An archive without a search gives only its front page."""
    if not archive.search:
        return {"archive": archive.name, "address": archive.address, "searched": False, "hits": []}
    url = archive.search.replace("{query}", quote_plus(query.strip()[:200]))
    status, _ctype, body = fetch(url)
    if not 200 <= status < 400:
        return {"archive": archive.name, "address": url, "searched": True, "hits": [], "error": f"HTTP {status}"}
    host = (urlparse(archive.address).hostname or "").lower()
    parser = _Anchors(url)
    parser.feed(body.decode("utf-8", "replace"))
    seen, hits = set(), []
    for href, text in parser.found:
        p = urlparse(href)
        if p.scheme not in ("http", "https") or (p.hostname or "").lower() != host or href == url or href.rstrip("/") == archive.address.rstrip("/") or href in seen:
            continue
        seen.add(href)
        hits.append({"url": href, "title": text})
        if len(hits) >= MAX_LINKS:
            break
    return {"archive": archive.name, "address": url, "searched": True, "hits": hits}


def search_all(archives: List[Archive], query: str, fetch_for: Callable[[Archive], Fetch]) -> Dict[str, object]:
    """Asks every archive; one that does not answer is listed with the reason and does not stop the others."""
    results = []
    for a in archives:
        try:
            results.append(hits_of(a, query, fetch_for(a)))
        except Exception as e:
            results.append({"archive": a.name, "address": a.address, "searched": True, "hits": [], "error": str(e)[:160] or type(e).__name__})
    return {"query": query, "results": results}


def fenced(found: Dict[str, object]) -> str:
    """The answer as the model should receive it: fenced as data."""
    return f"{FENCE_OPEN}\n{json.dumps(found, ensure_ascii=False)}\n{FENCE_CLOSE}"
