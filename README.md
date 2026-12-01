# Cassiopeia

Cassiopeia watches French property listings for you, to rent or to buy, and reads each one against
**your own requirements**, including the ones no portal has a filter for. Every requirement gets a
verdict and the sentence from the listing that proves it. Purchases are checked against real past
sales and rentals against the government rent map. Travel times to your places are worked out, and
the good listings reach your phone. A matching rental comes with an application message, written
for that flat and ready to paste.

Named after Cassiopeia, the W in the northern sky. Seen from France it never sets: like the app's
watch on the market, it is there every night of the year.

<p>
  <img src="docs/list.png" alt="The sky of watches at the top, each a constellation, above the listings to review" width="250">
  <img src="docs/detail.png" alt="A listing opened on the phone: photos, price, the watch's constellation with 4 of 5 requirements met" width="250">
</p>
<p><img src="docs/desktop.png" alt="Desktop: listings on the left, the selected house on the right" width="760"></p>

```
 portal alerts ──► radar worker ────────────────────────────────────────► Elasticsearch ───► push
 (leboncoin,       1. read the alert emails (IMAP)                       listings, checklists,      (ntfy /
  SeLoger,         2. open each new listing once, politely               prices, travel times,       Telegram)
  Bien'ici, PAP…)  3. which watches' filters does it pass?               embeddings, your notes
                   4. Claude reads it once for all of them (+ photos)    alerts: one per watch ──┘
                   5. checklist per watch, quotes verified, score
                   6. price vs past sales (DVF) or the rent map
                   7. travel times to your places (IGN)
 web app / CLI ─── Ask: plan → keyword + meaning + best matches (fused) → Claude answers, citing listings
```

## What it does

- **Watches.** A watch is a saved search: rent or buy, the filters portals already have (type,
  price, area, surface, rooms), plus requirements in plain words: "a room of at least 50 m² for a
  table tennis table", "a lift if the flat is above the 2nd floor", "nice: a tram stop within 10
  minutes' walk". For every listing, Claude marks each requirement *met*, *probably met*, *not said*
  or *not met* and quotes the listing. Cassiopeia checks that the quote is really there and downgrades the
  verdict when it isn't. The 0–100 score is computed from the verdicts, not made up by the model, and
  a must-have that isn't met caps it at 40.
- **One constellation per watch.** Each requirement is a dot, like a star on a chart: filled when
  met, half-filled when probably met, an empty ring when the listing doesn't say, struck through when
  not met. The shape stays the same on every listing of a watch, so two listings compare at a glance.
- **Price check.** For a purchase: the price per m² against the median of the recorded sales (DVF)
  of the same type of home in the same town over the last 3 years, or within 5 km when the town has
  fewer than 8. For a rental: the rent per m² against the government rent map, charges included.
- **Travel times** by car and on foot to the places you list (work, school, club), from the free IGN
  route planner.
- **Rentals first.** Matching rentals get a top-priority push showing how long ago the listing
  appeared, and an application message in French, written from your profile and that listing.
  *Copy message, open listing* does both in one tap.
- **Ask and Find.** Ask questions across everything you've seen ("which one should I visit first?",
  "compare my 3 best flats"). Claude answers from your listings only and every listing it cites is a
  link. Find searches by meaning (French analyzer plus embeddings).
- **It remembers.** Price drops across portals, the same home on two portals merged, and your notes
  on rejected listings ("next to the motorway") taken into account for the next ones.
- **Web app and API.** A web app built for triage on the phone and the desktop, on a small JSON API
  that the iOS app will use too.

## The app

- **The sky.** Your watches sit at the top as constellations in a night sky. A watch's dots fill in
  when the best listing waiting for you meets those requirements, so you see how close your best
  candidate is before opening anything. Tap a constellation to switch watch.
- **An inbox for listings.** New matches land in *To review*. Shortlist or reject them and they move
  out (with Undo), so the list empties as you decide. *Show weaker matches* reveals the rest, and an
  amber dot on the photo marks what's new since your last visit.
