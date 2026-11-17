"""Continuity: watches that say what changed, and writing or sending that never carries personal data.

A watch is an address (or a search) asked again and again; each time its text is compared with the last one and the difference is kept. Writing and sending are allowed only when the settings
allow them, and what leaves is refused when it holds anything that identifies the person: e-mail addresses, phone numbers, long digit runs (cards, documents), the person's own names and values the
host lists (`private_terms`). Exports give the results as JSON, CSV or Markdown."""
from __future__ import annotations

import csv
import difflib
import hashlib
import io
import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

from darkweb.reader import Fetch, read
from darkweb.settings import allowed

DIFF_LINES = 200


class Watches:
    def __init__(self, path: Path | str = ":memory:", clock: Callable[[], float] = time.time) -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.clock = clock
        self.db.executescript(
            "CREATE TABLE IF NOT EXISTS watches (url TEXT PRIMARY KEY, added REAL);"
            "CREATE TABLE IF NOT EXISTS snaps (url TEXT, at REAL, sha TEXT, text TEXT);"
            "CREATE TABLE IF NOT EXISTS changes (url TEXT, at REAL, added INTEGER, removed INTEGER, diff TEXT);")

    def add(self, url: str) -> None:
        from darkweb.tor import require_onion
        require_onion(url)
        self.db.execute("INSERT OR IGNORE INTO watches VALUES (?,?)", (url, self.clock()))
        self.db.commit()

    def remove(self, url: str) -> None:
        self.db.execute("DELETE FROM watches WHERE url = ?", (url,))
        self.db.commit()

    def urls(self) -> List[str]:
        return [r[0] for r in self.db.execute("SELECT url FROM watches ORDER BY added, url")]

    def check(self, url: str, fetch: Fetch) -> Dict[str, Any]:
        """Reads the page now and compares it with the last reading: `first`, `unchanged`, `changed` (with the lines added and removed) or `failed`."""
        try:
            page = read(url, fetch)
        except (OSError, ValueError) as e:
            return {"url": url, "state": "failed", "why": str(e)[:120]}
        if page.status >= 400 or page.status == 0:
            return {"url": url, "state": "failed", "why": f"HTTP {page.status}"}
        sha = hashlib.sha256(page.text.encode("utf-8")).hexdigest()
        last = self.db.execute("SELECT sha, text FROM snaps WHERE url = ? ORDER BY at DESC, rowid DESC LIMIT 1", (url,)).fetchone()
        now = self.clock()
        self.db.execute("INSERT INTO snaps VALUES (?,?,?,?)", (url, now, sha, page.text))
        self.db.commit()
        if last is None:
            return {"url": url, "state": "first"}
        if last[0] == sha:
            return {"url": url, "state": "unchanged"}
        diff = [l for l in difflib.unified_diff(last[1].splitlines(), page.text.splitlines(), lineterm="", n=0) if not l.startswith(("---", "+++", "@@")) and l[1:].strip()]
        added, removed = sum(1 for l in diff if l.startswith("+")), sum(1 for l in diff if l.startswith("-"))
        self.db.execute("INSERT INTO changes VALUES (?,?,?,?,?)", (url, now, added, removed, "\n".join(diff[:DIFF_LINES])))
        self.db.commit()
        return {"url": url, "state": "changed", "added": added, "removed": removed, "diff": diff[:DIFF_LINES]}

    def check_all(self, fetch: Fetch) -> List[Dict[str, Any]]:
        return [self.check(u, fetch) for u in self.urls()]

    def history(self, url: str) -> List[Dict[str, Any]]:
        return [{"at": a, "added": ad, "removed": rm} for a, ad, rm in self.db.execute("SELECT at, added, removed FROM changes WHERE url = ? ORDER BY at", (url,))]


PHONE = re.compile(r"(?<!\d)(?:\+?\d{1,3}[ .-]?)?(?:\(?\d{2,4}\)?[ .-]?){2,4}\d{2,4}(?!\d)")
LONG_DIGITS = re.compile(r"(?<!\d)\d{9,}(?!\d)")
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


class PersonalData(ValueError):
    def __init__(self, found: Sequence[str]) -> None:
        super().__init__("this holds personal data and is not sent: " + ", ".join(found))
        self.found = list(found)


def personal_data(text: str, private_terms: Iterable[str] = ()) -> List[str]:
    """The kinds of personal data a text holds (never the data itself): an e-mail address, a phone number, a long number, or one of the terms the host keeps private."""
    found = []
    if EMAIL.search(text):
        found.append("an e-mail address")
    if LONG_DIGITS.search(text) or any(len(re.sub(r"\D", "", m.group())) >= 8 for m in PHONE.finditer(text)):
        found.append("a phone or document number")
    low = text.lower()
    if any(t and t.lower() in low for t in private_terms if len(t.strip()) >= 3):
        found.append("a private term")
    return found


def guard_outgoing(settings: Dict[str, Any], what: str, text: str, private_terms: Iterable[str] = ()) -> str:
    """The text to write or send, when the settings allow `what` (`write` or `send`) and it holds no personal data; else an error that says why."""
    if what not in ("write", "send"):
        raise ValueError("what: write or send")
    if not allowed(settings, what):
        raise PermissionError(f"{what} is off in the dark web settings")
    found = personal_data(text, private_terms)
    if found:
        raise PersonalData(found)
    return text


def export(rows: Sequence[Dict[str, Any]], fmt: str = "json") -> str:
    """Rows (search hits, sites, changes) as JSON, CSV or Markdown."""
    if fmt == "json":
        return json.dumps(list(rows), ensure_ascii=False, indent=1)
    cols = sorted({k for r in rows for k in r})
    if fmt == "csv":
        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v) for k, v in r.items()})
        return out.getvalue()
    if fmt == "markdown":
        cell = lambda v: str(json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v).replace("|", "\\|").replace("\n", " ")
        lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        lines += ["| " + " | ".join(cell(r.get(c, "")) for c in cols) + " |" for r in rows]
        return "\n".join(lines) + "\n"
    raise ValueError("format: json, csv or markdown")
