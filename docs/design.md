# Design

Five phases, each with tests that use stand-ins (no network, no Tor).

1. **Base:** Tor process manager (SOCKS only, `.onion` only), the safe text reader, the quarantine folder, the vault section for dark web secrets, the settings keys.
2. **Engines and search:** engine registry with health and reliability, fan-out search in parallel, query refinement and result filtering by a model.
3. **Discovery:** seeds, link crawler, local index (full text), scoring by independent confirmation, liveness probes.
4. **Extraction and leaks:** wallets, indicators, masked credentials; the list of published leak archives (searched in the clear when they have a clear copy, over Tor when they are onion).
5. **Continuity:** watches with differences, writing and sending data (never personal data), exports.

Navigation: the text reader does reading; a browser is used only when a page needs one (script, sign-in, form, a CAPTCHA the person solves). The own driver and agent-browser share the same interface (`darkweb.navigation`).

Parallelism: a search fans out inside one call (engines and pages at once, with a limit); long searches run as background jobs that report progress and leave their results in the index.

Settings (kept in TaDaMoo's profiles, also from the mobile app): `darkweb` (on or off) and below it search, read, write and send, leak archives, watches, and the navigation engine.
