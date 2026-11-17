"""Extraction and continuity on stand-ins."""
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from darkweb.continuity import PersonalData, Watches, export, guard_outgoing, personal_data   # noqa: E402
from darkweb.extract import _B58, base58check, extract                                          # noqa: E402

ONION = "http://" + "a" * 56 + ".onion/"


def b58(payload: bytes) -> str:
    n = int.from_bytes(payload, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = _B58[r] + out
    return "1" * (len(payload) - len(payload.lstrip(b"\x00"))) + out


def btc(version=b"\x00", body=b"\x11" * 20):
    raw = version + body
    return b58(raw + hashlib.sha256(hashlib.sha256(raw).digest()).digest()[:4])


def test_wallets_are_found_and_a_bitcoin_address_must_pass_its_checksum():
    good = btc()
    bad = good[:-1] + ("2" if good[-1] != "2" else "3")
    assert base58check(good) and not base58check(bad)
    text = f"pay {good} or {bad}, eth 0x{'ab' * 20}, bech32 bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4"
    got = extract(text)["wallets"]
    assert got["bitcoin"] == [good, "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4"] and got["ethereum"] == ["0x" + "ab" * 20] and "monero" not in got


def test_indicators_are_found_once_each_and_a_long_hash_is_not_read_as_a_short_one():
    sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    text = f"see {ONION} and {ONION}, https://example.org/x, mail ops@example.org, host 10.0.0.1 and 999.1.1.1, hash {sha} md5 {'a1' * 16}"
    got = extract(text)
    assert got["onion"] == ["a" * 56 + ".onion"] and got["urls"][-1] == "https://example.org/x" and got["emails"] == ["ops@example.org"]
    assert got["ipv4"] == ["10.0.0.1"] and got["hashes"]["sha256"] == [sha] and got["hashes"]["md5"] == ["a1" * 16]


def test_leaked_credentials_are_counted_and_masked_and_never_returned_whole():
    text = "alice@example.org:Sup3rSecret!\nbob@mail.test;hunter22\nnot a line"
    got = extract(text)
    assert got["credentials"]["count"] == 2 and got["emails"] == []
    flat = json.dumps(got)
    assert "Sup3rSecret" not in flat and "hunter22" not in flat and "alice@" not in flat
    assert got["credentials"]["masked"][0].startswith("a***@example.org:") and "(12)" in got["credentials"]["masked"][0]


class Web:
    def __init__(self):
        self.text = "line one\nline two"

    def __call__(self, url):
        return 200, "text/html", f"<html><title>t</title><body><p>{self.text.replace(chr(10), '</p><p>')}</p></body></html>".encode()


def test_a_watch_says_first_unchanged_or_what_changed_and_keeps_the_history():
    web, now = Web(), [0.0]
    w = Watches(clock=lambda: now[0])
    w.add(ONION)
    assert w.check(ONION, web)["state"] == "first"
    assert w.check(ONION, web)["state"] == "unchanged"
    now[0] = 5.0
    web.text = "line one\nline three\nline four"
    got = w.check(ONION, web)
    assert got["state"] == "changed" and got["added"] == 2 and got["removed"] == 1 and "-line two" in got["diff"] and "+line three" in got["diff"]
    assert w.history(ONION) == [{"at": 5.0, "added": 2, "removed": 1}]
    assert w.check_all(lambda u: (500, "text/html", b""))[0]["state"] == "failed"
    with pytest.raises(ValueError):
        w.add("https://clear.example/")
    w.remove(ONION)
    assert w.urls() == []


def test_personal_data_is_named_never_echoed_and_writing_needs_the_setting_and_clean_text():
    assert personal_data("write to me at ana@example.org") == ["an e-mail address"]
    assert personal_data("call +39 333 123 4567") == ["a phone or document number"] and personal_data("card 4111111111111111") == ["a phone or document number"]
    assert personal_data("my name is Andrea Rossi", ["andrea rossi"]) == ["a private term"] and personal_data("a plain question about harbour tides") == []
    on = {"darkweb": True, "write": True, "send": False}
    assert guard_outgoing(on, "write", "a plain post") == "a plain post"
    with pytest.raises(PermissionError):
        guard_outgoing(on, "send", "a plain post")
    with pytest.raises(PermissionError):
        guard_outgoing({"darkweb": False, "write": True}, "write", "x")
    with pytest.raises(PersonalData) as e:
        guard_outgoing(on, "write", "mail ana@example.org", ["ana"])
    assert "ana@example.org" not in str(e.value) and e.value.found
    with pytest.raises(ValueError):
        guard_outgoing(on, "delete", "x")


def test_exports_give_json_csv_and_markdown_with_cells_that_cannot_break_the_table():
    rows = [{"url": "http://x.onion/", "title": "a | b", "tags": ["one", "two"]}, {"url": "http://y.onion/", "title": "plain"}]
    assert json.loads(export(rows))[0]["tags"] == ["one", "two"]
    got = list(csv.DictReader(io.StringIO(export(rows, "csv"))))
    assert got[0]["title"] == "a | b" and json.loads(got[0]["tags"]) == ["one", "two"] and got[1]["tags"] == ""
    md = export(rows, "markdown").splitlines()
    assert md[0] == "| tags | title | url |" and "a \\| b" in md[2] and len(md) == 4
    with pytest.raises(ValueError):
        export(rows, "xml")
