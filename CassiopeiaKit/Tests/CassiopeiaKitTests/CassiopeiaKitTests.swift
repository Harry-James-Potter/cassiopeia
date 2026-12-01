import XCTest
@testable import CassiopeiaKit

final class ScoringTests: XCTestCase {
    private func check(_ status: CheckStatus, nice: Bool = false) -> RequirementCheck {
        RequirementCheck(id: UUID().uuidString, text: "x", nice: nice, status: status)
    }

    func testSameRulesAsTheServer() {
        // The house in Vertou: four must-haves met, the nice-to-have probably.
        let vertou = [check(.met), check(.met), check(.met), check(.met), check(.likely, nice: true)]
        XCTAssertEqual(Scoring.score(vertou).score, 97)
        XCTAssertEqual(Scoring.score(vertou).verdict, .strong)
        // A must-have not met caps at 40.
        let chantenay = [check(.met), check(.notMet), check(.notMet, nice: true), check(.unknown, nice: true)]
        XCTAssertEqual(Scoring.score(chantenay).score, 40)
        XCTAssertEqual(Scoring.score(chantenay).verdict, .unlikely)
        // Rezé: two must-haves not said, still a possible match.
        let reze = [check(.met), check(.unknown), check(.met), check(.unknown), check(.unknown, nice: true)]
        XCTAssertEqual(Scoring.score(reze).score, 67)
        XCTAssertEqual(Scoring.score(reze).verdict, .possible)
        // Low only because nothing is said: "unknown", not "unlikely".
        let silent = [check(.unknown), check(.unknown), check(.likely)]
        XCTAssertEqual(Scoring.score(silent).verdict, .unknown)
        // No requirements: passing the filters is the match.
        XCTAssertEqual(Scoring.score([]).score, 70)
        XCTAssertEqual(Scoring.score([]).verdict, .possible)
    }
}

final class DemoTests: XCTestCase {
    func testDemoLoadsAndAgreesWithTheRules() throws {
        let demo = try DemoData.load()
        XCTAssertEqual(demo.watches.count, 2)
        XCTAssertEqual(demo.listings.count, 10)
        for l in demo.listings + [demo.incoming] {
            let m = try XCTUnwrap(l.match, l.id)
            let again = Scoring.score(m.checks)
            XCTAssertEqual(again.score, m.scoreInt, l.id)
            XCTAssertEqual(again.verdict, m.verdict, l.id)
            XCTAssertNotNil(l.description, l.id)
            XCTAssertNotNil(l.minutesAgo, l.id)
        }
        let vertou = try XCTUnwrap(demo.listings.first { $0.id == "vertou-house" })
        XCTAssertEqual(vertou.status, .interesting)
        XCTAssertEqual(vertou.previousPrice, 409_000)
        XCTAssertEqual(Words.price(vertou), "389\u{202F}000\u{00A0}€")
    }

    func testCannedAnswersCiteListings() throws {
        let demo = try DemoData.load()
        let reply = demo.answer("which one should I visit first?", listings: demo.listings)
        XCTAssertEqual(reply.items.first?.id, "vertou-house")
        let other = demo.answer("Is there a sauna?", listings: demo.listings)
        XCTAssertTrue(other.answer.contains("demo"))
    }
}

final class WordsTests: XCTestCase {
    func testFrenchNumbers() {
        XCTAssertEqual(Words.number(1040, decimals: 0), "1\u{202F}040")
        XCTAssertEqual(Words.number(389_000, decimals: 0), "389\u{202F}000")
        XCTAssertEqual(Words.number(2.5), "2,5")
        XCTAssertEqual(Words.number(16.8), "16,8")
        XCTAssertEqual(Words.number(55), "55")
        XCTAssertEqual(Words.euro(820), "820\u{00A0}€")
    }

    func testTidy() {
        XCTAssertEqual(Words.tidy("a balcony under 1 050 €?"), "a balcony under 1\u{202F}050\u{00A0}€?")
        XCTAssertEqual(Words.tidy("1 040 000 € in 2019, a 62 m² room, 4 of 4, T3 120"),
                       "1\u{202F}040\u{202F}000\u{00A0}€ in 2019, a 62\u{00A0}m² room, 4 of 4, T3 120")
    }

