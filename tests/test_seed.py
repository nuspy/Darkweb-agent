"""The seed engines and the generic adapter, on stand-in pages."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from darkweb import search as dsearch                      # noqa: E402
from darkweb.seed import SEED_ENGINES, ahmia_adapter, build_registry, seed_hosts, template_adapter   # noqa: E402

ENGINE = "http://" + "e" * 56 + ".onion/search?q={query}"
A, B = "http://" + "a" * 56 + ".onion/", "http://" + "b" * 56 + ".onion/page"
AHMIA = "http://" + "f" * 56 + ".onion/search/?q={query}"


def page(*links):
    return "<html><title>results</title><body>" + "".join(f'<a href="{l}">{t}</a> ' for l, t in links) + "</body></html>"


def fetch_of(body, status=200, seen=None):
    def fetch(url):
        if seen is not None:
            seen.append(url)
        return status, "text/html", body.encode()
    return fetch


def fetch_by_path(pages, seen=None):
    """`pages` maps a url (matched exactly) to (status, body); a url not in it answers 404."""
    def fetch(url):
        if seen is not None:
            seen.append(url)
        status, body = pages.get(url, (404, ""))
        return status, "text/html", body.encode()
    return fetch


def ahmia_results(*links):
    """Ahmia's own markup: a result is a link to its own "/search/redirect" path, the real address inside `redirect_url`."""
    return "<ol class=\"searchResults\">" + "".join(
        f'<li class="result"><h4><a href="/search/redirect?search_term=x&redirect_url={l}">{t}</a></h4></li>' for l, t in links) + "</ol>"


def test_the_seed_list_is_onion_addresses_with_a_query_place_and_no_name_twice():
    assert len(SEED_ENGINES) >= 12 and len({n for n, _ in SEED_ENGINES}) == len(SEED_ENGINES)
    assert all("{query}" in t and t.startswith("http://") and ".onion" in t for _, t in SEED_ENGINES) and len(seed_hosts()) == len(SEED_ENGINES)


def test_the_adapter_gives_the_onion_links_of_the_answer_with_their_text_without_the_engines_own_and_without_repeats():
    own = "http://" + "e" * 56 + ".onion/about"
    seen = []
    adapter = template_adapter("E", ENGINE, fetch_of(page((A, "Alpha site"), (B, "Bravo"), (own, "About us"), (A, "Alpha again"), ("https://clear.example/x", "Clear"), (B + "#frag", "Bravo frag")), seen=seen))
    got = adapter("wind & tide")
    assert [(r.title, r.url, r.engine) for r in got] == [("Alpha site", A, "E"), ("Bravo", B, "E")]
    assert seen == ["http://" + "e" * 56 + ".onion/search?q=wind+%26+tide"]                      # the query is quoted, not spliced in


def test_an_engine_that_answers_with_an_error_fails_and_a_registry_of_seeds_searches_and_merges():
    with pytest.raises(OSError):
        template_adapter("E", ENGINE, fetch_of("", status=503))("x")
    three = [e for e in SEED_ENGINES[:4] if e[0] != "Ahmia"]                                  # Ahmia's own markup does not fit this generic stub page
    reg = build_registry(fetch_of(page((A, "Alpha"), (B, "Bravo"))), three)
    out = dsearch.search(reg, "wind")
    assert [h.url for h in out["hits"]] == [A, B] and sorted(out["asked"]) == sorted(n for n, _ in three) and out["failed"] == []
    assert all(len(h.engines) == 3 for h in out["hits"])                                       # three engines agree on each


def test_ahmia_reads_its_own_hidden_field_from_the_home_page_before_a_search_or_it_gets_nothing():
    home = "http://" + "f" * 56 + ".onion/"
    search_with_field = "http://" + "f" * 56 + ".onion/search/?q=wind&3a7c1f=90bb2e"
    search_without_field = "http://" + "f" * 56 + ".onion/search/?q=wind"
    home_body = '<form action="/search/" method="get"><input name="q"><input type="hidden" name="3a7c1f" value="90bb2e"></form>'
    seen = []
    adapter = ahmia_adapter("Ahmia", AHMIA, fetch_by_path({home: (200, home_body), search_with_field: (200, ahmia_results((A, "Alpha"), (B, "Gov&#x27;t site")))}, seen=seen))
    got = adapter("wind")
    assert [(r.title, r.url) for r in got] == [("Alpha", A), ("Gov't site", B)]             # an HTML entity in the title is decoded
    assert seen == [home, search_with_field]                                              # the form is read first, then the search carries its field

    seen2 = []
    home_body_no_field = '<form action="/search/" method="get"><input name="q"></form>'
    empty = ahmia_adapter("Ahmia", AHMIA, fetch_by_path({home: (200, home_body_no_field), search_without_field: (302, "")}, seen=seen2))
    assert empty("wind") == []                                                             # no field found: Ahmia redirects, 302 is not an error, just nothing
    assert seen2 == [home, search_without_field]

    with pytest.raises(OSError):
        ahmia_adapter("Ahmia", AHMIA, fetch_by_path({home: (503, "")}))("wind")


def test_ahmia_is_a_seed_engine_wired_to_its_own_adapter_in_a_built_registry():
    template = next(t for n, t in SEED_ENGINES if n == "Ahmia")
    home = f"http://{template.format(query='x').split('/', 3)[2]}/"
    search = f"{template.format(query='tor')}&ab1234=cd5678"
    seen = []
    reg = build_registry(fetch_by_path({home: (200, '<input type="hidden" name="ab1234" value="cd5678">'), search: (200, "")}, seen=seen), SEED_ENGINES)
    reg.engines["Ahmia"].adapter("tor")
    assert seen == [home, search]                                                          # the generic adapter would have gone straight to the search address
