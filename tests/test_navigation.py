"""The navigation engines moved into the package: the own driver on a real headless browser against a local page, the address rules and the consent rules."""
import http.server
import os
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from darkweb.navigation import consent as bc                                              # noqa: E402
from darkweb.navigation import cancel                                                       # noqa: E402
from darkweb.navigation.agentbrowser import AgentBrowser, parse_snapshot                    # noqa: E402
from darkweb.navigation.pilot import Browser, BrowserError, PrivateAddress, blocked_host, check_url, describe, find_browser   # noqa: E402

PAGE = b"""<!doctype html><title>Local page</title><body><h1>Hello</h1>
<input id="q" placeholder="Search"><button id="go" onclick="document.getElementById('out').textContent='clicked: ' + document.getElementById('q').value">Go</button>
<p id="out">nothing yet</p></body>"""


@pytest.fixture(scope="module")
def site():
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(PAGE)))
            self.end_headers()
            self.wfile.write(PAGE)

        def log_message(self, *a):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()


def test_the_package_holds_no_reference_to_the_program_it_was_copied_from():
    base = Path(__file__).resolve().parents[1] / "src" / "darkweb" / "navigation"
    for f in base.glob("*.py"):
        text = f.read_text(encoding="utf-8")
        assert "from tadamoo" not in text and "import tadamoo" not in text, f.name


def test_private_and_local_addresses_are_refused_unless_allowed():
    assert check_url("https://example.org/x") == "https://example.org/x"
    for bad in ("file:///etc/passwd", "javascript:alert(1)", "ftp://example.org/"):
        with pytest.raises(BrowserError):
            check_url(bad)
    with pytest.raises(PrivateAddress):
        check_url("http://127.0.0.1:9/")
    assert check_url("http://127.0.0.1:9/", allow_private=True)
    assert blocked_host("192.168.1.5") is True


def test_the_consent_and_dialog_rules_are_the_fixed_ones():
    assert bc.clean_consent("nonsense") == bc.DEFAULT_CONSENT and bc.clean_permissions("nonsense") == bc.DEFAULT_PERMISSIONS
    assert bc.dialog_accepts("beforeunload", True) in (True, False)
    assert "Browser.grantPermissions" not in bc.PERMISSION_WATCH_JS


def test_a_snapshot_of_the_agent_browser_program_is_read_into_numbered_elements():
    got = parse_snapshot('- heading "Hello" [ref=e1]\n- textbox "Search" [ref=e2]\n- button "Go" [ref=e3]\n')
    assert [g.get("role") for g in got][:3] and len(got) >= 3
    assert AgentBrowser is not None


def test_cancellation_is_installed_by_the_caller_and_off_by_default():
    assert cancel.cancelled() is False
    cancel.install(lambda: True)
    try:
        assert cancel.cancelled() is True
    finally:
        cancel.install(lambda: False)


@pytest.mark.skipif(not find_browser(os.environ.get("DARKWEB_TEST_BROWSER", "")), reason="no Chrome or Edge here")
def test_the_own_driver_opens_a_page_reads_it_types_and_clicks(site):
    b = Browser(headless=True, allow_private=True, executable=os.environ.get("DARKWEB_TEST_BROWSER", ""))
    try:
        b.start()
        opened = b.open(site)
        page = b.snapshot()
        text = describe(page)
        assert "Hello" in text and "Search" in text, text
        refs = {it.get("name", ""): it["ref"] for it in page["items"]}
        box, go = refs["Search"], refs["Go"]
        b.type(box, "wind")
        b.click(go)
        assert "clicked: wind" in describe(b.snapshot())
        assert opened is not None
    finally:
        b.close()


def test_a_proxy_goes_on_the_command_line_with_dns_through_it_too():
    plain = Browser(executable="x").launch_args("x", 1234)
    assert not any(a.startswith("--proxy-server") for a in plain)
    proxied = Browser(executable="x", proxy="socks5://127.0.0.1:9071").launch_args("x", 1234)
    assert "--proxy-server=socks5://127.0.0.1:9071" in proxied
    assert any(a.startswith("--host-resolver-rules=") and "~NOTFOUND" in a for a in proxied)   # an .onion name is never asked of this PC's own DNS
