"""The person's own pinned onion search engines and page directories: the store (add, enable, remove) and asking them, same mechanics as a seed engine."""
import pytest

from darkweb import customsearch

E1 = "d" * 56 + ".onion"
A = "a" * 56 + ".onion"


def page(*links):
    body = "<html><body>" + "".join(f'<a href="{h}">{t}</a>' for h, t in links) + "</body></html>"
    return lambda url: (200, "text/html", body.encode())


def test_a_source_must_be_an_onion_address_with_a_place_for_the_query(tmp_path):
    store = customsearch.Store(tmp_path / "custom.json")
    for bad in (("", f"http://{E1}/s?q={{query}}"), ("x", f"http://{E1}/s"), ("x", "https://example.com/s?q={query}")):
        with pytest.raises(customsearch.CustomSearchError):
            store.add("engines", *bad)
    with pytest.raises(customsearch.CustomSearchError):
        store.add("onions", "x", f"http://{E1}/s?q={{query}}")


def test_the_two_kinds_are_kept_apart_and_only_an_existing_entry_can_be_toggled_or_removed(tmp_path):
    store = customsearch.Store(tmp_path / "custom.json")
    store.add("engines", "Mine", f"http://{E1}/s?q={{query}}")
    store.add("directories", "A directory", f"http://{A}/d?q={{query}}")
    assert [s.name for s in store.list("engines")] == ["Mine"] and [s.name for s in store.list("directories")] == ["A directory"]
    assert store.list_all().keys() == {"engines", "directories"}
    with pytest.raises(customsearch.CustomSearchError):
        store.set_enabled("engines", "nope", False)
    store.set_enabled("engines", "mine", False)
    assert store.list("engines")[0].enabled is False
    with pytest.raises(customsearch.CustomSearchError):
        store.remove("directories", "nope")
    assert customsearch.Store(tmp_path / "custom.json").remove("engines", "Mine") == []


def test_adding_the_same_name_again_replaces_it_and_the_file_keeps_only_what_was_added(tmp_path):
    store = customsearch.Store(tmp_path / "custom.json")
    store.add("engines", "Mine", f"http://{E1}/s?q={{query}}")
    store.add("engines", "mine", f"http://{A}/s?q={{query}}")
    assert len(store.list("engines")) == 1 and store.list("engines")[0].url == f"http://{A}/s?q={{query}}"


def test_asking_the_sources_skips_disabled_ones_and_a_failing_one_does_not_stop_the_others():
    good = customsearch.Source("Good", f"http://{E1}/s?q={{query}}")
    off = customsearch.Source("Off", f"http://{A}/s?q={{query}}", enabled=False)
    broken = customsearch.Source("Broken", f"http://{'b' * 56}.onion/s?q={{query}}")

    def fetch(url):
        if "b" * 10 in url:
            raise OSError("no route")
        return page((f"http://{A}/found", "A result"))(url)
    answers, failed = customsearch.search_custom([good, off, broken], "x", fetch)
    assert set(answers) == {"Good"} and failed == ["Broken"] and answers["Good"][0].url == f"http://{A}/found"