    func testListingWords() {
        var l = Listing(id: "x")
        l.transaction = "rent"
        l.propertyType = "appartement"
        l.surfaceM2 = 44
        l.rooms = 2
        l.floor = 3
        l.price = 820
        l.charges = 60
        l.chargesIncluded = false
        l.city = "Nantes"
        XCTAssertEqual(Words.price(l), "880\u{00A0}€ a month")
        XCTAssertEqual(Words.what(l), "Flat 44\u{00A0}m², 2 rooms")
        XCTAssertEqual(Words.what(l, long: true), "Flat 44\u{00A0}m², 2 rooms, 3rd floor")
        XCTAssertEqual(Words.title(l), "Flat 44\u{00A0}m² in Nantes")
        XCTAssertEqual(Words.rentTerms(l), "820\u{00A0}€ + 60\u{00A0}€ charges")
    }

    func testAgo() {
        let now = Date()
        XCTAssertEqual(Words.ago(now.addingTimeInterval(-25 * 60), now: now).text, "25 min ago")
        XCTAssertTrue(Words.ago(now.addingTimeInterval(-25 * 60), now: now).fresh)
        XCTAssertEqual(Words.ago(now.addingTimeInterval(-52 * 3600), now: now).text, "2 days ago")
        XCTAssertEqual(Words.ordinal(1), "1st")
        XCTAssertEqual(Words.ordinal(12), "12th")
        XCTAssertEqual(Words.ordinal(23), "23rd")
    }
}

final class SkyTests: XCTestCase {
    func testSameRandomNumbersAsTheWebApp() {
        // Reference values from the web app's rng() in JavaScript.
        var r = SkyRandom("ping-house")
        XCTAssertEqual(r.next(), 0.319464367582, accuracy: 1e-9)
        XCTAssertEqual(r.next(), 0.809978215955, accuracy: 1e-9)
        XCTAssertEqual(r.next(), 0.619561889675, accuracy: 1e-9)
        var s = SkyRandom("Sébastien")
        XCTAssertEqual(s.next(), 0.490279900376, accuracy: 1e-9)
    }

    func testConstellationShape() {
        let c = Sky.constellation(count: 5, seed: "ping-house", step: 16, height: 28)
        XCTAssertEqual(c.points.count, 5)
        XCTAssertEqual(c.width, 6.72 * 2 + 64, accuracy: 0.001)
        XCTAssertEqual(c.points[0].x, 6.72, accuracy: 0.001)
        XCTAssertEqual(c.points[0].y, 6.72 + 0.319464367582 * (28 - 13.44), accuracy: 0.001)
        XCTAssertEqual(Sky.link(.met, .met), .lit)
        XCTAssertEqual(Sky.link(.met, .notMet), .broken)
        XCTAssertEqual(Sky.link(.likely, .unknown), .plain)
    }

    func testTheWIsCassiopeia() {
        // Segin top left, Schedar the lowest point, Caph the right end.
        XCTAssertEqual(Sky.w.count, 5)
        XCTAssertEqual(Sky.w.min { $0.y < $1.y }, Sky.w[0])
        XCTAssertEqual(Sky.w.max { $0.y < $1.y }, Sky.w[3])
        XCTAssertEqual(Sky.w.max { $0.x < $1.x }, Sky.w[4])
        // Segin is the faintest.
        XCTAssertEqual(Sky.w.min { $0.r < $1.r }, Sky.w[0])
    }
}

final class AnswerTests: XCTestCase {
    func testBoldCitationsAndBullets() {
        let text = "For the room, **visit Vertou first**: [vertou-house] is the one.\n- [zola-t3]: a balcony.\n- [nope] stays text."
        let a = AnswerText(text, known: ["vertou-house", "zola-t3"])
        XCTAssertEqual(a.blocks.count, 2)
        XCTAssertEqual(a.blocks[0], .paragraph([.text("For the room, "), .bold("visit Vertou first"), .text(": "), .cite("vertou-house"), .text(" is the one.")]))
        XCTAssertEqual(a.blocks[1], .bullets([[.cite("zola-t3"), .text(": a balcony.")], [.text("[nope] stays text.")]]))
        XCTAssertEqual(a.citations, ["vertou-house", "zola-t3"])
    }
}

