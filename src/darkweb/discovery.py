"""Discovery: seeds, a link crawler, a local full-text index, a score from independent confirmation and liveness probes.

The crawler reads onion pages with the text reader (so no script runs and every page stays data), follows their onion links breadth first within limits, and keeps what it read in a local index. A site
is more worth trusting when other sites, not itself, link to it: the score counts the distinct other sites that point at it. Probes ask a known site whether it still answers, so a dead one drops out
of the list without being forgotten. Nothing here touches the network by itself: the host gives the `fetch` that goes over Tor."""
from __future__ import annotations

import math
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional

from darkweb.reader import Fetch, Page, read
from darkweb.tor import NotOnion, host_of, is_onion

MAX_PAGES = 200                       # pages one crawl reads at most
PER_SITE = 25                         # pages of one site one crawl reads at most
MAX_DEPTH = 3
PROBE_EVERY_S = 6 * 3600.0
DEAD_AFTER = 3                        # probes that failed in a row before a site is called dead
SEARCHY = re.compile(r"(search engine|search the (?:dark ?web|onion|hidden)|onion search|/search\?q=|search\.php\?q=)", re.I)


@dataclass
class Site:
    host: str
    pages: int
    confirmations: int
    score: float
    alive: bool
    last_seen: float
    searchy: bool


