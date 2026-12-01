import CassiopeiaKit
import SwiftUI

/// The opening, as in the prototype: on the night sky the five stars of the W come out one by one, the lines are drawn,
/// Navi lights in the accent with a soft glow, then CASSIOPEIA appears. About 2.4 seconds; a tap skips it. With Reduce
/// Motion on, it shows still for a moment.
struct OpeningView: View {
    /// Stays on the last frame until a tap (the UI test's screenshot).
    var hold = false
    var onFinish: () -> Void
    @Environment(\.tokens) private var t
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var stars = [Bool](repeating: false, count: 5)
    @State private var lines = [CGFloat](repeating: 0, count: 4)
    @State private var lit = false
    @State private var name = false
    @State private var leaving = false

    private let side: CGFloat = 270

    var body: some View {
        ZStack {
            NightBackground(seed: "launch")
            VStack(spacing: 6) {
                drawing
                    .frame(width: side, height: side)
                Wordmark(size: 17)
                    .foregroundStyle(.white.opacity(0.92))
                    .opacity(name ? 1 : 0)
                    .offset(y: name ? 0 : 6)
            }
            .offset(y: -20)
        }
        .ignoresSafeArea()
        .opacity(leaving ? 0 : 1)
        .contentShape(Rectangle())
        .onTapGesture { finish() }
        .accessibilityElement()
        .accessibilityLabel("Cassiopeia")
        .accessibilityAddTraits(.isImage)
        .accessibilityAction { finish() }
        .task { await play() }
    }

    private var drawing: some View {
        let s = side / 100
        let p = Sky.opening.map { CGPoint(x: CGFloat($0.x) * s, y: CGFloat($0.y) * s) }
        let navi = Sky.opening[Sky.accentStar]
        return ZStack {
            Circle()
                .fill(RadialGradient(colors: [t.nightAccent.opacity(0.5), t.nightAccent.opacity(0)], center: .center,
                                     startRadius: 0, endRadius: 14 * s))
                .frame(width: 28 * s, height: 28 * s)
                .position(p[Sky.accentStar])
                .opacity(lit ? 1 : 0)
                .scaleEffect(lit ? 1 : 0.4)
            ForEach(0..<4, id: \.self) { i in
                Segment(from: p[i], to: p[i + 1])
                    .trim(from: 0, to: lines[i])
                    .stroke(.white.opacity(0.42), style: StrokeStyle(lineWidth: 0.55 * s, lineCap: .round))
            }
            ForEach(0..<5, id: \.self) { i in
                Circle()
                    .fill(.white)
                    .frame(width: CGFloat(Sky.opening[i].r) * 2.5 * s, height: CGFloat(Sky.opening[i].r) * 2.5 * s)
                    .scaleEffect(stars[i] ? 1 : 0.15)
                    .opacity(stars[i] ? 1 : 0)
                    .position(p[i])
            }
            Circle()
                .fill(t.nightAccent)
                .frame(width: CGFloat(navi.r) * 2.5 * s, height: CGFloat(navi.r) * 2.5 * s)
                .position(p[Sky.accentStar])
                .opacity(lit ? 1 : 0)
        }
    }

    private func play() async {
        if reduceMotion {
            stars = stars.map { _ in true }
            lines = lines.map { _ in 1 }
            lit = true
            name = true
            try? await Task.sleep(for: .seconds(0.7))
            if !hold { finish() }
            return
        }
        for i in 0..<5 {
            try? await Task.sleep(for: .seconds(i == 0 ? 0.1 : 0.12))
            withAnimation(.spring(response: 0.45, dampingFraction: 0.75)) { stars[i] = true }
        }
        for i in 0..<4 {
            try? await Task.sleep(for: .seconds(i == 0 ? 0.08 : 0.13))
            withAnimation(.easeOut(duration: 0.36)) { lines[i] = 1 }
        }
        try? await Task.sleep(for: .seconds(0.15))
        withAnimation(.easeOut(duration: 0.9)) { lit = true }
        try? await Task.sleep(for: .seconds(0.15))
        withAnimation(.easeOut(duration: 0.7)) { name = true }
        try? await Task.sleep(for: .seconds(1.1))
        if !hold { finish() }
    }

    private func finish() {
        guard !leaving else { return }
        withAnimation(.easeOut(duration: 0.5)) { leaving = true }
        Task {
            try? await Task.sleep(for: .seconds(0.5))
            onFinish()
        }
    }
}

/// A straight line between two stars, drawn with trim.
private struct Segment: Shape {
    let from: CGPoint
    let to: CGPoint

    func path(in rect: CGRect) -> Path {
        var p = Path()
        p.move(to: from)
        p.addLine(to: to)
        return p
    }
}
