import Foundation

/// A point in a drawing, in points.
public struct SkyPoint: Equatable {
    public var x: Double
    public var y: Double
    /// A star's radius, where it matters.
    public var r: Double

    public init(_ x: Double, _ y: Double, r: Double = 0) {
        self.x = x
        self.y = y
        self.r = r
    }
}

/// The same pseudo-random numbers as the web app and the prototype (FNV-1a of the seed, then xorshift32), so a watch's
/// constellation has the same shape everywhere.
public struct SkyRandom {
    private var h: UInt32

    public init(_ seed: String) {
        var h: UInt32 = 2_166_136_261
        for scalar in seed.unicodeScalars {
            h ^= scalar.value
            h = h &* 16_777_619
        }
        self.h = h
    }

    /// The next number in [0, 1).
    public mutating func next() -> Double {
        h ^= h << 13
        h ^= h >> 17
        h ^= h << 5
        return Double(h) / 4_294_967_296
    }
}

/// The geometry of the sky: watches' constellations, the field of faint stars, and Cassiopeia's W.
public enum Sky {
    /// One star per requirement, left to right, at heights drawn from the watch's id (prototype: constellation()).
    public static func constellation(count: Int, seed: String, step: Double = 16, height: Double = 28) -> (points: [SkyPoint], width: Double) {
        guard count > 0 else { return ([], 0) }
        var r = SkyRandom(seed.isEmpty ? "cassiopeia" : seed)
        let pad = max(6, step * 0.42)
        let dot = max(2.4, step * 0.36 * 0.62)
        let points = (0..<count).map { i in SkyPoint(pad + Double(i) * step, pad + r.next() * (height - 2 * pad), r: dot) }
        return (points, pad * 2 + Double(count - 1) * step)
    }

    /// Faint stars scattered over a W × H sky (prototype: field()).
    public static func field(seed: String, count: Int, width: Double, height: Double) -> [(point: SkyPoint, opacity: Double)] {
        var r = SkyRandom(seed)
        return (0..<Int((Double(count) * 0.45).rounded())).map { _ in
            let x = r.next() * width, y = r.next() * height
            let radius = 0.45 + r.next() * 0.55
            let opacity = 0.12 + r.next() * 0.3
            return (SkyPoint(x, y, r: radius), opacity)
        }
    }

    /// Cassiopeia's W, projected from the five stars' J2000 positions, north up and east left as on a star chart:
    /// Segin (ε), Ruchbah (δ), Navi (γ), Schedar (α), Caph (β). Radii follow each star's brightness. In a 58 × 38 box.
    public static let w: [SkyPoint] = [
        SkyPoint(4.4, 4.0, r: 1.49), SkyPoint(15.5, 19.3, r: 1.96), SkyPoint(29.7, 18.0, r: 2.5),
        SkyPoint(38.7, 34.0, r: 2.4), SkyPoint(53.6, 21.6, r: 2.36)
    ]
    public static let wSize = (width: 58.0, height: 38.0)
    /// Navi, the middle star, carries the accent.
    public static let accentStar = 2

    /// The same W for the opening, in a 100 × 100 box.
    public static let opening: [SkyPoint] = [
        SkyPoint(15, 28.68, r: 1.61), SkyPoint(30.84, 50.5, r: 2.12), SkyPoint(50.93, 48.57, r: 2.71),
        SkyPoint(63.82, 71.32, r: 2.6), SkyPoint(85, 53.69, r: 2.55)
    ]

    /// How a line between two stars is drawn: lit when both are met, broken next to one that isn't.
    public enum Link: Equatable { case plain, lit, broken }

    public static func link(_ a: CheckStatus, _ b: CheckStatus) -> Link {
        if a == .met && b == .met { return .lit }
        if a == .notMet || b == .notMet { return .broken }
        return .plain
    }
}