- **One listing.** It opens as a sheet on the phone (the back gesture closes it) and in a side pane on
  the desktop. You get the checklist with the listing's own words as proof, the largest space drawn to
  scale, where the price sits among past sales, travel times, what to watch out for, the questions to
  ask, the full description, and for rentals the application message. Tap a dot to jump to its
  requirement.
- **Ask** sits at the bottom of the phone screen. The answer links every listing it mentions.
- **The mark** is Cassiopeia's W, projected from the five stars' catalogue positions (north up, as on
  a star chart), each dot sized by the star's brightness. While the first data loads, the app opens by
  drawing it star by star; a tap skips it.
- **A quiet look.** The system font (SF on Apple devices, Inter elsewhere) for everything Cassiopeia says,
  a serif only for the listing's own words, and amber only where it means something: a requirement
  met, a new or fresh listing.
- **Keys on the desktop:** J and K to move, S to shortlist, V visited, X to reject, O to open the
  listing, A to copy the application message and open the listing, / to ask.
- **From push to listing.** Set `[web] public_url` and tapping a push opens the listing in Cassiopeia
  instead of on the portal, ready to shortlist or apply.

## What the table tennis room reveals about current apps

A house with a 50 m² room for a table tennis table makes a good probe, because nothing about it is
a field. Trying to express it in today's apps shows where they stop. This is based on what they
publicly offer, not on hands-on tests.

1. **Filters stop at the fields.** You can filter on surface, rooms, garden or balcony, but not on the
   size of one room, a ceiling height, or "a barn I could convert". A 160 m² house with five 20 m²
   rooms and one with a 55 m² living room look the same in results and alerts.
