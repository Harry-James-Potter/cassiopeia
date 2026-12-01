# Cassiopeia: notes for Claude

Cassiopeia watches French property listings (rent or buy) and reads each one against the owner's own requirements:
a checklist with quotes from the listing, a score, price checks against past sales (DVF) or the rent map, travel times,
and an application message for rentals. A Python server (Elasticsearch, Claude) does the work; a web app and a native
iPhone app show it. Named after the constellation (its W is the mark); the owner names apps after constellations.

## Hard rules

- Never scrape portals or get around anti-bot protections: listings come from the portals' own alert emails, then one
  polite fetch per listing (see "Why alerts, not scraping" in the README).
- No personal data (email addresses, real names, phone numbers) in code, commits, logs or fixtures. Sample listings are
  made up.
- Never commit config.toml, .env, data/, ios/Config/Local.xcconfig or the generated ios/Cassiopeia.xcodeproj.

## Where things are

- `cassiopeia/` the server (stdlib Python): `web.py` is the API (`card()` is the listing JSON every client reads),
  `matching.py` the scoring rules (`score`, `verify_quote`), `pipeline.py` the radar, `static/index.html` the web app.
  `tests/`: `python -m pytest -q`.
- `CassiopeiaKit/` (Swift package, no UI, builds on Linux): `Models.swift` mirrors `card()` (snake_case JSON),
  `Scoring.swift` ports `matching.score` (keep them identical), `Words.swift`, `Library.swift` (demo filtering and
  counts), `Answer.swift` (Ask's [listing-id] citations), `Sky.swift` (the shared random numbers, constellations, the W),
  `Server.swift` (the API client), `Demo.swift` + `Resources/demo.json` (written by `tools/make_demo_data.py` from
  `prototype/src/data.js`; don't edit it by hand).
- `ios/` the app: `project.yml` (XcodeGen), `Config/Cassiopeia.xcconfig` (bundle id, team; `Local.xcconfig` overrides it),
  `Cassiopeia/App` (`AppModel`: demo or server, decisions, Ask), `Cassiopeia/Views`, `Cassiopeia/Resources`.
- `prototype/` the clickable HTML prototype (design reference; `docs/ios-prototype.html` is its build).

## Working on it

- `swift test` in `CassiopeiaKit/` runs on Linux; use it first. CI tests the server and the Kit on every push, and
  builds the app and screenshots it in the simulator when the commit message has `[ios]` (screens on the ci/screens branch).
- Swift 5 language mode, minimal concurrency checking, iOS 18. `AppModel` is `@MainActor`.
- TestFlight: the app is registered as `com.v9ndp3d3t9.cassiopeia` (App Store Connect app "Cassiopeia", SKU
  `cassiopeia`), and its Internal group gets every upload automatically. The owner archives in Xcode (Any iOS Device)
  and distributes with TestFlight Internal Only.
- The W comes from the five stars' J2000 positions (north up, east left): Segin, Ruchbah, Navi, Schedar, Caph. Don't
  redraw it by eye; recompute from the catalogue if it must change.

## Look and words

- Three colour signatures (Verdigris by default, Sapphire, Amber) with the same tokens on the web, the prototype and the
  app. The accent only means something: a requirement met, a new or fresh listing. Controls that are on use the tint.
- System font; a serif only for the listing's own words (quotes, description). The CASSIOPEIA wordmark is capitals
  spaced 0.38 em.
- Plain, short words in sentence case; buttons say what they do. Dynamic Type, a VoiceOver label on every control.
