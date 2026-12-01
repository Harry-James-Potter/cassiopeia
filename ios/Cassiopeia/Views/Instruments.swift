import CassiopeiaKit
import SwiftUI

/// Where the price per m² sits among the area's: the usual range as a band, the median as a tick, this listing as a marker.
struct PriceRuler: View {
    let market: Market
    @Environment(\.tokens) private var t

    var body: some View {
        let low = market.lowM2 ?? 0, high = market.highM2 ?? 1, price = market.priceM2 ?? 0, median = market.medianM2 ?? 0
        let lo = min(low, price) * 0.92, hi = max(high, price) * 1.06
        let unit = market.isRent ? "€/m² a month" : "€/m²"
        GeometryReader { geo in
            let w = geo.size.width
            let x = { (v: Double) in CGFloat((v - lo) / max(hi - lo, 0.0001)) * w }
            ZStack(alignment: .topLeading) {
                Capsule().fill(t.ink.opacity(0.08)).frame(height: 8).offset(y: 30)
                Capsule().fill(t.ink.opacity(0.2)).frame(width: max(4, x(high) - x(low)), height: 8).offset(x: x(low), y: 30)
                Rectangle().fill(t.ink2).frame(width: 2, height: 18).offset(x: x(median) - 1, y: 25)
                Text("usual \(Words.number(median, decimals: market.isRent ? 1 : 0)) \(unit)")
                    .font(.caption).foregroundStyle(t.ink2)
                    .fixedSize()
                    .offset(x: min(max(0, x(median) - 50), w - 120), y: 48)
                Image(systemName: "arrowtriangle.down.fill")
                    .font(.system(size: 14))
                    .foregroundStyle(t.accent)
                    .offset(x: x(price) - 7, y: 10)
                Text("this one \(Words.number(price, decimals: market.isRent ? 1 : 0))")
                    .font(.caption.weight(.semibold)).foregroundStyle(t.ink)
                    .fixedSize()
                    .offset(x: min(max(0, x(price) - 40), w - 110), y: -6)
            }
        }
        .accessibilityElement()
        .accessibilityLabel("This one \(Words.number(price)) \(unit), usual \(Words.number(median)) \(unit), range \(Words.number(low)) to \(Words.number(high))")
    }
}

/// The room from above, to scale, with the playing area and the table in the middle.
struct FitDrawing: View {
    let roomLength: Double
    let roomWidth: Double
    let fit: FitObject
    @Environment(\.tokens) private var t

    var body: some View {
        let areaL = fit.areaLengthM ?? 0, areaW = fit.areaWidthM ?? 0
        let tableL = fit.lengthM ?? 2.74, tableW = fit.widthM ?? 1.525
        let fits = (roomLength >= areaL && roomWidth >= areaW) || (roomLength >= areaW && roomWidth >= areaL)
        GeometryReader { geo in
            let spanL = max(roomLength, areaL), spanW = max(roomWidth, areaW)
            let s = min(geo.size.width / CGFloat(spanL), (geo.size.height - 22) / CGFloat(spanW))
            let origin = CGPoint(x: (geo.size.width - CGFloat(spanL) * s) / 2, y: 0)
            ZStack(alignment: .topLeading) {
                Rectangle()
                    .strokeBorder(t.ink, lineWidth: 2)
                    .frame(width: CGFloat(roomLength) * s, height: CGFloat(roomWidth) * s)
                    .offset(x: origin.x + CGFloat(spanL - roomLength) / 2 * s, y: origin.y + CGFloat(spanW - roomWidth) / 2 * s)
                Rectangle()
                    .fill(t.accent.opacity(0.13))
                    .overlay(Rectangle().strokeBorder(t.accent, style: StrokeStyle(lineWidth: 1.2, dash: [5, 3])))
                    .frame(width: CGFloat(areaL) * s, height: CGFloat(areaW) * s)
                    .offset(x: origin.x + CGFloat(spanL - areaL) / 2 * s, y: origin.y + CGFloat(spanW - areaW) / 2 * s)
                Rectangle()
                    .fill(t.ink)
                    .frame(width: CGFloat(tableL) * s, height: CGFloat(tableW) * s)
                    .offset(x: origin.x + CGFloat(spanL - tableL) / 2 * s, y: origin.y + CGFloat(spanW - tableW) / 2 * s)
                Text(fits ? "The playing area fits" : "The playing area doesn't fit")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(fits ? t.accentInk : t.bad)
                    .offset(x: 0, y: CGFloat(spanW) * s + 6)
            }
        }
        .accessibilityElement()
        .accessibilityLabel("Room \(Words.number(roomLength)) by \(Words.number(roomWidth)) metres. Playing area \(Words.number(areaL)) by \(Words.number(areaW)): \(fits ? "it fits" : "it doesn't fit").")
    }
}
