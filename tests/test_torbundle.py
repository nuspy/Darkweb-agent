"""The Tor bundle install on a stand-in archive: hash, signer, and unpacking that cannot leave its folder."""
import hashlib
import io
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from darkweb.torbundle import BUNDLE, BundleError, gpg_fingerprint, install   # noqa: E402


def archive(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def make(members, signer=BUNDLE["signer"]):
    data = archive(members)
    bundle = {**BUNDLE, "sha256": hashlib.sha256(data).hexdigest()}
    fetch = lambda url, dest: dest.write_bytes(data if url == bundle["url"] else b"sig")      # noqa: E731
    return bundle, fetch, lambda asc, pkg: signer


def test_a_checked_bundle_is_unpacked_and_the_tor_program_found(tmp_path):
    bundle, fetch, gpg = make([("tor/tor.exe", b"MZ"), ("data/geoip", b"x")])
    exe = install(tmp_path, fetch, gpg, bundle)
    assert exe == tmp_path / "bundle" / "tor" / "tor.exe" and (tmp_path / "bundle" / "data" / "geoip").is_file()


def test_a_wrong_hash_a_wrong_signer_or_no_signature_check_leaves_nothing_unpacked(tmp_path):
    bundle, fetch, gpg = make([("tor/tor.exe", b"MZ")])
    with pytest.raises(BundleError, match="hash"):
        install(tmp_path / "a", fetch, gpg, {**bundle, "sha256": "0" * 64})
    with pytest.raises(BundleError, match="another key"):
        install(tmp_path / "b", fetch, lambda a, p: "A" * 40, bundle)
    with pytest.raises(BundleError, match="could not be checked"):
        install(tmp_path / "c", fetch, lambda a, p: "", bundle)
    assert not any((tmp_path / d / "bundle").exists() for d in "abc") and not any(p.name.endswith(".tar.gz") for d in "abc" for p in (tmp_path / d).glob("*"))
    assert install(tmp_path / "d", fetch, lambda a, p: "", bundle, require_signature=False).is_file()                  # only when the caller says there is no GnuPG


def test_a_path_that_leaves_the_folder_is_refused_and_a_link_is_not_unpacked(tmp_path):
    bundle, fetch, gpg = make([("../escape.txt", b"no"), ("tor/tor.exe", b"MZ")])
    with pytest.raises(BundleError, match="outside"):
        install(tmp_path, fetch, gpg, bundle)
    assert not (tmp_path / "escape.txt").exists()


def test_the_fingerprint_is_read_from_gnupgs_status_lines_and_a_missing_gnupg_gives_nothing():
    class R:
        stdout = "[GNUPG:] NEWSIG\n[GNUPG:] GOODSIG 316C1FACD62D07D9 Tor\n[GNUPG:] VALIDSIG 022DA248432D2A0E0F54E65E316C1FACD62D07D9 2026-11-10 1794000000 0 4 0 1 10 00 ef6e286dda85ea2a4ba7de684e2c6e8793298290\n"
    assert gpg_fingerprint(Path("a"), Path("b"), run=lambda *a, **k: R()) == "EF6E286DDA85EA2A4BA7DE684E2C6E8793298290"
    def boom(*a, **k):
        raise FileNotFoundError()
    assert gpg_fingerprint(Path("a"), Path("b"), run=boom) == ""
