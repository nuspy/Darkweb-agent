"""The vault section for dark web secrets: only its own names, placeholders filled from it alone."""
import pytest

from darkweb.vaultsection import DarkVault, SectionError


class FakeVault:
    def __init__(self):
        self.data = {"bank": {"password": "TOP-SECRET"}}

    def put(self, name, kind, label, fields):
        self.data[name] = dict(fields)

    def reveal(self, name, field):
        return self.data[name][field]

    def names(self):
        return list(self.data)

    def delete(self, name):
        del self.data[name]


def test_the_section_lists_and_keeps_only_its_own_names_and_never_shows_the_rest_of_the_vault():
    v = FakeVault()
    d = DarkVault(v)
    d.put("market", user="me", password="p4ss")
    assert d.names() == ["market"] and set(v.data) == {"bank", "darkweb:market"}
    d.forget("market")
    assert d.names() == []
    with pytest.raises(SectionError):
        d.put("bad name!", password="x")
    with pytest.raises(SectionError):
        d.put("empty")


def test_a_placeholder_is_filled_from_the_section_and_a_name_outside_it_is_an_error_not_a_lookup():
    v = FakeVault()
    d = DarkVault(v)
    d.put("market", user="me", password="p4ss")
    text = "login {{darkweb:market.user}} / {{darkweb:market.password}}"
    assert d.placeholders(text) == ["darkweb:market.user", "darkweb:market.password"] and d.resolve(text) == "login me / p4ss"
    with pytest.raises(SectionError, match="not in the dark web section"):
        d.resolve("{{darkweb:bank.password}}")
    assert "TOP-SECRET" not in d.resolve("{{vault:bank.password}} stays as it is")                  # the normal vault's placeholder is not touched here
