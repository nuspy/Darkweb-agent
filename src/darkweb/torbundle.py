"""Getting Tor: the official Tor Expert Bundle, checked before anything is unpacked.

The hash below is the one in the signed list Tor publishes next to the release; the signature of the file is checked with GnuPG against the fingerprint of the Tor Browser signing key (the
key itself is fetched by the caller's GnuPG, so a different key is refused by its fingerprint). A file whose hash is not the one pinned here is never unpacked, with or without a signature check."""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import tarfile
from pathlib import Path
from typing import Callable, Dict, List, Optional

BUNDLE: Dict[str, str] = {
    "version": "16.0.4",
    "file": "tor-expert-bundle-windows-x86_64-16.0.4.tar.gz",
    "url": "https://archive.torproject.org/tor-package-archive/torbrowser/16.0.4/tor-expert-bundle-windows-x86_64-16.0.4.tar.gz",
    "asc": "https://archive.torproject.org/tor-package-archive/torbrowser/16.0.4/tor-expert-bundle-windows-x86_64-16.0.4.tar.gz.asc",
    "sha256": "a604c095282582fb7a466a47c945715f0ea148cbe8bbfe71a070970c702dbbd9",
    "signer": "EF6E286DDA85EA2A4BA7DE684E2C6E8793298290",
}
Fetch = Callable[[str, Path], None]                                   # url, destination file
Gpg = Callable[[Path, Path], str]                                    # signature file, signed file -> the primary key fingerprint of a good signature, or ""


class BundleError(Exception):
    pass


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _homes(home: Optional[Path]) -> List[Optional[str]]:
    """The spellings of a key ring folder a GnuPG may want: with a drive letter (a native one) or as `/e/...` (the one that comes with Git for Windows)."""
    if home is None:
        return [None]
    posix = Path(home).as_posix()
    msys = "/" + posix[0].lower() + posix[2:] if len(posix) > 2 and posix[1] == ":" else None
    return [posix] + ([msys] if msys else [])


def gpg_fingerprint(asc: Path, data: Path, home: Optional[Path] = None, run: Callable[..., "subprocess.CompletedProcess"] = subprocess.run) -> str:
    """The primary key fingerprint of a good signature of `data`, or "" when GnuPG is missing or the signature is bad."""
    for h in _homes(home):
        cmd = ["gpg", "--batch", "--status-fd", "1"] + (["--homedir", h] if h else []) + ["--verify", str(asc), str(data)]
        try:
            out = run(cmd, capture_output=True, text=True, timeout=60).stdout
        except (OSError, subprocess.SubprocessError):
            return ""
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 11 and parts[:2] == ["[GNUPG:]", "VALIDSIG"]:
                return parts[-1].upper()
    return ""


def locate_key(home: Path, run: Callable[..., "subprocess.CompletedProcess"] = subprocess.run) -> bool:
    """Fetches the Tor Browser signing key into the key ring folder `home` (from the key's own domain, by web key directory). Whether the key is the right one is decided by its fingerprint when a signature is checked."""
    Path(home).mkdir(parents=True, exist_ok=True)
    for h in _homes(home):
        try:
            got = run(["gpg", "--batch", "--homedir", h, "--auto-key-locate", "nodefault,wkd", "--locate-keys", "torbrowser@torproject.org"], capture_output=True, text=True, timeout=90)
        except (OSError, subprocess.SubprocessError):
            return False
        if got.returncode == 0:
            return True
    return False


def gpg_with_key(home: Path) -> Gpg:
    """A signature check that first makes sure the signing key is in the key ring `home`."""
    def check(asc: Path, data: Path) -> str:
        locate_key(home)
        return gpg_fingerprint(asc, data, home)
    return check


def _safe_members(tar: tarfile.TarFile, into: Path) -> List[tarfile.TarInfo]:
    root = into.resolve()
    out = []
    for m in tar.getmembers():
        target = (root / m.name).resolve()
        if root not in target.parents and target != root:
            raise BundleError(f"the archive holds a path outside its folder: {m.name[:60]}")
        if m.issym() or m.islnk() or m.isdev():
            continue                                               # a link or a device is not unpacked
        out.append(m)
    return out


def install(folder: Path, fetch: Fetch, gpg: Gpg = gpg_fingerprint, bundle: Optional[Dict[str, str]] = None, require_signature: bool = True) -> Path:
    """Downloads the bundle into `folder`, checks its hash and its signature and unpacks it; the path of `tor.exe` (or `tor`). Nothing is unpacked when a check fails."""
    b = bundle or BUNDLE
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    pkg, asc = folder / b["file"], folder / (b["file"] + ".asc")
    fetch(b["url"], pkg)
    if sha256_of(pkg) != b["sha256"]:
        pkg.unlink(missing_ok=True)
        raise BundleError("the file is not the release whose hash is pinned: it was deleted")
    fetch(b["asc"], asc)
    got = gpg(asc, pkg)
    if got != b["signer"]:
        if require_signature or got:
            pkg.unlink(missing_ok=True)
            raise BundleError("the signature could not be checked against the Tor Browser signing key" if not got else "the signature is from another key: the file was deleted")
    target = folder / "bundle"
    if target.exists():
        shutil.rmtree(target)
    target.mkdir()
    with tarfile.open(pkg) as tar:
        tar.extractall(target, members=_safe_members(tar, target))
    exe = next((p for p in (target / "tor" / "tor.exe", target / "tor" / "tor") if p.is_file()), None)
    if exe is None:
        raise BundleError("the bundle holds no tor program")
    return exe
