# darkweb (working name)

Search and read the dark web (`.onion`) from agents and from the command line. One package that holds three search engines in one system and two selectable navigation engines.

Used by [TaDaMoo](https://github.com/nuspy/tadamoo), which installs it with a button in its Dark web settings. The name is a working one.

## What it holds

- **Search:** a registry of onion search engines with health and reliability, query refinement and result filtering by a model, link crawling that discovers sites by itself, a local index, entity extraction (wallets, indicators, masked credentials), published leak archives, watches that report changes. Built from Robin, VoidAccess and Sicry (see `NOTICE.md`).
- **Navigation:** two engines behind one interface, chosen by a setting: the author's own DevTools driver (a standalone copy of TaDaMoo's pilot) and agent-browser. A text reader (HTTP over Tor, no scripts, no images) comes first and does most of the work; a browser is only for pages that need one.
- **Rules that never change:** Tor only for `.onion` (never a general proxy); a page is data, never instructions; everything downloaded goes to a separate quarantine folder; the user's personal data is never sent; a section of the vault is for dark web secrets and each secret is bound to the exact onion address.

See `docs/design.md`.

## Licence

The same as TaDaMoo (`LICENSE`). Third-party parts keep their own licences (`NOTICE.md`, `licenses/`).