final class LibraryTests: XCTestCase {
    func testFiltersAndCounts() throws {
        let demo = try DemoData.load()
        let review = Library.listings(demo.listings, watch: "ping-house", status: .new, sort: .score)
        XCTAssertEqual(review.map(\.id), ["sebastien-house", "reze-house"])
        let weaker = Library.listings(demo.listings, watch: "ping-house", status: .new, sort: .score, weaker: true)
        XCTAssertEqual(weaker.last?.id, "clisson-longere")
        let counts = Library.counts(demo.listings, watch: "nantes-flat", status: .new)
        XCTAssertEqual(counts.count(ListingStatus.new), 2)
        XCTAssertEqual(counts.count(Verdict.unlikely), 1)
        XCTAssertEqual(Library.toReview(demo.listings, watch: nil), 4)
        XCTAssertEqual(Library.best(demo.listings, watch: "nantes-flat")?.id, "zola-t3")
        let cheap = Library.listings(demo.listings, watch: "nantes-flat", status: .new, sort: .price)
        XCTAssertEqual(cheap.first?.id, "zola-t3")
    }
}

final class ServerTests: XCTestCase {
    func testDecodesAServerCard() throws {
        let json = """
        {"items": [{"id": "leboncoin-3123456789", "url": "https://www.leboncoin.fr/ad/locations/3123456789", "source": "leboncoin",
          "title": "Appartement 3 pièces 62 m²", "transaction": "rent", "property_type": "appartement", "price": 1040,
          "charges": null, "charges_included": true, "deposit": 980.0, "furnished": null, "floor": 4, "surface_m2": 62.0,
          "rooms": 3, "land_m2": null, "city": "Nantes", "postcode": "44100", "image": "https://img.example/1.jpg",
          "text_source": "page", "status": "new", "status_note": "", "first_seen": "2026-11-30T20:58:12.512345+00:00",
          "price_history": [], "match": {"watch": "nantes-flat", "name": "Flat", "transaction": "rent", "score": 100,
          "verdict": "strong", "why": "", "met": 4, "total": 4, "requirements": [{"id": "r1", "text": "A balcony", "nice": false,
          "status": "met", "evidence": "balcon de 8 m²", "note": ""}]}, "matches": [{"watch": "nantes-flat", "name": "Flat",
          "score": 100, "verdict": "strong"}], "space": {"label": "séjour", "m2": 24, "kind": null, "length": null, "width": null,
          "ceiling": null}, "market": {"kind": "rent", "delta_pct": 7.7, "median_m2": 15.6, "n": 5821, "scope": "town"},
          "market_line": "Rent 8% above the usual rent per m² in town", "commute": [{"place": "Work", "mode": "car",
          "minutes": 8, "km": 2.7, "approx": true}], "commute_line": "Work ~8 min by car", "summary": "Bright flat.",
          "pros": [], "cons": ["Small living room"], "red_flags": [], "questions": [], "application_message": "Bonjour",
          "energy": "D", "condition": null, "analyzed": true, "brand_new_field": 1}],
         "counts": {"status": {"new": 4, "interesting": 1}, "verdict": {"strong": 3, "unlikely": 1}}}
        """
        let page = try Coding.decoder.decode(ListingsPage.self, from: Data(json.utf8))
        let l = try XCTUnwrap(page.items.first)
        XCTAssertEqual(l.surfaceM2, 62)
        XCTAssertEqual(l.match?.verdict, .strong)
        XCTAssertEqual(l.match?.checks.first?.status, .met)
        XCTAssertEqual(l.market?.deltaPct, 7.7)
        XCTAssertEqual(l.photoURLs.count, 1)
        XCTAssertNotNil(l.firstSeenDate())
        XCTAssertEqual(page.counts?.count(ListingStatus.new), 4)
        XCTAssertEqual(Words.price(l), "1\u{202F}040\u{00A0}€ a month")
    }

    func testServerAddressAndRequests() throws {
        XCTAssertEqual(ServerClient.url(from: "nas.local:8080")?.absoluteString, "http://nas.local:8080")
        XCTAssertEqual(ServerClient.url(from: " https://home.example.fr/ ")?.absoluteString, "https://home.example.fr")
        XCTAssertNil(ServerClient.url(from: "  "))
        let client = ServerClient(base: try XCTUnwrap(ServerClient.url(from: "192.168.1.20:8080")), token: "abc")
        let req = try client.request("POST", "/api/listings/" + ServerClient.pathEscaped("seloger-1/2") + "/status",
                                     body: ["status": "rejected", "note": "noisy"])
        XCTAssertEqual(req.url?.absoluteString, "http://192.168.1.20:8080/api/listings/seloger-1%2F2/status")
        XCTAssertEqual(req.value(forHTTPHeaderField: "Authorization"), "Bearer abc")
        XCTAssertEqual(req.httpMethod, "POST")
    }
}
