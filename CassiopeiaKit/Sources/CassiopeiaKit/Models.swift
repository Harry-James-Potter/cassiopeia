import Foundation

// Listings and watches exactly as the Cassiopeia server sends them (cassiopeia/web.py: watch_info, card, Api.listing).
// Every field the server may leave out is optional; numbers are Doubles so 3 and 3.0 both decode.
// Decode with `Coding.decoder` (snake_case keys).

/// A requirement of a watch, in your own words. Nice-to-haves count half.
public struct Requirement: Codable, Hashable, Identifiable {
    public var id: String
    public var text: String
    public var nice: Bool

    public init(id: String, text: String, nice: Bool = false) {
        self.id = id
        self.text = text
        self.nice = nice
    }
}

/// What a watch asks of a listing before its requirements are read.
public struct WatchFilters: Codable, Hashable {
    public var types: [String]?
    public var maxPrice: Double?
    public var minSurfaceM2: Double?
    public var minRooms: Double?
    public var center: String?
    public var radiusKm: Double?
    public var postcodePrefixes: [String]?

    public init(types: [String]? = nil, maxPrice: Double? = nil, minSurfaceM2: Double? = nil, minRooms: Double? = nil,
                center: String? = nil, radiusKm: Double? = nil, postcodePrefixes: [String]? = nil) {
        self.types = types
        self.maxPrice = maxPrice
        self.minSurfaceM2 = minSurfaceM2
        self.minRooms = minRooms
        self.center = center
        self.radiusKm = radiusKm
        self.postcodePrefixes = postcodePrefixes
    }
}

/// Something that must fit in the largest room (a table tennis table and its playing area).
public struct FitObject: Codable, Hashable {
    public var name: String?
    public var lengthM: Double?
    public var widthM: Double?
    public var areaLengthM: Double?
    public var areaWidthM: Double?
}

/// A saved search: filters plus requirements in plain words.
public struct Watch: Codable, Hashable, Identifiable {
    public var id: String
    public var name: String
    public var transaction: String
    public var minScore: Double?
    public var requirements: [Requirement]
    public var fitObject: FitObject?
    public var filters: WatchFilters?

    public init(id: String, name: String, transaction: String, minScore: Double? = nil, requirements: [Requirement] = [],
                fitObject: FitObject? = nil, filters: WatchFilters? = nil) {
        self.id = id
        self.name = name
        self.transaction = transaction
        self.minScore = minScore
        self.requirements = requirements
        self.fitObject = fitObject
        self.filters = filters
    }

    public var isRental: Bool { transaction == "rent" }
}

/// How well a listing meets one requirement.
public enum CheckStatus: String, Codable, CaseIterable {
    case met
    case likely
    case unknown
    case notMet = "not_met"

    public init(from decoder: Decoder) throws {
        let raw = try decoder.singleValueContainer().decode(String.self)
        self = CheckStatus(rawValue: raw) ?? .unknown
    }
}

/// One requirement checked against one listing, with the listing's own words as evidence.
public struct RequirementCheck: Codable, Hashable, Identifiable {
    public var id: String
    public var text: String
    public var nice: Bool?
    public var status: CheckStatus
    public var evidence: String?
    public var note: String?

    public init(id: String, text: String, nice: Bool? = nil, status: CheckStatus, evidence: String? = nil, note: String? = nil) {
        self.id = id
        self.text = text
        self.nice = nice
        self.status = status
        self.evidence = evidence
        self.note = note
    }

    public var isNice: Bool { nice ?? false }
}

/// A listing against one watch: the score, the verdict and the checklist.
public struct Match: Codable, Hashable {
    public var watch: String
    public var name: String?
    public var transaction: String?
    public var score: Double
    public var verdict: Verdict
    public var why: String?
    public var met: Double?
    public var total: Double?
    public var requirements: [RequirementCheck]?

    public init(watch: String, name: String? = nil, score: Double, verdict: Verdict, requirements: [RequirementCheck] = []) {
        self.watch = watch
        self.name = name
        self.score = score
        self.verdict = verdict
        self.requirements = requirements
        self.met = Double(requirements.filter { $0.status == .met }.count)
        self.total = Double(requirements.count)
    }

    public var checks: [RequirementCheck] { requirements ?? [] }
    public var statuses: [CheckStatus] { checks.map(\.status) }
    public var metCount: Int { Int(met ?? Double(checks.filter { $0.status == .met }.count)) }
    public var totalCount: Int { Int(total ?? Double(checks.count)) }
    public var scoreInt: Int { Int(score.rounded()) }
}

/// A listing's score for each watch it passes (the short form, in lists).
public struct MatchSummary: Codable, Hashable {
    public var watch: String?
    public var name: String?
    public var score: Double?
    public var verdict: Verdict?
}

/// The largest room, and its size when the listing says.
public struct Space: Codable, Hashable {
    public var label: String?
    public var m2: Double?
    public var kind: String?
    public var length: Double?
    public var width: Double?
    public var ceiling: Double?
}

/// The price against past sales (DVF) or the government's rent map.
public struct Market: Codable, Hashable {
    public var kind: String?
    public var deltaPct: Double?
    public var medianM2: Double?
    public var priceM2: Double?
    public var lowM2: Double?
    public var highM2: Double?
    public var n: Double?
    public var scope: String?
    public var since: String?

    public var isRent: Bool { kind == "rent" }
}

/// A trip to one of your places.
public struct Trip: Codable, Hashable {
    public var place: String
    public var mode: String
    public var minutes: Double
    public var km: Double?
    public var approx: Bool?
}

