"""The seed engines and the generic adapter, on stand-in pages."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from darkweb import search as dsearch                      # noqa: E402
from darkweb.seed import SEED_ENGINES, build_registry, seed_hosts, template_adapter   # noqa: E402

ENGINE = "http://" + "e" * 56 + ".onion/search?q={query}"
A, B = "http://" + "a" * 56 + ".onion/", "http://" + "b" * 56 + ".onion/page"


def page(*links):
    return "<html><title>results</title><body>" + "".join(f'<a href="{l}">{t}</a> ' for l, t in links) + "</body></html>"


def fetch_of(body, status=200, seen=None):
    def fetch(url):
        if seen is not None:
            seen.append(url)
        return status, "text/html", body.encode()
    return fetch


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
    reg = build_registry(fetch_of(page((A, "Alpha"), (B, "Bravo"))), SEED_ENGINES[:3])
    out = dsearch.search(reg, "wind")
    assert [h.url for h in out["hits"]] == [A, B] and sorted(out["asked"]) == sorted(n for n, _ in SEED_ENGINES[:3]) and out["failed"] == []
    assert all(len(h.engines) == 3 for h in out["hits"])                                       # three engines agree on each
