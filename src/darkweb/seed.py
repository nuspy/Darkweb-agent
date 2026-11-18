"""The onion search engines the package starts with, and the adapter that turns any of them into results.

The list is a starting point, never a limit (the crawler adds the engines it finds). An engine's page is read with the text reader, so no script runs; its results are the onion links of the
page that are not the engine's own, each with the text it is written with. This does not depend on how an engine lays out its page: a result on another onion host is a result."""
from __future__ import annotations

import html
import re
from typing import Callable, Dict, List

from urllib.parse import unquote

from darkweb.engines import Registry, Result
from darkweb.reader import Fetch, read
from darkweb.tor import host_of, is_onion

_HIDDEN_FIELD = re.compile(r'name="([0-9a-f]{4,16})"\s+value="([0-9a-f]{4,16})"')   # Ahmia's anti-bot field: random name and value, reread on every search
_AHMIA_LINK = re.compile(r'<a\s+href="/search/redirect\?[^"]*?redirect_url=(?P<url>[^"&]+)[^"]*"[^>]*>(?P<text>.*?)</a>', re.S)   # a result wraps the real address in its own link
_TAG = re.compile(r"<[^>]+>")

# name, address with {query}; the names and addresses are data taken from the projects named in NOTICE.md
SEED_ENGINES = [
    ("Ahmia", "http://juhanurmihxlp77nkq76byazcldy2hlmovfu2epvl5ankdibsot4csyd.onion/search/?q={query}"),
    ("OnionLand", "http://3bbad7fauom4d6sgppalyqddsqbf5u5p56b5k5uk2zxsy3d6ey2jobad.onion/search?q={query}"),
    ("Torgle", "http://iy3544gmoeclh5de6gez2256v6pjh4omhpqdh2wpeeppjtvqmjhkfwad.onion/torgle/?query={query}"),
    ("Amnesia", "http://amnesia7u5odx5xbwtpnqk3edybgud5bmiagu75bnqx2crntw5kry7ad.onion/search?query={query}"),
    ("Kaizer", "http://kaizerwfvp5gxu6cppibp7jhcqptavq3iqef66wbxenh6a2fklibdvid.onion/search?q={query}"),
    ("Anima", "http://anima4ffe27xmakwnseih3ic2y7y3l6e7fucwk4oerdn4odf7k74tbid.onion/search?q={query}"),
    ("Tornado", "http://tornadoxn3viscgz647shlysdy7ea5zqzwda7hierekeuokh5eh5b3qd.onion/search?q={query}"),
    ("TorNet", "http://tornetupfu7gcgidt33ftnungxzyfq2pygui5qdoyss34xbgx2qruzid.onion/search?q={query}"),
    ("Torland", "http://torlbmqwtudkorme6prgfpmsnile7ug2zm4u3ejpcncxuhpu4k2j4kyd.onion/index.php?a=search&q={query}"),
    ("Find Tor", "http://findtorroveq5wdnipkaojfpqulxnkhblymc7aramjzajcvpptd4rjqd.onion/search?q={query}"),
    ("Excavator", "http://2fd6cemt4gmccflhm6imvdfvli3nf7zn6rfrwpsy7uhxrgbypvwf5fad.onion/search?query={query}"),
    ("Onionway", "http://oniwayzz74cv2puhsgx4dpjwieww4wdphsydqvf5q7eyz4myjvyw26ad.onion/search.php?s={query}"),
    ("Tor66", "http://tor66sewebgixwhcqfnp5inzp5x5uohhdy3kvtnyfxc2e5mxiuh34iid.onion/search?q={query}"),
    ("OSS", "http://3fzh7yuupdfyjhwt3ugzqqof6ulbcl27ecev33knxe3u7goi3vfn2qqd.onion/oss/index.php?search={query}"),
    ("Torgol", "http://torgolnpeouim56dykfob6jh5r2ps2j73enc42s2um4ufob3ny4fcdyd.onion/?q={query}"),
    ("The Deep Searches", "http://searchgf7gdtauh7bhnbyed4ivxqmuoat3nm6zfrg3ymkq6mtnpye3ad.onion/search?q={query}"),
]


def quote(query: str) -> str:
    from urllib.parse import quote_plus
    return quote_plus(query.strip()[:200])


def _results_from(page, name: str, own: str) -> List[Result]:
    """The onion links of a fetched page that are not the engine's own, each once, with the text it is written with."""
    if page.status >= 400 or page.status == 0:
        raise OSError(f"{name}: HTTP {page.status}")
    out, seen = [], set()
    for link in page.links:
        if not is_onion(link) or host_of(link) == own or link in seen:
            continue
        seen.add(link)
        out.append(Result(page.link_text.get(link) or link, link, "", name))
    return out


def template_adapter(name: str, template: str, fetch: Fetch) -> Callable[[str], List[Result]]:
    """An adapter for an engine whose search address is `template` (with `{query}`): the onion links of its answer that are on another host than the engine's, each once, with their text."""
    own = host_of(template.format(query="x"))

    def adapter(query: str) -> List[Result]:
        return _results_from(read(template.format(query=quote(query)), fetch), name, own)
    return adapter


def ahmia_adapter(name: str, template: str, fetch: Fetch) -> Callable[[str], List[Result]]:
    """Ahmia needs two things the generic adapter cannot give it. First, its search redirects to its own home page, with no results, unless the query
    carries the hidden anti-bot field its search form holds (a random name and value, served fresh on each page): this reads the home page first for
    that field, then searches with it added. Second, a result is not a plain link to the site found: it is a link back to Ahmia's own "/search/redirect"
    path, with the real address inside its `redirect_url` parameter, so the generic rule (a link on another onion host is a result) would see every
    one of them as Ahmia's own and keep none; this reads that parameter out of each one instead."""
    home = f"http://{host_of(template.format(query='x'))}/"
    own = host_of(template.format(query="x"))

    def adapter(query: str) -> List[Result]:
        status, ctype, body = fetch(home)
        if status >= 400 or status == 0:
            raise OSError(f"{name}: HTTP {status} fetching its own search form")
        found = _HIDDEN_FIELD.search(body.decode("utf-8", "replace"))
        extra = f"&{found.group(1)}={found.group(2)}" if found else ""
        status2, ctype2, body2 = fetch(template.format(query=quote(query)) + extra)
        if status2 >= 400 or status2 == 0:
            raise OSError(f"{name}: HTTP {status2}")
        out, seen = [], set()
        for m in _AHMIA_LINK.finditer(body2.decode("utf-8", "replace")):
            url = unquote(m.group("url")).split("#")[0]
            if not is_onion(url) or host_of(url) == own or url in seen:
                continue
            seen.add(url)
            title = " ".join(html.unescape(_TAG.sub(" ", m.group("text"))).split())[:200]
            out.append(Result(title or url, url, "", name))
        return out
    return adapter


ADAPTERS: Dict[str, Callable[[str, str, Fetch], Callable[[str], List[Result]]]] = {"Ahmia": ahmia_adapter}


def build_registry(fetch: Fetch, engines: List[tuple] = SEED_ENGINES, registry: Registry | None = None) -> Registry:
    """A registry with the seed engines and their adapters; an engine in `ADAPTERS` gets its own instead of the generic one."""
    reg = registry or Registry()
    for name, template in engines:
        make = ADAPTERS.get(name, template_adapter)
        reg.add(name, template.format(query="x"), make(name, template, fetch))
    return reg


def seed_hosts() -> Dict[str, str]:
    return {host_of(t.format(query="x")): n for n, t in SEED_ENGINES}
