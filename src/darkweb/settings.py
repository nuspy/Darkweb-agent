"""The settings of the dark web option: one switch and, below it, what the option may do. They are kept in the host's profiles; this module gives the defaults and checks a stored value."""
from __future__ import annotations

from typing import Any, Dict

DEFAULTS: Dict[str, Any] = {
    "darkweb": False,
    "search": True,
    "read": True,
    "browse": False,
    "write": False,
    "send": False,
    "leak_archives": True,
    "watches": False,
    "navigation": "default",
}
NAVIGATION = ("default", "own", "agent-browser")      # "default": whatever the host app's own default browser is


class SettingsError(ValueError):
    pass


def merge(stored: Any) -> Dict[str, Any]:
    """The settings with the defaults under what is stored. An unknown key or a value of the wrong kind is an error naming it."""
    out = dict(DEFAULTS)
    for key, value in (stored or {}).items():
        if key not in DEFAULTS:
            raise SettingsError(f"unknown dark web setting: {key}")
        if key == "navigation":
            if value not in NAVIGATION:
                raise SettingsError("navigation: one of " + ", ".join(NAVIGATION))
        elif not isinstance(value, bool):
            raise SettingsError(f"{key}: true or false")
        out[key] = value
    return out


def allowed(settings: Dict[str, Any], what: str) -> bool:
    """Whether `what` (search, read, write, send, leak_archives, watches) may be done: the switch is on and so is the setting."""
    return bool(settings.get("darkweb")) and bool(settings.get(what))
