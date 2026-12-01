import Foundation

/// How a list is ordered.
public enum SortOrder: String, CaseIterable, Identifiable {
    case score
    case new
    case price

    public var id: String { rawValue }

    public var title: String {
        switch self {
        case .score: return "Best match"
        case .new: return "Newest"
        case .price: return "Lowest price"
        }
    }
}

/// Filtering, sorting and counting done on the phone (the demo; the server does the same with Elasticsearch).
public enum Library {
    /// Does the listing pass this watch? (nil: any watch)
    public static func passes(_ l: Listing, watch: String?) -> Bool {
        guard let watch else { return true }
        if l.match?.watch == watch { return true }
        return l.matches?.contains { $0.watch == watch } ?? false
    }

    /// The listings of a watch with this status, in order. Weaker matches only when asked.
    public static func listings(_ all: [Listing], watch: String?, status: ListingStatus, sort: SortOrder,
                                weaker: Bool = false, now: Date = Date()) -> [Listing] {
        let picked = all.filter { l in
            passes(l, watch: watch) && l.status == status && (weaker || (l.match?.verdict.isShownByDefault ?? true))
        }
        return sorted(picked, by: sort, now: now)
    }

    public static func sorted(_ items: [Listing], by sort: SortOrder, now: Date = Date()) -> [Listing] {
        switch sort {
        case .score:
            return items.sorted { a, b in
                let sa = a.match?.score ?? -1, sb = b.match?.score ?? -1
                if sa != sb { return sa > sb }
                return (a.firstSeenDate(now: now) ?? .distantPast) > (b.firstSeenDate(now: now) ?? .distantPast)
            }
        case .new:
            return items.sorted { ($0.firstSeenDate(now: now) ?? .distantPast) > ($1.firstSeenDate(now: now) ?? .distantPast) }
        case .price:
            return items.sorted { ($0.monthlyOrPrice ?? .greatestFiniteMagnitude) < ($1.monthlyOrPrice ?? .greatestFiniteMagnitude) }
        }
    }

    /// Per status under the verdict filter, and per verdict under the status filter (like the server's counts).
    public static func counts(_ all: [Listing], watch: String?, status: ListingStatus, weaker: Bool = false) -> Counts {
        let mine = all.filter { passes($0, watch: watch) }
        var byStatus: [String: Double] = [:]
        for l in mine where weaker || (l.match?.verdict.isShownByDefault ?? true) {
            byStatus[l.status.rawValue, default: 0] += 1
        }
        var byVerdict: [String: Double] = [:]
        for l in mine where l.status == status {
            byVerdict[(l.match?.verdict ?? .unknown).rawValue, default: 0] += 1
        }
        return Counts(status: byStatus, verdict: byVerdict)
    }

    /// The best listing still waiting for you on a watch (to review or shortlisted), for the watch's constellation.
    public static func best(_ all: [Listing], watch: String?) -> Listing? {
        let open = all.filter { passes($0, watch: watch) && ($0.status == .new || $0.status == .interesting)
            && ($0.match?.verdict.isShownByDefault ?? true) }
        return sorted(open, by: .score).first
    }

    /// How many listings wait to be reviewed on a watch.
    public static func toReview(_ all: [Listing], watch: String?) -> Int {
        all.filter { passes($0, watch: watch) && $0.status == .new && ($0.match?.verdict.isShownByDefault ?? true) }.count
    }
}