2. **Search by sentence maps your words to the same fields.** SeLoger's
   [intelligent search](https://www.mysweetimmo.com/2026/09/11/immobilier-seloger-permet-de-chercher-un-bien-en-parlant/)
   spots the criteria in what you write or say, and leboncoin's
   [app in ChatGPT](https://mediaterranee.com/1832026-leboncoin-immo-lance-sa-recherche-immobiliere-directement-dans-chatgpt.html)
   searches its catalogue from a description. Both answer when you ask. A requirement with no
   matching criterion still can't be watched.
3. **Keyword search, where it exists, is literal.** "grande pièce" misses "séjour traversant de
   55 m²", and "grange" also finds a 12 m² shed.
4. **No proof.** A summary says "spacious". You still open the listing to see whether it says 55 m²
   or nothing at all.
5. **The facts that matter sit in the text and the floor plan:** room sizes, ceiling heights, "grange
   à rénover entièrement". Alerts don't read them.

Some things are already done well, so Cassiopeia doesn't try to replace them. Aggregators such as
[Jinka](https://investissement-locatif-avis.fr/jinka-avis/) merge duplicates across thousands of
sites and alert in real time. Bien'ici has offered
[search by travel time](https://www.mysweetimmo.com/2024/09/07/immobilier-comment-la-technologie-facilite-le-parcours-dachat/)
for years. Cassiopeia adds the time to *your* places on each listing and in the push.

## Why alerts, not scraping

French courts have ruled against apps that copied listings from the big portals in bulk (Jinka was
convicted after SeLoger and leboncoin sued), and those portals block bots anyway. So Cassiopeia uses the
feed the portals already give you: **their own email alerts**. You set them broad. Cassiopeia opens only
the listings they announce, one at a time with a pause, like you would. If a site answers with an
anti-bot challenge, Cassiopeia doesn't try to get around it: it keeps the alert text, and you can paste
the description in the app.

## Setup (about 20 minutes)

1. **A mailbox for the alerts.** A new Gmail address works well: turn on 2-Step Verification and
   create an *app password*. Any IMAP mailbox is fine.
2. **Alerts on each portal**, all sent to that address: leboncoin, SeLoger, Bien'ici, PAP,
   Logic-Immo, Figaro Immobilier, immobilier.notaires.fr, your regional portal, local agencies. Keep
   them as broad as your watches' filters: type, area, budget. **No keywords**: your requirements
   are Cassiopeia's job. Choose instant alerts, above all for rentals.
3. **Keys.** An Anthropic API key (console.anthropic.com) for Claude. A Voyage AI key for
   embeddings, or skip it and use a free local model (see below).
4. **Notifications.** Install the free *ntfy* app (iOS/Android) and subscribe to a long random topic
   name, such as `cassiopeia-7f3k9q2m` (on ntfy.sh the name is the only protection). Telegram also works.
5. **Configure.**
   ```bash
   cp config.example.toml config.toml   # [me], your [[watch]]es, [[place]]s, [mailbox] user, [notify] topic
   cp .env.example .env                 # IMAP password, ANTHROPIC_API_KEY, VOYAGE_API_KEY
   mkdir -p data
   ```
6. **Start** on any machine with Docker and about 3 GB of free memory (a NAS, a mini-PC, a small VPS):
   ```bash
   docker compose up -d
   docker compose run --rm radar market sync      # past sales and rent map (a few minutes)
   docker compose logs web | grep "access code"   # open http://<this machine>:8080 and enter it
   docker compose run --rm radar test-notify      # you should get a push
   ```
   For free local embeddings instead of Voyage, set `[embeddings] provider = "openai"`,
   `base_url = "http://ollama:11434/v1"`, `model = "bge-m3"`, `api_key_env = ""` in `config.toml`,
   then run `docker compose --profile local up -d` and `docker compose exec ollama ollama pull bge-m3`.

On its first start the radar reads the alerts of the last 7 days. Run `market sync` again after each
DVF release (spring and autumn). Outside your home network, reach the app through a VPN such as
Tailscale rather than opening the port to the internet.

## Writing good requirements

- One requirement per line, something a listing can confirm: "a ceiling of at least 2.6 m in that
  room" works better than "a nice volume".
- Requirements are must-haves. Start one with `nice:` for a nice-to-have: it counts half and never
  caps the score.
- Keep the filters in the filters (type, price, area, surface, rooms). Claude only reads listings
  that pass at least one watch's filters, which keeps the cost down.
- `fit_object` draws an object to scale inside the listing's largest space, with the room it needs:
  a table tennis table, a pool table, a piano, a workbench.
- Write `[me] profile` the way you'd introduce yourself to a landlord: it feeds the application
  messages. Leave out anything you wouldn't put in an application.
- After changing your requirements, run `reanalyze --all`.

## Everyday use

The web app covers most of it. The same things from the command line
(`docker compose run --rm radar <command>`):

```bash
watches                                             # your watches and their requirements
ask "which one should I visit first?"
search --watch nantes-flat                          # one watch, best match first
search "grange 30 km autour de Nantes max 400k"     # or flags: --transaction rent --min-space 50 --near Nantes
show leboncoin-3123456789                           # everything stored about a listing
mark leboncoin-3123456789 rejected --note "next to the motorway"
add https://www.pap.fr/annonces/... --text "pasted description"   # by hand, if the page can't be read
reanalyze --all                                     # after editing your watches
market sync                                         # refresh past sales and the rent map
score "Grange attenante de 150 m² au sol"           # what the rules alone find, no index needed
```

## The iPhone app

`ios/` is the native app (SwiftUI, iOS 18 or later, the iOS 26 design on iOS 26), with the same
screens as the prototype: the sky of watches, the listings with swipes (right to shortlist, left to
reject with a reason), a listing's page (checklist with the listing's own words, the room drawn to
scale with the table and its playing area, the price ruler, travel times, the application message,
questions for the agent), your watches, Ask, and You (server, appearance, colours). It opens on the
W being drawn. Until it's connected to your server, it shows the demo listings around Nantes.

Build it on your Mac (Xcode 26 and [XcodeGen](https://github.com/yonaskolb/XcodeGen): `brew install xcodegen`):

```bash
cd ios
xcodegen generate                      # makes Cassiopeia.xcodeproj (not committed)
open Cassiopeia.xcodeproj
```

`Config/Cassiopeia.xcconfig` holds the bundle ID and team the app is registered under. On another
Apple Developer account, set yours in `Config/Local.xcconfig` (not committed).

To send it to **TestFlight** (the app, its bundle ID and an *Internal* tester group are already set up
in [App Store Connect](https://appstoreconnect.apple.com)):

1. In Xcode, choose *Any iOS Device (arm64)*, then *Product › Archive*.
2. In the Organizer, *Distribute App › TestFlight Internal Only*, and keep *Manage Version and Build
   Number* on so each upload gets a new build number.
3. After processing (usually 5 to 15 minutes), the build goes to the Internal group by itself and
   shows in TestFlight on your iPhone. The app declares no special encryption, so there's no export
   question to answer.

Starting on another account: in App Store Connect, *Apps › + › New App* (iOS, your bundle ID, SKU
`cassiopeia`), then *TestFlight › Internal Testing › +* to make a group with automatic distribution.

To connect it: *You › Listings › Your server*, then the address (`192.168.1.20:8080` at home, or
`https://…` on the internet) and the access code (`docker compose logs web`).

`CassiopeiaKit/` is everything the app knows without its screens (listings and watches as the server
sends them, the scoring rules, words and numbers, the API, the sky's geometry, the demo data); it
builds and tests on Linux: `cd CassiopeiaKit && swift test`. The demo data comes from the prototype
through the server's own scoring rules: `python3 tools/make_demo_data.py`. The icon is drawn by
`python3 design/icon.py`.

## The API (for the iOS app)

Every call needs the access code in an `Authorization: Bearer <code>` header. (In the app,
*Shortlist* is the `interesting` status.) `docs/ios-prototype.html` is a clickable prototype of the
iPhone app with sample listings: open it in a browser to try the screens the API is shaped for.

| Call | Returns |
|---|---|
| `GET /api/watches` | your watches: requirements, filters, alert threshold, `fit_object` |
| `GET /api/listings?watch=&verdict=strong,possible,unknown&status=new&sort=score\|new\|price&q=` | listing cards, and counts per status and per verdict |
| `GET /api/listings/<id>` | one card, plus the photos, the description and Claude's full profile |
| `POST /api/ask` `{"question"}` | the answer, the listings it used, how the question was understood |
| `POST /api/listings/<id>/status` `{"status", "note"}` | marks a listing interesting, visited or rejected |
| `POST /api/add` `{"url", "text"}` | adds a listing by hand |

A card holds the facts (price, charges, deposit, surface, rooms, floor, town), the match for the
watch you asked for (score, verdict and each requirement with its status, quote and note), the
largest space, the price check, travel times, Claude's summary, cons, red flags, questions for the
agent, and the application message for rentals.

## How it works

**1. Basics and filters.** Price (or monthly rent, charges, deposit), surface, rooms, floor, town,
and whether it's a sale or a rental, read from the alert, the page and its structured data. The town
gives a location for distances and the INSEE code for price checks. Each watch's filters decide
whether the listing concerns it, and Claude is only called when one does.

**2. One Claude call per listing.** Claude Haiku reads the description, plus up to 4 photos with
floor plans first, and returns one structured profile for all the watches concerned: summary,
largest space with its size and ceiling, every room, condition, energy rating, costs, cons, red
flags, questions for the agent in French, the application message for rentals, and a verdict with a
quote for each requirement of each watch. It's told never to invent a figure: a size that appears
neither in the text nor on a floor plan is replaced by what the text says.

**3. Checklists and score.** Each quote is looked up in the listing, tolerant to accents and
spacing. A verdict whose quote isn't found drops a level (met → probably met). The score is the
weighted mean of the verdicts (met 1, probably 0.7, not said 0.4, not met 0), with nice-to-haves at
half weight. Strong is 75 and up, possible 55 and up. When half the must-haves aren't said, the
listing is *not enough info*: a lead to complete rather than a bad match. Without Claude, rules still
find room sizes in French text ("séjour de 55 m²", "grange de 150 m² au sol", "HSP 2,80 m").

**4. Index and alerts.** Each listing is one Elasticsearch document with a French analyzer and
synonyms (séjour = salon = pièce de vie, grange = dépendance, HSP = hauteur sous plafond), the
checklists as nested documents, and an embedding (Voyage `voyage-4` multilingual, or a local model).
Alerts are percolator queries, one per watch at its threshold, plus big houses whose page couldn't be
read, price drops, and your own (`[[alerts.custom]]`). The same home on two portals is pushed once.

**5. Ask (RAG).** Claude turns the question into filters and a search phrase. Cassiopeia runs a keyword
search and a vector search with the same filters, adds your best matches at half weight so broad
questions still see them, and fuses the rankings (reciprocal rank fusion, done in Python so it
works with the free Elasticsearch licence). Claude Sonnet answers from the 8 best listings only,
citing each one.

## Costs

Rough figures at Claude's list prices, for 50 new listings a day that pass a watch's filters:

- Claude Haiku reading a listing with 4 photos: about $0.002, so about $3 a month
- Claude Sonnet answering a question in Ask: about 1 cent
- Voyage embeddings: well under $1 a month (free with Ollama)
- Elasticsearch, ntfy, DVF, the rent map, the IGN route planner and the geo API: free

## Limits

- leboncoin and SeLoger often block automated page reads. Then only the alert card is available
  (title, price, surface, town). Cassiopeia borrows the description if the same home was read on another
  portal, marks the listing *not enough info*, and offers *Paste the description* in the app.
- Claude can misread. Quotes are checked and scores are computed, but open the listing before you
  visit.
- DVF is published twice a year, a few months behind, and doesn't cover Alsace, Moselle or Mayotte.
  A median per m² ignores condition and the exact street. The rent map estimates advertised rents for
  typical homes.
- Travel times are by car and on foot only (the IGN service has no public transport), and from the
  town centre unless the listing gives its exact location (shown as "~").
- Keep Cassiopeia private. It asks for the access code and tells search engines not to index it, and the
  DVF terms forbid making the sales data indexable or using it to identify people.
- Portal link formats live in `cassiopeia/sources/portals.py`. If a portal changes them, add a pattern in
  `config.toml` under `[[portals]]`.
- Choose the embeddings model before the first run: a different vector size means a new index.
- Tested with 94 unit tests (`python -m unittest discover -s tests -t .`), a command-line run against
  a stand-in Elasticsearch, and the web app rendered in a browser with demo listings. Not yet run
  against a live Elasticsearch, a real mailbox, the Claude, Voyage and IGN APIs, or the data.gouv.fr
  downloads.

## Ideas for next steps

- The iOS app on this API, with a share sheet: share a listing from Safari and it gets read and
  indexed.
- Public transport times, from the regional GTFS timetables.
- A map of the candidates (Kibana Maps already works: `docker compose --profile kibana up -d`).

## Layout

```
cassiopeia/
  sources/email_alerts.py   IMAP reader: alert email → listing links + card text
  sources/portals.py        listing URL patterns per portal
  fetch.py                  polite page fetch: description, facts and photos from the page
  extract/basics.py         price or rent, charges, surface, rooms, floor, town, sale or rental
  extract/rules.py          room sizes, dimensions and ceiling heights in French text
  extract/llm.py            Claude: listing profile and checklists, search planning, answers
  matching.py               watch filters, quote checks, verdicts and score
  market.py                 DVF past sales and the rent map (SQLite), price checks
  commute.py                travel times to your places (IGN), cached
  geo.py                    towns: location and INSEE code
  embeddings.py             Voyage / OpenAI-compatible (Ollama) embeddings
  es.py                     Elasticsearch client and mappings (French analyzer, nested checklists, vectors, percolator)
  rag.py                    hybrid retrieval (BM25 + kNN + best matches, RRF) and Ask
  alerts.py                 alerts from your watches, push notifications
  pipeline.py               the radar: ties it all together
  web.py, static/           the API and the web app (one HTML file, no build step)
CassiopeiaKit/              the iPhone app's logic in Swift: models, scoring, words, API client, demo data
ios/                        the iPhone app (SwiftUI; project.yml for XcodeGen, Config/ for team and bundle ID)
design/icon.py              draws the app icon
prototype/                  the clickable prototype's sources (python3 prototype/build.py → prototype/dist/)
tools/make_demo_data.py     turns the prototype's sample listings into the app's demo data
docs/ios-prototype.html     the iPhone app as a clickable prototype (sample data, runs offline)
```