/// A price the listing had, and since when.
public struct PricePoint: Codable, Hashable {
    public var date: String?
    public var price: Double?
}

/// What you decided about a listing. The server calls the shortlist "interesting".
public enum ListingStatus: String, Codable, CaseIterable, Identifiable {
    case new
    case interesting
    case visited
    case rejected

    public var id: String { rawValue }

    public init(from decoder: Decoder) throws {
        let raw = try decoder.singleValueContainer().decode(String.self)
        self = ListingStatus(rawValue: raw) ?? .new
    }

    /// The tab's name in the app.
    public var title: String {
        switch self {
        case .new: return "To review"
        case .interesting: return "Shortlist"
        case .visited: return "Visited"
        case .rejected: return "Rejected"
        }
    }
}

/// One listing: what the portal said, what Cassiopeia worked out, and what you decided.
public struct Listing: Codable, Hashable, Identifiable {
    public var id: String
    public var url: String?
    public var source: String?
    public var title: String?
    public var transaction: String?
    public var propertyType: String?
    public var price: Double?
    public var charges: Double?
    public var chargesIncluded: Bool?
    public var deposit: Double?
    public var furnished: Bool?
    public var floor: Double?
    public var surfaceM2: Double?
    public var rooms: Double?
    public var landM2: Double?
    public var city: String?
    public var postcode: String?
    public var image: String?
    public var images: [String]?
    public var textSource: String?
    public var status: ListingStatus
    public var statusNote: String?
    public var firstSeen: String?
    public var priceHistory: [PricePoint]?
    public var match: Match?
    public var matches: [MatchSummary]?
    public var space: Space?
    public var market: Market?
    public var marketLine: String?
    public var commute: [Trip]?
    public var commuteLine: String?
    public var summary: String?
    public var pros: [String]?
    public var cons: [String]?
    public var redFlags: [String]?
    public var questions: [String]?
    public var applicationMessage: String?
    public var energy: String?
    public var condition: String?
    public var analyzed: Bool?
    public var description: String?
    // Demo data only: minutes since it was first seen, whether you've opened it, and the colours of its photos.
    public var minutesAgo: Double?
    public var seen: Bool?
    public var placeholders: [[String]]?

    public init(id: String, status: ListingStatus = .new) {
        self.id = id
        self.status = status
    }

    public var isRental: Bool { transaction == "rent" }

    /// What it costs each month for a rental (charges added when the rent doesn't include them), or the price.
    public var monthlyOrPrice: Double? {
        guard let price else { return nil }
        if isRental, chargesIncluded != true, let charges, charges > 0 { return price + charges }
        return price
    }

    /// The photos to show: the portal's, or the first one the list had.
    public var photoURLs: [URL] {
        let all = (images?.isEmpty == false ? images! : [image].compactMap { $0 })
        return all.compactMap { URL(string: $0) }
    }

    /// The price before the last drop, when it dropped.
    public var previousPrice: Double? {
        guard let history = priceHistory, history.count >= 2, let price else { return nil }
        let older = history.dropLast().compactMap(\.price).max() ?? 0
        return older > price ? older : nil
    }

    /// When Cassiopeia first saw it, from the server's timestamp or the demo's minutes.
    public func firstSeenDate(now: Date = Date()) -> Date? {
        if let minutesAgo { return now.addingTimeInterval(-minutesAgo * 60) }
        guard let firstSeen else { return nil }
        return Coding.parseDate(firstSeen)
    }
}

/// How many listings per status and per verdict, for the tabs and "show weaker matches".
public struct Counts: Codable, Hashable {
    public var status: [String: Double]
    public var verdict: [String: Double]

    public init(status: [String: Double] = [:], verdict: [String: Double] = [:]) {
        self.status = status
        self.verdict = verdict
    }

    public func count(_ s: ListingStatus) -> Int { Int(status[s.rawValue] ?? 0) }
    public func count(_ v: Verdict) -> Int { Int(verdict[v.rawValue] ?? 0) }
}

/// GET /api/listings
public struct ListingsPage: Codable {
    public var items: [Listing]
    public var counts: Counts?
}

/// GET /api/watches
public struct WatchesPage: Codable {
    public var watches: [Watch]
}

/// POST /api/ask: an answer whose [listing-id] marks point at the listings in `items`.
public struct AskReply: Codable {
    public var answer: String
    public var items: [Listing]

    public init(answer: String, items: [Listing]) {
        self.answer = answer
        self.items = items
    }
}

/// POST /api/add
public struct AddReply: Codable {
    public var item: Listing
}

/// JSON in the server's style.
public enum Coding {
    public static var decoder: JSONDecoder {
        let d = JSONDecoder()
        d.keyDecodingStrategy = .convertFromSnakeCase
        return d
    }

    public static var encoder: JSONEncoder {
        let e = JSONEncoder()
        e.keyEncodingStrategy = .convertToSnakeCase
        return e
    }

    /// The server's timestamps: ISO 8601, with or without fractions of a second.
    public static func parseDate(_ text: String) -> Date? {
        let plain = ISO8601DateFormatter()
        if let d = plain.date(from: text) { return d }
        let fractional = ISO8601DateFormatter()
        fractional.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let d = fractional.date(from: text) { return d }
        // "2026-11-30T21:04:05.123456+00:00" (Python's isoformat): drop the extra digits.
        if let dot = text.firstIndex(of: "."), let end = text[dot...].firstIndex(where: { $0 == "+" || $0 == "-" || $0 == "Z" }) {
            let trimmed = String(text[..<dot]) + String(text[end...])
            return plain.date(from: trimmed)
        }
        return nil
    }
}
