"""The vault section for dark web secrets: names, passwords and keys that an agent may use on onion sites, kept apart from the person's own vault.

The section is a name prefix over the host's vault (`put`, `reveal`, `names`, `delete`, given by the host). An agent reaches only names with the prefix: the rest of the vault is not
visible from here, so a secret of the person is never used on a dark web page unless the person copies it into the section on purpose. `resolve` fills `{{darkweb:NAME.field}}` in a text
the agent wrote, just before it is typed into a page; the filled text is never given back to the model."""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Protocol

PREFIX = "darkweb:"
_PLACEHOLDER = re.compile(r"\{\{darkweb:([A-Za-z0-9_.-]{1,60})\.([a-z]{1,20})\}\}")
_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,60}$")


class VaultLike(Protocol):
    def put(self, name: str, kind: str, label: str, fields: Dict[str, str]) -> Any: ...
    def reveal(self, name: str, field: str) -> str: ...
    def names(self) -> List[str]: ...
    def delete(self, name: str) -> Any: ...


class SectionError(ValueError):
    pass


class DarkVault:
    def __init__(self, vault: VaultLike) -> None:
        self._v = vault

    @staticmethod
    def _entry(name: str) -> str:
        if not isinstance(name, str) or not _NAME.match(name):
            raise SectionError("a name is letters, digits, dot, dash or underscore, at most 60 characters")
        return PREFIX + name

    def put(self, name: str, label: str = "", **fields: str) -> None:
        if not fields:
            raise SectionError("give at least one field (user, password, key...)")
        self._v.put(self._entry(name), kind="secret", label=label or f"Dark web: {name}", fields={k: str(v) for k, v in fields.items()})

    def names(self) -> List[str]:
        """The names in the section, without the prefix: the rest of the vault is never listed."""
        return sorted(n[len(PREFIX):] for n in self._v.names() if n.startswith(PREFIX))

    def forget(self, name: str) -> None:
        self._v.delete(self._entry(name))

    def resolve(self, text: str) -> str:
        """`text` with each `{{darkweb:NAME.field}}` replaced by the secret. A placeholder for a name that is not in the section is an error, never a lookup in the rest of the vault."""
        def fill(m: "re.Match[str]") -> str:
            if m.group(1) not in self.names():
                raise SectionError(f"{m.group(1)} is not in the dark web section of the vault")
            return str(self._v.reveal(PREFIX + m.group(1), m.group(2)))
        return _PLACEHOLDER.sub(fill, text)

    @staticmethod
    def placeholders(text: str) -> List[str]:
        """The placeholders in a text, as the agent wrote them (`darkweb:NAME.field`), to show the person what is about to be used."""
        return [f"darkweb:{a}.{b}" for a, b in _PLACEHOLDER.findall(text)]
