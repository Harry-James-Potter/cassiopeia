import Foundation

/// What a score means. The server sends it with every match; `Scoring` gives the same answer from the same statuses.
public enum Verdict: String, Codable, CaseIterable {
    case strong
    case possible
    case unknown
    case unlikely

    public init(from decoder: Decoder) throws {
        let raw = try decoder.singleValueContainer().decode(String.self)
        self = Verdict(rawValue: raw) ?? .unknown
    }

    /// "Strong match", "Possible match"...
    public var title: String {
        switch self {
        case .strong: return "Strong match"
        case .possible: return "Possible match"
        case .unknown: return "Not enough said"
        case .unlikely: return "Unlikely match"
        }
    }

    /// Shown by default; unlikely matches wait behind "Show weaker matches".
    public var isShownByDefault: Bool { self != .unlikely }
}

/// The server's scoring rules (cassiopeia/matching.py: score), so the app and the server always agree.
public enum Scoring {
    /// Met 1, probably 0.7, not said 0.4, not met 0.
    public static func weight(_ status: CheckStatus) -> Double {
        switch status {
        case .met: return 1
        case .likely: return 0.7
        case .unknown: return 0.4
        case .notMet: return 0
        }
    }

    /// 0 to 100 from the statuses. Nice-to-haves count half. A must-have that is not met caps the score at 40.
    /// Strong from 75, possible from 55; "unknown" when it's low only because half the must-haves aren't said.
    public static func score(_ checks: [RequirementCheck]) -> (score: Int, verdict: Verdict) {
        guard !checks.isEmpty else { return (70, .possible) }  // no requirements: passing the filters is the match
        let weights = checks.map { $0.isNice ? 0.5 : 1.0 }
        let total = zip(weights, checks).map { $0 * weight($1.status) }.reduce(0, +) / weights.reduce(0, +)
        let value = Int((100 * total).roundedHalfEven())
        let musts = checks.filter { !$0.isNice }.isEmpty ? checks : checks.filter { !$0.isNice }
        if musts.contains(where: { $0.status == .notMet }) { return (min(value, 40), .unlikely) }
        if value >= 75 { return (value, .strong) }
        if value >= 55 { return (value, .possible) }
        if 2 * musts.filter({ $0.status == .unknown }).count >= musts.count { return (value, .unknown) }
        return (value, .unlikely)
    }
}

extension Double {
    /// Python's round(): halves go to the even neighbour.
    func roundedHalfEven() -> Double { rounded(.toNearestOrEven) }
}