class Index:
    """The local index: pages in a full-text table, the links between sites, and what the probes found."""

    def __init__(self, path: Path | str = ":memory:", clock: Callable[[], float] = time.time) -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.clock = clock
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS pages (url TEXT PRIMARY KEY, host TEXT, title TEXT, status INTEGER, fetched REAL, searchy INTEGER DEFAULT 0);
            CREATE VIRTUAL TABLE IF NOT EXISTS text USING fts5(url UNINDEXED, title, body, tokenize = 'unicode61');
            CREATE TABLE IF NOT EXISTS links (src_host TEXT, dst_host TEXT, PRIMARY KEY (src_host, dst_host));
            CREATE TABLE IF NOT EXISTS probes (host TEXT PRIMARY KEY, last REAL, ok INTEGER, fails INTEGER DEFAULT 0, seen REAL DEFAULT 0);
            """
        )

    def add(self, page: Page) -> None:
        host = host_of(page.url)
        searchy = 1 if SEARCHY.search(page.title + " " + page.text[:4000] + " " + " ".join(page.links[:200])) else 0
        self.db.execute("INSERT OR REPLACE INTO pages VALUES (?,?,?,?,?,?)", (page.url, host, page.title, page.status, self.clock(), searchy))
        self.db.execute("DELETE FROM text WHERE url = ?", (page.url,))
        self.db.execute("INSERT INTO text (url, title, body) VALUES (?,?,?)", (page.url, page.title, page.text))
        for link in page.links:
            other = host_of(link)
            if other and other != host:
                self.db.execute("INSERT OR IGNORE INTO links VALUES (?,?)", (host, other))
        if page.status and page.status < 400:
            self.db.execute("INSERT INTO probes (host, last, ok, fails, seen) VALUES (?,?,1,0,?) ON CONFLICT(host) DO UPDATE SET seen = ?, ok = 1, fails = 0", (host, self.clock(), self.clock(), self.clock()))
        self.db.commit()

    def known(self, url: str) -> bool:
        return self.db.execute("SELECT 1 FROM pages WHERE url = ?", (url,)).fetchone() is not None

    def search(self, query: str, limit: int = 20) -> List[Dict[str, object]]:
        """Pages whose text matches every word of the query, best first. The words are quoted, so a query cannot carry search syntax."""
        words = re.findall(r"\w+", query)
        if not words:
            return []
        match = " ".join('"' + w.replace('"', "") + '"' for w in words)
        rows = self.db.execute("SELECT url, title, snippet(text, 2, '', '', ' … ', 24) FROM text WHERE text MATCH ? ORDER BY rank LIMIT ?", (match, int(limit))).fetchall()
        return [{"url": u, "title": t, "snippet": s} for u, t, s in rows]

    def confirmations(self, host: str) -> int:
        """How many other sites link to this one."""
        return self.db.execute("SELECT COUNT(DISTINCT src_host) FROM links WHERE dst_host = ? AND src_host != ?", (host, host)).fetchone()[0]

    def sites(self) -> List[Site]:
        """Every site seen, with its score (the log of one plus its confirmations, so the tenth link counts less than the first), best first; a dead one last."""
        hosts = {r[0] for r in self.db.execute("SELECT host FROM pages")} | {r[0] for r in self.db.execute("SELECT dst_host FROM links")} | {r[0] for r in self.db.execute("SELECT host FROM probes")}
        out: List[Site] = []
        for h in hosts:
            pages = self.db.execute("SELECT COUNT(*), COALESCE(MAX(searchy), 0), COALESCE(MAX(fetched), 0) FROM pages WHERE host = ?", (h,)).fetchone()
            probe = self.db.execute("SELECT ok, fails, seen FROM probes WHERE host = ?", (h,)).fetchone()
            conf = self.confirmations(h)
            alive = probe is None or probe[1] < DEAD_AFTER
            out.append(Site(h, pages[0], conf, round(math.log1p(conf), 3), alive, max(pages[2], probe[2] if probe else 0.0), bool(pages[1])))
        return sorted(out, key=lambda s: (not s.alive, -s.score, -s.pages, s.host))

    def engine_candidates(self) -> List[str]:
        """Hosts that look like search engines (their pages say so or link to a query address) and are alive: what the registry could add as engines found by the crawler."""
        return [s.host for s in self.sites() if s.searchy and s.alive]

    def due_probes(self) -> List[str]:
        """Known hosts that were not asked for a while, the ones never asked first."""
        now = self.clock()
        known = {s.host for s in self.sites()}
        done = {r[0]: r[1] for r in self.db.execute("SELECT host, last FROM probes")}
        return sorted((h for h in known if h not in done or now - done[h] >= PROBE_EVERY_S), key=lambda h: (done.get(h, -1.0), h))

    def record_probe(self, host: str, ok: bool) -> None:
        now = self.clock()
        if ok:
            self.db.execute("INSERT INTO probes (host, last, ok, fails, seen) VALUES (?,?,1,0,?) ON CONFLICT(host) DO UPDATE SET last = ?, ok = 1, fails = 0, seen = ?", (host, now, now, now, now))
        else:
            self.db.execute("INSERT INTO probes (host, last, ok, fails) VALUES (?,?,0,1) ON CONFLICT(host) DO UPDATE SET last = ?, ok = 0, fails = fails + 1", (host, now, now))
        self.db.commit()

    def close(self) -> None:
        self.db.close()


def crawl(index: Index, seeds: Iterable[str], fetch: Fetch, depth: int = 2, max_pages: int = MAX_PAGES, per_site: int = PER_SITE,
          cancel: Optional[Callable[[], bool]] = None, progress: Optional[Callable[[int, str], None]] = None) -> Dict[str, int]:
    """Reads the seeds and the onion links they lead to, breadth first, to `depth` levels. A seed that is not an onion address is skipped, a page that fails is counted, a page already in the index is not read again."""
    depth = max(0, min(int(depth), MAX_DEPTH))
    seen, per_host = set(), {}
    level = []
    for s in seeds:
        if is_onion(s) and s not in seen:
            seen.add(s)
            level.append(s)
    read_pages = failed = skipped = 0
    for d in range(depth + 1):
        following: List[str] = []
        for url in level:
            if cancel is not None and cancel():
                return {"read": read_pages, "failed": failed, "skipped": skipped, "cancelled": 1}
            if read_pages >= max_pages:
                return {"read": read_pages, "failed": failed, "skipped": skipped}
            host = host_of(url)
            if per_host.get(host, 0) >= per_site:
                skipped += 1
                continue
            if index.known(url):
                skipped += 1
                continue
            per_host[host] = per_host.get(host, 0) + 1
            try:
                page = read(url, fetch)
            except (NotOnion, OSError, ValueError):
                failed += 1
                index.record_probe(host, False)
                continue
            if page.status >= 400 or page.status == 0:
                failed += 1
                index.record_probe(host, False)
                continue
            index.add(page)
            read_pages += 1
            if progress:
                progress(read_pages, url)
            if d < depth:
                following += [l for l in page.links if l not in seen]
                seen.update(page.links)
        level = following
    return {"read": read_pages, "failed": failed, "skipped": skipped}


def probe(index: Index, fetch: Fetch, hosts: Optional[Iterable[str]] = None, limit: int = 20) -> Dict[str, bool]:
    """Asks each due host (or the ones given) for its front page and records whether it answered."""
    out: Dict[str, bool] = {}
    for host in list(hosts if hosts is not None else index.due_probes())[:limit]:
        try:
            status, _ctype, _body = fetch(f"http://{host}/")
            ok = 0 < status < 500
        except (OSError, ValueError):
            ok = False
        index.record_probe(host, ok)
        out[host] = ok
    return out
