"""The onion search engines the package starts with, and the adapter that turns any of them into results.

The list is a starting point, never a limit (the crawler adds the engines it finds). An engine's page is read with the text reader, so no script runs; its results are the onion links of the
page that are not the engine's own, each with the text it is written with. This does not depend on how an engine lays out its page: a result on another onion host is a result."""
from __future__ import annotations

from typing import Callable, Dict, List

from darkweb.engines import Registry, Result
from darkweb.reader import Fetch, read
from darkweb.tor import host_of, is_onion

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


def template_adapter(name: str, template: str, fetch: Fetch) -> Callable[[str], List[Result]]:
    """An adapter for an engine whose search address is `template` (with `{query}`): the onion links of its answer that are on another host than the engine's, each once, with their text."""
    own = host_of(template.format(query="x"))

    def adapter(query: str) -> List[Result]:
        url = template.format(query=quote(query))
        page = read(url, fetch)
        if page.status >= 400 or page.status == 0:
            raise OSError(f"{name}: HTTP {page.status}")
        out, seen = [], set()
        for link in page.links:
            if not is_onion(link) or host_of(link) == own or link in seen:
                continue
            seen.add(link)
            out.append(Result(page.link_text.get(link) or link, link, "", name))
        return out
    return adapter


def build_registry(fetch: Fetch, engines: List[tuple] = SEED_ENGINES, registry: Registry | None = None) -> Registry:
    """A registry with the seed engines and their adapters."""
    reg = registry or Registry()
    for name, template in engines:
        reg.add(name, template.format(query="x"), template_adapter(name, template, fetch))
    return reg


def seed_hosts() -> Dict[str, str]:
    return {host_of(t.format(query="x")): n for n, t in SEED_ENGINES}
