import CassiopeiaKit
import SwiftUI

/// Your watches: each one's constellation with its best candidate, how many listings wait, and its requirements.
struct WatchesTab: View {
    @Environment(AppModel.self) private var model
    @Environment(\.tokens) private var t

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 14) {
                    Text("Each watch is a search with your own requirements. Every listing is checked against them.")
                        .font(.subheadline)
                        .foregroundStyle(t.ink2)
                        .frame(maxWidth: .infinity, alignment: .leading)
                    if model.watches.isEmpty {
                        Text(model.isDemo ? "Loading…" : "No watches on your server yet. Add them to config.toml.")
                            .foregroundStyle(t.ink2)
                            .padding(.vertical, 30)
                    }
                    ForEach(model.watches) { w in
                        NavigationLink(value: w.id) {
                            WatchCard(watch: w, info: model.sky[w.id])
                        }
                        .buttonStyle(.plain)
                        .accessibilityIdentifier("watch-\(w.id)")
                    }
                }
                .padding(.horizontal, 16)
                .padding(.bottom, 24)
            }
            .background(t.paper)
            .navigationTitle("Watches")
            .navigationDestination(for: String.self) { id in
                if let w = model.watch(id) { WatchDetailView(watch: w) }
            }
        }
    }
}

struct WatchCard: View {
    let watch: Watch
    let info: SkyInfo?
    @Environment(\.tokens) private var t

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ZStack(alignment: .leading) {
                NightBackground(seed: watch.id)
                ConstellationView(statuses: statuses, seed: watch.id, step: 34, height: 70, night: true)
                    .padding(.horizontal, 18)
            }
            .frame(height: 96)
            .clipped()
            VStack(alignment: .leading, spacing: 4) {
                HStack {
                    Text(watch.name).font(.headline).foregroundStyle(t.ink)
                    Spacer()
                    Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(t.ink3)
                }
                Text(line).font(.subheadline).foregroundStyle(t.ink2)
            }
            .padding(14)
        }
        .card(t, radius: 22)
        .clipShape(RoundedRectangle(cornerRadius: 22, style: .continuous))
        .accessibilityElement(children: .combine)
    }

    private var statuses: [CheckStatus] {
        if let m = info?.best?.match, m.watch == watch.id, m.checks.count == watch.requirements.count { return m.statuses }
        return watch.requirements.map { _ in .unknown }
    }

    private var line: String {
        let n = info?.toReview ?? 0
        let kind = watch.isRental ? "To rent" : "To buy"
        let req = watch.requirements.count
        return "\(kind), \(n > 0 ? "\(n) to review" : "nothing new"), \(req) requirement\(req == 1 ? "" : "s")"
    }
}

/// One watch: what it searches and its requirements.
struct WatchDetailView: View {
    let watch: Watch
    @Environment(AppModel.self) private var model
    @Environment(\.tokens) private var t

    var body: some View {
        List {
            Section("Search") {
                row("For", watch.isRental ? "Rent" : "Sale")
                if let types = watch.filters?.types, !types.isEmpty {
                    row("Type", types.map { Words.capitalized(Words.kind($0)) }.joined(separator: ", "))
                }
                if let p = watch.filters?.maxPrice {
                    row(watch.isRental ? "Up to (a month)" : "Up to", Words.euro(p))
                }
                if let s = watch.filters?.minSurfaceM2 { row("At least", "\(Words.number(s))\u{00A0}m²") }
                if let r = watch.filters?.minRooms { row("Rooms", "\(Words.number(r, decimals: 0)) or more") }
                if let c = watch.filters?.center, !c.isEmpty {
                    row("Around", c + (watch.filters?.radiusKm.map { ", \(Words.number($0, decimals: 0)) km" } ?? ""))
                }
            }
            Section {
                ForEach(watch.requirements) { r in
                    HStack(alignment: .top, spacing: 12) {
                        Circle()
                            .fill(r.nice ? Color.clear : t.ink)
                            .overlay(Circle().strokeBorder(r.nice ? t.ink3 : t.ink, lineWidth: 1.5))
                            .frame(width: 9, height: 9)
                            .padding(.top, 6)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(r.text).foregroundStyle(t.ink)
                            Text(r.nice ? "Nice to have" : "Must have").font(.footnote).foregroundStyle(t.ink3)
                        }
                    }
                    .accessibilityElement(children: .combine)
                }
            } header: {
                Text("Requirements")
            } footer: {
                Text(model.isDemo
                     ? "Must-haves count fully, nice-to-haves half. A must-have that isn't met caps the score at 40."
                     : "Must-haves count fully, nice-to-haves half. Edit watches in config.toml on your server.")
            }
            if let fit = watch.fitObject, let name = fit.name {
                Section("Must fit in the largest room") {
                    row(Words.capitalized(name), "\(Words.number(fit.lengthM ?? 0)) × \(Words.number(fit.widthM ?? 0)) m")
                    if let l = fit.areaLengthM, let w = fit.areaWidthM {
                        row("With room to play", "\(Words.number(l)) × \(Words.number(w)) m")
                    }
                }
            }
            Section {
                Button {
                    model.select(watch: watch.id)
                    model.tab = .listings
                } label: {
                    Label("Show its listings", systemImage: "list.bullet")
                }
            }
        }
        .navigationTitle(watch.name)
        .navigationBarTitleDisplayMode(.inline)
    }

    private func row(_ title: String, _ value: String) -> some View {
        HStack {
            Text(title).foregroundStyle(t.ink2)
            Spacer()
            Text(value).foregroundStyle(t.ink).multilineTextAlignment(.trailing)
        }
        .accessibilityElement(children: .combine)
    }
}
