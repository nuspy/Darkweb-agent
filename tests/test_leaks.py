"""The published leak archives: the seed list, the ones a person adds, and a search that asks each archive's own page."""
import pytest

from darkweb import leaks


def page(*links):
    body = "<html><body>" + "".join(f'<a href="{h}">{t}</a>' for h, t in links) + "<script>var x='<a href=\"http://z.example/\">no</a>'</script></body></html>"
    return lambda url: (200, "text/html", body.encode())


def test_the_seed_archives_are_public_sites_and_every_search_address_has_the_place_for_the_words(tmp_path):
    store = leaks.Store(tmp_path / "leaks.json")
    seeds = store.list()
    assert [a.name for a in seeds][:2] == ["Distributed Denial of Secrets", "WikiLeaks"]
    assert all(a.address.startswith("https://") and not a.own for a in seeds)
    assert all("{query}" in a.search for a in seeds if a.search)


def test_an_added_archive_is_kept_and_checked_and_only_it_can_be_removed(tmp_path):
    store = leaks.Store(tmp_path / "leaks.json")
    out = store.add("My archive", "https://leaks.example/", "https://leaks.example/find?q={query}", "Something")
    assert out[-1].own and out[-1].name == "My archive" and leaks.Store(tmp_path / "leaks.json").list()[-1].search.endswith("{query}")
    for bad in (("", "https://a.example/"), ("x", "ftp://a.example/"), ("x", "https://a.example/", "https://a.example/s"), ("WikiLeaks", "https://a.example/")):
        with pytest.raises(leaks.LeakError):
            store.add(*bad)
    with pytest.raises(leaks.LeakError):
        store.remove("WikiLeaks")
    assert [a.name for a in store.remove("my archive")] == [a.name for a in leaks.SEED_ARCHIVES]


def test_a_search_keeps_the_links_of_the_archive_host_with_their_words_and_skips_script_text(tmp_path):
    a = leaks.Archive("A", "https://leaks.example/", "https://leaks.example/s?q={query}")
    got = leaks.hits_of(a, "wire transfers", page(("/doc/1", "First  document"), ("https://other.example/x", "elsewhere"), ("/doc/1", "again"), ("https://leaks.example/", "home")))
    assert got["hits"] == [{"url": "https://leaks.example/doc/1", "title": "First document"}] and "wire+transfers" in got["address"]


def test_an_archive_without_a_search_gives_its_front_page_and_one_that_fails_does_not_stop_the_others():
    no_search = leaks.Archive("C", "https://c.example/")
    broken = leaks.Archive("B", "https://b.example/", "https://b.example/s?q={query}")
    good = leaks.Archive("G", "https://g.example/", "https://g.example/s?q={query}")

    def fetch_for(a):
        if a is broken:
            raise OSError("no route")
        return page(("/d", "doc"))

    out = leaks.search_all([no_search, broken, good], "x", fetch_for)["results"]
    assert out[0]["searched"] is False and out[0]["address"] == "https://c.example/"
    assert "no route" in out[1]["error"] and out[2]["hits"][0]["url"] == "https://g.example/d"
    assert leaks.fenced({"q": 1}).startswith("<<DARK WEB PAGE")
