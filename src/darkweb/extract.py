"""Extraction: what a page text holds that an analyst looks for, found by patterns and checked where a check exists.

Wallet addresses (Bitcoin legacy and bech32, Ethereum, Monero), onion and clear addresses, e-mail addresses, IPv4 addresses, hashes, PGP fingerprints. Leaked credentials (`user@host:secret`) are never
kept: only the account (its first letter and its domain) and how many there are, with the secret reduced to its length. The text is data, whatever it says."""
from __future__ import annotations

import hashlib
import re
from typing import Dict, List

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
BTC_LEGACY = re.compile(r"(?<![A-Za-z0-9])[13][" + _B58 + r"]{25,34}(?![A-Za-z0-9])")
BTC_BECH32 = re.compile(r"(?<![A-Za-z0-9])bc1[ac-hj-np-z02-9]{11,71}(?![A-Za-z0-9])")
ETH = re.compile(r"(?<![A-Za-z0-9])0x[a-fA-F0-9]{40}(?![A-Za-z0-9])")
XMR = re.compile(r"(?<![A-Za-z0-9])4[0-9AB][" + _B58 + r"]{93}(?![A-Za-z0-9])")
ONION = re.compile(r"\b[a-z2-7]{16}(?:[a-z2-7]{40})?\.onion\b", re.I)
URL = re.compile(r"https?://[^\s'\"<>)\]]+", re.I)
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
IPV4 = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])")
HASHES = {"md5": re.compile(r"\b[a-f0-9]{32}\b", re.I), "sha1": re.compile(r"\b[a-f0-9]{40}\b", re.I), "sha256": re.compile(r"\b[a-f0-9]{64}\b", re.I)}
PGP = re.compile(r"\b(?:[A-F0-9]{4}\s?){10}\b")
CREDENTIAL = re.compile(r"\b([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})[:;|,]([^\s:;|,]{3,64})")
LIMIT = 200


def base58check(address: str) -> bool:
    """Whether a legacy Bitcoin address has a valid checksum."""
    n = 0
    for ch in address:
        n = n * 58 + _B58.index(ch)
    raw = n.to_bytes(25, "big") if n.bit_length() <= 200 else b""
    pad = len(address) - len(address.lstrip("1"))
    if len(raw) != 25 or raw[:pad] != b"\x00" * pad and pad:
        return False
    return hashlib.sha256(hashlib.sha256(raw[:21]).digest()).digest()[:4] == raw[21:]


def _uniq(items: List[str]) -> List[str]:
    return list(dict.fromkeys(items))[:LIMIT]


def extract(text: str) -> Dict[str, object]:
    """What the text holds, by kind. Credentials are counted and masked, never returned whole."""
    creds = CREDENTIAL.findall(text)
    masked = _uniq([f"{u[:1]}***@{d}:{'*' * min(len(p), 12)}({len(p)})" for u, d, p in creds])
    # a credential line is not also reported as a plain e-mail address
    stripped = CREDENTIAL.sub(" ", text)
    wallets = {"bitcoin": _uniq([a for a in BTC_LEGACY.findall(text) if _safe_check(a)] + BTC_BECH32.findall(text)), "ethereum": _uniq(ETH.findall(text)), "monero": _uniq(XMR.findall(text))}
    hashes: Dict[str, List[str]] = {}
    for kind in ("sha256", "sha1", "md5"):                                          # the longest first, so a sha256 is not also read as two shorter ones
        found = [h.lower() for h in HASHES[kind].findall(text)]
        hashes[kind] = _uniq(found)
    return {"wallets": {k: v for k, v in wallets.items() if v}, "onion": _uniq([o.lower() for o in ONION.findall(text)]), "urls": _uniq([u.rstrip(".,;:!?") for u in URL.findall(text)]),
            "emails": _uniq(EMAIL.findall(stripped)), "ipv4": _uniq(IPV4.findall(text)), "hashes": {k: v for k, v in hashes.items() if v},
            "pgp": _uniq([re.sub(r"\s", "", m) for m in PGP.findall(text)]), "credentials": {"count": len(creds), "masked": masked[:20]}}


def _safe_check(address: str) -> bool:
    try:
        return base58check(address)
    except ValueError:
        return False
