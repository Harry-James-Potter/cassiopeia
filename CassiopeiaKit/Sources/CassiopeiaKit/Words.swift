import Foundation

/// The app's words and numbers: French number style (1 040 €), plain English around it.
public enum Words {
    /// A narrow no-break space between thousands, as French writes them.
    static let thin = "\u{202F}"
    /// A no-break space before units, so "€" never ends up alone on a line.
    static let nbsp = "\u{00A0}"

    /// 1040 → "1 040", 2.5 → "2,5" (French style, no trailing zeros).
    public static func number(_ value: Double, decimals: Int = 1) -> String {
        let factor = pow(10, Double(decimals))
        let rounded = (value * factor).rounded() / factor
        let negative = rounded < 0
        let whole = Int(abs(rounded).rounded(.down))
        var frac = abs(rounded) - Double(whole)
        var digits = String(whole)
        var groups: [String] = []
        while digits.count > 3 {
            groups.insert(String(digits.suffix(3)), at: 0)
            digits = String(digits.dropLast(3))
        }
        groups.insert(digits, at: 0)
        var text = groups.joined(separator: thin)
        if decimals > 0 && frac > 0.000001 {
            frac = (frac * factor).rounded()
            var f = String(Int(frac))
            while f.count < decimals { f = "0" + f }
            while f.hasSuffix("0") { f.removeLast() }
            if !f.isEmpty { text += "," + f }
        }
        return (negative ? "−" : "") + text
    }

    /// Free text from the server or the demo, set like the app's own numbers: a narrow no-break space inside "1 050",
    /// and a no-break space before € and m², so a line never starts with them.
    public static func tidy(_ text: String) -> String {
        text.replacingOccurrences(of: #"(?<=\b\d{1,3}) (?=\d{3}\b)"#, with: thin, options: .regularExpression)
            .replacingOccurrences(of: #" (?=€|m²)"#, with: nbsp, options: .regularExpression)
    }

    /// 389000 → "389 000 €"
    public static func euro(_ value: Double?) -> String {
        guard let value else { return "" }
        return number(value, decimals: 0) + nbsp + "€"
    }

    /// The price as the list shows it: "1 040 € a month" for a rental, "389 000 €" for a sale.
    public static func price(_ l: Listing) -> String {
        guard let v = l.monthlyOrPrice else { return "Price not given" }
        return l.isRental ? euro(v) + " a month" : euro(v)
    }

    /// What's included in a rental's price, in a few words.
    public static func rentTerms(_ l: Listing) -> String? {
        guard l.isRental else { return nil }
        if l.chargesIncluded == true { return "charges included" }
        if let c = l.charges, c > 0, let p = l.price { return "\(euro(p)) + \(euro(c)) charges" }
        return nil
    }

    /// maison → "house"
    public static func kind(_ propertyType: String?) -> String {
        switch propertyType ?? "" {
        case "maison": return "house"
        case "appartement": return "flat"
        case "loft": return "loft"
        case "terrain": return "plot"
        default: return "home"
        }
    }

    /// "House 160 m², 6 rooms"; the long form adds the land and, for a rental, the floor.
    public static func what(_ l: Listing, long: Bool = false) -> String {
        var first = capitalized(kind(l.propertyType))
        if let s = l.surfaceM2 { first += " " + number(s) + nbsp + "m²" }
        var parts = [first]
        if let r = l.rooms, r > 0 { parts.append("\(number(r, decimals: 0)) room\(r > 1 ? "s" : "")") }
        if long, let land = l.landM2, land > 0 { parts.append("land \(number(land, decimals: 0))\(nbsp)m²") }
        if long, l.isRental, let f = l.floor { parts.append(f == 0 ? "ground floor" : "\(ordinal(Int(f))) floor") }
        return parts.joined(separator: ", ")
    }

    /// "Flat 62 m² in Nantes" (the title of a listing's page).
    public static func title(_ l: Listing) -> String {
        var t = capitalized(kind(l.propertyType))
        if let s = l.surfaceM2 { t += " " + number(s) + nbsp + "m²" }
        if let c = l.city, !c.isEmpty { t += " in " + c }
        return t
    }

    public static func ordinal(_ n: Int) -> String {
        let tens = n % 100
        if (11...13).contains(tens) { return "\(n)th" }
        switch n % 10 {
        case 1: return "\(n)st"
        case 2: return "\(n)nd"
        case 3: return "\(n)rd"
        default: return "\(n)th"
        }
    }

    public static func capitalized(_ s: String) -> String {
        guard let f = s.first else { return s }
        return f.uppercased() + s.dropFirst()
    }

    /// "just now", "25 min ago", "2 h ago", "3 days ago"; fresh under three hours.
    public static func ago(_ date: Date?, now: Date = Date()) -> (text: String, fresh: Bool) {
        guard let date else { return ("", false) }
        let minutes = max(0, Int((now.timeIntervalSince(date) / 60).rounded()))
        let text: String
        if minutes < 1 { text = "just now" }
        else if minutes < 60 { text = "\(minutes) min ago" }
        else if minutes < 48 * 60 { text = "\(Int((Double(minutes) / 60).rounded())) h ago" }
        else { text = "\(Int((Double(minutes) / 1440).rounded())) days ago" }
        return (text, minutes < 180)
    }

    /// leboncoin → "leboncoin", seloger → "SeLoger"...
    public static func portal(_ source: String?) -> String {
        switch source ?? "" {
        case "leboncoin": return "leboncoin"
        case "seloger": return "SeLoger"
        case "bienici": return "Bien'ici"
        case "pap": return "PAP"
        case "logicimmo": return "Logic-Immo"
        case "pasted", "": return "your paste"
        default: return source ?? ""
        }
    }

    /// "met", "probably", "not said", "not met"
    public static func status(_ s: CheckStatus) -> String {
        switch s {
        case .met: return "met"
        case .likely: return "probably"
        case .unknown: return "not said"
        case .notMet: return "not met"
        }
    }

    /// "Strong match, 4 of 5 met"
    public static func verdictLine(_ m: Match) -> String {
        "\(m.verdict.title), \(m.metCount) of \(m.totalCount) met"
    }

    /// The constellation's spoken form: "4 of 5 requirements met, 1 probably".
    public static func statuses(_ s: [CheckStatus]) -> String {
        let n = { (x: CheckStatus) in s.filter { $0 == x }.count }
        var text = "\(n(.met)) of \(s.count) requirements met"
        if n(.likely) > 0 { text += ", \(n(.likely)) probably" }
        if n(.unknown) > 0 { text += ", \(n(.unknown)) not said" }
        if n(.notMet) > 0 { text += ", \(n(.notMet)) not met" }
        return text
    }

    /// "8% under the local median" from the server's comparison, short enough for a list.
    public static func marketShort(_ m: Market?) -> String? {
        guard let m, let d = m.deltaPct else { return nil }
        let what = m.isRent ? "Rent" : "Price"
        if abs(d) < 3 { return "\(what) in line with the area" }
        return "\(what) \(number(abs(d), decimals: 0))% \(d < 0 ? "under" : "above") the usual"
    }

    /// "~20 min by car" for the first trip.
    public static func tripShort(_ trips: [Trip]?) -> String? {
        guard let t = trips?.first(where: { !($0.mode == "walk" && $0.minutes > 60) }) else { return nil }
        let how = t.mode == "car" ? "by car" : t.mode == "walk" ? "on foot" : t.mode
        return "\(t.approx == true ? "~" : "")\(number(t.minutes, decimals: 0)) min to \(t.place) \(how)"
    }
}
