import CassiopeiaKit
import SwiftUI

/// A watch's constellation for one listing: one star per requirement, filled when met, half when probably, a ring when the
/// listing doesn't say, struck in red when not met. The shape comes from the watch's id, the same as on the web.
struct ConstellationView: View {
    let statuses: [CheckStatus]
    let seed: String
    var step: CGFloat = 16
    var height: CGFloat = 28
    /// On the night sky (white rings and lines).
    var night: Bool = false
    /// The colour behind the drawing, to hide lines under the rings.
    var behind: Color? = nil
    @Environment(\.tokens) private var t

    var body: some View {
        let shape = Sky.constellation(count: statuses.count, seed: seed, step: Double(step), height: Double(height))
        Canvas { ctx, _ in
            let pts = shape.points.map { CGPoint(x: $0.x, y: $0.y) }
            let ringFill = behind ?? (night ? t.night : t.card)
            let accent = night ? t.nightAccent : t.accent
            for i in pts.indices.dropLast() {
                var line = Path()
                line.move(to: pts[i])
                line.addLine(to: pts[i + 1])
                switch Sky.link(statuses[i], statuses[i + 1]) {
                case .lit:
                    ctx.stroke(line, with: .color(accent), lineWidth: 1.4)
                case .broken:
                    ctx.stroke(line, with: .color(night ? .white.opacity(0.3) : t.ink3.opacity(0.55)),
                               style: StrokeStyle(lineWidth: 1, dash: [2, 2.5]))
                case .plain:
                    ctx.stroke(line, with: .color(night ? .white.opacity(0.3) : t.ink3.opacity(0.55)), lineWidth: 1)
                }
            }
            for (i, p) in pts.enumerated() {
                let r = CGFloat(shape.points[i].r)
                let dot = Path(ellipseIn: CGRect(x: p.x - r, y: p.y - r, width: 2 * r, height: 2 * r))
                switch statuses[i] {
                case .met:
                    ctx.fill(dot, with: .color(accent))
                case .likely:
                    ctx.fill(dot, with: .color(ringFill))
                    ctx.stroke(dot, with: .color(accent), lineWidth: 1.2)
                    var half = Path()
                    half.move(to: CGPoint(x: p.x, y: p.y - r))
                    half.addArc(center: p, radius: r, startAngle: .degrees(-90), endAngle: .degrees(90), clockwise: true)
                    half.closeSubpath()
                    ctx.fill(half, with: .color(accent))
                case .unknown:
                    ctx.fill(dot, with: .color(ringFill))
                    ctx.stroke(dot, with: .color(night ? .white.opacity(0.75) : t.ink3), lineWidth: 1.2)
                case .notMet:
                    let red = night ? t.nightRed : t.bad
                    ctx.fill(dot, with: .color(ringFill))
                    ctx.stroke(dot, with: .color(red), lineWidth: 1.3)
                    var slash = Path()
                    let d = r * 0.7
                    slash.move(to: CGPoint(x: p.x - d, y: p.y + d))
                    slash.addLine(to: CGPoint(x: p.x + d, y: p.y - d))
                    ctx.stroke(slash, with: .color(red), style: StrokeStyle(lineWidth: 1.3, lineCap: .round))
                }
            }
        }
        .frame(width: CGFloat(shape.width), height: height)
        .accessibilityElement()
        .accessibilityLabel(Words.statuses(statuses))
    }
}

/// Cassiopeia's W, the app's mark: white stars sized by brightness, Navi in the accent.
struct BrandMark: View {
    var width: CGFloat = 40
    @Environment(\.tokens) private var t

    var body: some View {
        let scale = width / CGFloat(Sky.wSize.width)
        Canvas { ctx, _ in
            let pts = Sky.w.map { CGPoint(x: CGFloat($0.x) * scale, y: CGFloat($0.y) * scale) }
            var path = Path()
            path.addLines(pts)
            ctx.stroke(path, with: .color(.white.opacity(0.32)), lineWidth: max(0.8, scale * 0.9))
            for (i, s) in Sky.w.enumerated() {
                let r = CGFloat(s.r) * scale
                let dot = Path(ellipseIn: CGRect(x: pts[i].x - r, y: pts[i].y - r, width: 2 * r, height: 2 * r))
                ctx.fill(dot, with: .color(i == Sky.accentStar ? t.nightAccent : .white))
            }
        }
        .frame(width: width, height: width * CGFloat(Sky.wSize.height / Sky.wSize.width))
        .accessibilityHidden(true)
    }
}

/// A requirement's status as an icon, in the same circle language.
struct StatusIcon: View {
    let status: CheckStatus
    var size: CGFloat = 20
    @Environment(\.tokens) private var t

    var body: some View {
        ZStack {
            switch status {
            case .met:
                Circle().fill(t.accent)
                Image(systemName: "checkmark").font(.system(size: size * 0.5, weight: .bold)).foregroundStyle(t.onAccent)
            case .likely:
                Circle().strokeBorder(t.accent, lineWidth: 1.5)
                HalfDisc().fill(t.accent).padding(size * 0.08)
            case .unknown:
                Circle().strokeBorder(t.ink3, style: StrokeStyle(lineWidth: 1.5, dash: [2.6, 2.2]))
            case .notMet:
                Circle().fill(t.bad)
                Image(systemName: "xmark").font(.system(size: size * 0.45, weight: .bold)).foregroundStyle(t.card)
            }
        }
        .frame(width: size, height: size)
        .accessibilityLabel(Words.status(status))
    }
}

/// The left half of a disc.
struct HalfDisc: Shape {
    func path(in rect: CGRect) -> Path {
        var p = Path()
        let c = CGPoint(x: rect.midX, y: rect.midY)
        p.move(to: CGPoint(x: rect.midX, y: rect.minY))
        p.addArc(center: c, radius: min(rect.width, rect.height) / 2, startAngle: .degrees(-90), endAngle: .degrees(90),
                 clockwise: true)
        p.closeSubpath()
        return p
    }
}

/// Faint stars on the night sky, always in the same places for a seed.
struct StarField: View {
    var seed: String = "sky"
    var count: Int = 70

    var body: some View {
        Canvas { ctx, size in
            let stars = Sky.field(seed: seed, count: count, width: 400, height: 260)
            let sx = size.width / 400, sy = size.height / 260
            for s in stars {
                let r = CGFloat(s.point.r)
                let rect = CGRect(x: CGFloat(s.point.x) * sx - r, y: CGFloat(s.point.y) * sy - r, width: 2 * r, height: 2 * r)
                ctx.fill(Path(ellipseIn: rect), with: .color(.white.opacity(s.opacity)))
            }
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

/// The night sky behind the top of the listings and the opening.
struct NightBackground: View {
    var seed: String = "sky"
    @Environment(\.tokens) private var t

    var body: some View {
        ZStack {
            LinearGradient(colors: [t.nightTop, t.night], startPoint: .top, endPoint: .bottom)
            StarField(seed: seed)
        }
    }
}
