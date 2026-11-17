"""Discovery on a stand-in dark web: a dict of pages instead of Tor."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from darkweb import discovery                    # noqa: E402
from darkweb.discovery import Index, crawl, probe  # noqa: E402

A, B, C, D = ("http://" + c * 56 + ".onion/" for c in "abcd")


def page(title, *links, body="text about wind and tide"):
    anchors = "".join(f'<a href="{l}">link</a>' for l in links)
    return ("200", f"<html><title>{title}</title><body><p>{body}</p>{anchors}</body></html>")


class Web:
    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def __call__(self, url):
        self.asked.append(url)
        if url not in self.pages:
            raise OSError("no route")
        status, html = self.pages[url]
        return int(status), "text/html", html.encode()


def test_the_crawl_follows_onion_links_to_the_depth_and_indexes_what_it_read():
    web = Web({A: page("Alpha", B + "one", C), B + "one": page("Bravo one", D), C: page("Charlie"), D: page("Delta")})
    idx = Index()
    got = crawl(idx, [A, "https://clear.example/"], web, depth=1)
    assert got == {"read": 3, "failed": 0, "skipped": 0}                          # A, and the two pages it links to; D is two levels away; the clear address is not a seed
    assert D not in web.asked and "https://clear.example/" not in web.asked
    assert [h["title"] for h in idx.search("wind tide")] and idx.known(A)
    assert crawl(idx, [A], web, depth=1)["read"] == 0                             # nothing already read is read again


def test_a_site_is_scored_by_the_other_sites_that_link_to_it_and_never_by_itself():
    web = Web({A: page("A", C, A + "self"), B: page("B", C), C: page("C", A + "self"), A + "self": page("A self", C)})
    idx = Index()
    crawl(idx, [A, B], web, depth=1)
    by = {s.host: s for s in idx.sites()}
    ha, hb, hc = (h for h in ("a" * 56 + ".onion", "b" * 56 + ".onion", "c" * 56 + ".onion"))
    assert by[hc].confirmations == 2 and by[ha].confirmations == 1 and by[hb].confirmations == 0
    assert by[hc].score > by[ha].score > by[hb].score
    assert idx.sites()[0].host == hc


def test_limits_stop_the_crawl_and_a_failing_page_is_counted_not_fatal():
    many = {A: page("root", *[A + f"p{i}" for i in range(10)])}
    many.update({A + f"p{i}": page(f"p{i}") for i in range(10)})
    idx = Index()
    got = crawl(idx, [A], Web(many), depth=1, max_pages=4)
    assert got["read"] == 4
    idx2 = Index()
    got2 = crawl(idx2, [A], Web(many), depth=1, per_site=3)
    assert got2["read"] == 3 and got2["skipped"] >= 1
    web = Web({A: page("root", B, C), C: page("ok")})                              # B has no route
    got3 = crawl(Index(), [A], web, depth=1)
    assert got3["read"] == 2 and got3["failed"] == 1
    asked = []
    assert crawl(Index(), [A], Web({A: page("x")}), depth=0, cancel=lambda: True)["cancelled"] == 1 and asked == []


def test_search_matches_words_and_cannot_carry_search_syntax():
    idx = Index()
    crawl(idx, [A], Web({A: page("Harbour notes", body="the tide table of the harbour")}), depth=0)
    assert [h["url"] for h in idx.search("harbour tide")] == [A]
    assert idx.search("harbour OR zebra") == []                                    # words only: the operator is a plain word that no page has
    assert idx.search('"') == [] and idx.search("   ") == [] and idx.search("zzz") == []


def test_engine_candidates_are_the_live_sites_that_say_they_search():
    web = Web({A: page("Onion search engine", body="search the dark web here"), B: page("A shop"), C: page("Plain", B)})
    idx = Index()
    crawl(idx, [A, B, C], web, depth=0)
    assert idx.engine_candidates() == ["a" * 56 + ".onion"]


def test_probes_mark_a_site_dead_after_repeated_failures_and_alive_again_when_it_answers():
    now = [1000.0]
    idx = Index(clock=lambda: now[0])
    crawl(idx, [A], Web({A: page("A", B)}), depth=1)
    hb = "b" * 56 + ".onion"
    assert any(s.host == hb and s.alive for s in idx.sites())
    down = Web({})
    for _ in range(discovery.DEAD_AFTER):
        probe(idx, down, [hb])
    assert [s.host for s in idx.sites()][-1] == hb and not next(s for s in idx.sites() if s.host == hb).alive
    probe(idx, Web({f"http://{hb}/": page("back")}), [hb])
    assert next(s for s in idx.sites() if s.host == hb).alive


def test_due_probes_name_the_hosts_not_asked_for_a_while_the_never_asked_first():
    now = [0.0]
    idx = Index(clock=lambda: now[0])
    crawl(idx, [A], Web({A: page("A", B)}), depth=0)
    assert idx.due_probes()[0] == "b" * 56 + ".onion"                                # linked but never asked
    now[0] = 10.0
    probe(idx, Web({f"http://{'b' * 56}.onion/": page("b")}), ["b" * 56 + ".onion"])
    assert "b" * 56 + ".onion" not in idx.due_probes()
    now[0] += discovery.PROBE_EVERY_S + 1
    assert "b" * 56 + ".onion" in idx.due_probes()
