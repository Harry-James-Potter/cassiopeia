import CassiopeiaKit
import SwiftUI
import UIKit

/// One listing: photos, price, the watch's checklist with the listing's own words, the room, the price check, the trip,
/// what to watch out for, the application message for a rental, questions for the agent, and the description.
struct ListingDetailView: View {
    let id: String
    @Environment(AppModel.self) private var model
    @Environment(\.tokens) private var t
    @Environment(\.openURL) private var openURL
    @State private var listing: Listing? = nil
    @State private var showAll = false
    @State private var sampleAlert = false

    var body: some View {
        Group {
            if let l = listing ?? model.cached(id) {
                content(l)
            } else {
                ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .background(t.paper)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar(.hidden, for: .tabBar)
        .task {
            model.markOpened(id)
            listing = await model.detail(id)
        }
        .alert("A sample listing", isPresented: $sampleAlert) {
            Button("OK", role: .cancel) {}
        } message: {
            Text("The demo's listings aren't on a portal. With your server connected, this opens the listing's page.")
        }
    }

    /// The listing as it is now (status changes show at once).
    private func current(_ l: Listing) -> Listing {
        var l = l
        if let fresh = model.cached(l.id) {
            l.status = fresh.status
            l.statusNote = fresh.statusNote
        }
        return l
    }

    private func content(_ base: Listing) -> some View {
        let l = current(base)
        let watch = model.watch(l.match?.watch)
        return ScrollView {
            VStack(alignment: .leading, spacing: 22) {
                PhotoGallery(listing: l)
                    .frame(height: 260)
                    .clipShape(RoundedRectangle(cornerRadius: 24, style: .continuous))
                header(l)
                if let m = l.match, !m.checks.isEmpty { matchCard(m) }
                if let note = l.statusNote, !note.isEmpty, l.status != .new { noteCard(l, note) }
                if let s = l.summary, !s.isEmpty {
                    Text(s).font(.body).foregroundStyle(t.ink)
                }
                if let space = l.space, space.m2 != nil { spaceSection(space, watch?.fitObject) }
                if l.market != nil || (l.marketLine ?? "").isEmpty == false { priceSection(l) }
                if let trips = l.commute, !trips.isEmpty { travelSection(trips) }
                let warnings = (l.cons ?? []) + (l.redFlags ?? [])
                if !warnings.isEmpty { listSection("Watch out for", warnings, icon: "exclamationmark.circle") }
                if let message = l.applicationMessage, !message.isEmpty { messageSection(l, message) }
                if let qs = l.questions, !qs.isEmpty { questionsSection(qs) }
                if let d = l.description, !d.isEmpty { descriptionSection(d) }
                Text(sourceLine(l))
                    .font(.footnote)
                    .foregroundStyle(t.ink3)
            }
            .padding(.horizontal, 16)
            .padding(.top, 8)
            .padding(.bottom, 24)
        }
        .safeAreaInset(edge: .bottom) { actionBar(l) }
    }

    // MARK: - Sections

    private func header(_ l: Listing) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(Words.title(l))
                .font(.title2.weight(.bold))
                .foregroundStyle(t.ink)
                .accessibilityAddTraits(.isHeader)
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Text(Words.price(l)).font(.title3.weight(.semibold)).foregroundStyle(t.ink)
                if let before = l.previousPrice {
                    Text(Words.euro(before)).font(.subheadline).strikethrough().foregroundStyle(t.ink3)
                        .accessibilityLabel("was \(Words.euro(before))")
                }
            }
            if let terms = Words.rentTerms(l) {
                Text(terms + (l.deposit.map { ", deposit \(Words.euro($0))" } ?? ""))
                    .font(.subheadline).foregroundStyle(t.ink2)
            }
            Text(Words.what(l, long: true) + (l.energy.map { ", energy \($0)" } ?? ""))
                .font(.subheadline).foregroundStyle(t.ink2)
        }
    }

    private func matchCard(_ m: Match) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 14) {
                ConstellationView(statuses: m.statuses, seed: m.watch, step: 24, height: 40, behind: t.card)
                VStack(alignment: .leading, spacing: 2) {
                    Text("\(m.scoreInt)").font(.title.weight(.bold).monospacedDigit()).foregroundStyle(t.ink)
                    Text(Words.verdictLine(m)).font(.subheadline).foregroundStyle(t.ink2)
                }
                Spacer(minLength: 0)
            }
            if let name = m.name {
                Text(name).font(.footnote.weight(.semibold)).foregroundStyle(t.ink3)
            }
            Divider()
            VStack(alignment: .leading, spacing: 14) {
                ForEach(m.checks) { c in
                    HStack(alignment: .top, spacing: 12) {
                        StatusIcon(status: c.status, size: 20).padding(.top, 2)
                        VStack(alignment: .leading, spacing: 3) {
                            Text(c.text + (c.isNice ? " (nice to have)" : ""))
                                .font(.subheadline.weight(.semibold))
                                .foregroundStyle(t.ink)
                                .fixedSize(horizontal: false, vertical: true)
                            if let e = c.evidence, !e.isEmpty {
                                Text("« \(e) »")
                                    .font(.system(.subheadline, design: .serif).italic())
                                    .foregroundStyle(t.ink2)
                                    .fixedSize(horizontal: false, vertical: true)
                            } else {
                                Text(c.status == .unknown ? "The listing doesn't say." : Words.status(c.status))
                                    .font(.footnote).foregroundStyle(t.ink3)
                            }
                            if let n = c.note, !n.isEmpty {
                                Text(n).font(.footnote).foregroundStyle(t.ink3)
                            }
                        }
                    }
                    .accessibilityElement(children: .combine)
                }
            }
        }
        .padding(16)
        .card(t, radius: 22)
    }

    private func noteCard(_ l: Listing, _ note: String) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: l.status == .rejected ? "xmark.circle" : "note.text").foregroundStyle(t.ink2)
            VStack(alignment: .leading, spacing: 2) {
                Text(l.status.title).font(.footnote.weight(.semibold)).foregroundStyle(t.ink2)
                Text(note).font(.subheadline).foregroundStyle(t.ink)
            }
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .card(t, radius: 16)
    }

    private func spaceSection(_ s: Space, _ fit: FitObject?) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            SectionTitle(text: "The largest room")
            Text(spaceLine(s)).font(.body).foregroundStyle(t.ink)
            if let length = s.length, let width = s.width, let fit, fit.areaLengthM != nil {
                FitDrawing(roomLength: length, roomWidth: width, fit: fit)
                    .frame(height: 170)
                    .padding(12)
                    .card(t)
            }
        }
    }

    private func spaceLine(_ s: Space) -> String {
        var parts: [String] = []
        let label = Words.capitalized(s.label ?? "room")
        if let m2 = s.m2 { parts.append("\(label) of \(Words.number(m2))\u{00A0}m²") }
        if let length = s.length, let width = s.width { parts.append("\(Words.number(length)) × \(Words.number(width))\u{00A0}m") }
        if let c = s.ceiling { parts.append("\(Words.number(c))\u{00A0}m under the ceiling") }
        return parts.joined(separator: ", ")
    }

    private func priceSection(_ l: Listing) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            SectionTitle(text: l.isRental ? "The rent" : "The price")
            if let line = l.marketLine, !line.isEmpty {
                Text(line).font(.body).foregroundStyle(t.ink)
            }
            if let m = l.market, m.lowM2 != nil, m.highM2 != nil, m.priceM2 != nil {
                PriceRuler(market: m)
                    .frame(height: 74)
                    .padding(14)
                    .card(t)
            }
        }
    }

    private func travelSection(_ trips: [Trip]) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            SectionTitle(text: "Getting there")
            VStack(alignment: .leading, spacing: 8) {
                ForEach(Array(trips.enumerated()), id: \.offset) { _, trip in
                    HStack(spacing: 10) {
                        Image(systemName: trip.mode == "walk" ? "figure.walk" : trip.mode == "bike" ? "bicycle" : "car")
                            .frame(width: 22)
                            .foregroundStyle(t.ink2)
                        Text("\(trip.approx == true ? "About " : "")\(Words.number(trip.minutes, decimals: 0)) min to \(trip.place)")
                            .foregroundStyle(t.ink)
                        if let km = trip.km {
                            Text("\(Words.number(km)) km").foregroundStyle(t.ink3)
                        }
                    }
                    .font(.body)
                }
            }
        }
    }

    private func listSection(_ title: String, _ items: [String], icon: String) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            SectionTitle(text: title)
            VStack(alignment: .leading, spacing: 8) {
                ForEach(items, id: \.self) { item in
                    HStack(alignment: .top, spacing: 10) {
                        Image(systemName: icon).foregroundStyle(t.ink2).padding(.top, 2)
                        Text(item).foregroundStyle(t.ink).fixedSize(horizontal: false, vertical: true)
                    }
                }
            }
        }
    }

    private func messageSection(_ l: Listing, _ message: String) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            SectionTitle(text: "Your application message")
            Text("Rentals go fast. Copy it, then paste it on the portal.")
                .font(.subheadline).foregroundStyle(t.ink2)
            Text(message)
                .font(.callout)
                .foregroundStyle(t.ink)
                .textSelection(.enabled)
                .padding(14)
                .frame(maxWidth: .infinity, alignment: .leading)
                .card(t, radius: 16)
            Button {
                UIPasteboard.general.string = message
                model.toast = Toast(text: "Message copied.")
            } label: {
                Label("Copy the message", systemImage: "doc.on.doc")
                    .font(.subheadline.weight(.semibold))
            }
        }
    }

    private func questionsSection(_ qs: [String]) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            SectionTitle(text: "Questions for the agent")
            VStack(alignment: .leading, spacing: 8) {
                ForEach(qs, id: \.self) { q in
                    HStack(alignment: .top, spacing: 10) {
                        Image(systemName: "questionmark.bubble").foregroundStyle(t.ink2).padding(.top, 2)
                        Text(q).foregroundStyle(t.ink).fixedSize(horizontal: false, vertical: true)
                    }
                }
            }
            Button {
                UIPasteboard.general.string = qs.joined(separator: "\n")
                model.toast = Toast(text: "Questions copied.")
            } label: {
                Label("Copy the questions", systemImage: "doc.on.doc").font(.subheadline.weight(.semibold))
            }
        }
    }

    private func descriptionSection(_ d: String) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            SectionTitle(text: "The listing's words")
            Text(d)
                .font(.system(.body, design: .serif))
                .foregroundStyle(t.ink)
                .lineSpacing(3)
                .lineLimit(showAll ? nil : 8)
                .textSelection(.enabled)
            if !showAll && d.count > 420 {
                Button("Read all") { withAnimation { showAll = true } }
                    .font(.subheadline.weight(.semibold))
            }
        }
    }

    private func sourceLine(_ l: Listing) -> String {
        var s = "From \(Words.portal(l.source))"
        let seen = Words.ago(l.firstSeenDate())
        if !seen.text.isEmpty { s += ", seen \(seen.text)" }
        if l.textSource == "alert" { s += ". The portal's page couldn't be read, so some details may be missing." }
        return s
    }

    // MARK: - Actions

    private func actionBar(_ l: Listing) -> some View {
        HStack(spacing: 10) {
            Button {
                if l.status == .rejected { model.setStatus(l, .new) } else { model.rejecting = l }
            } label: {
                Image(systemName: l.status == .rejected ? "arrow.uturn.backward" : "xmark")
            }
            .buttonStyle(GlassCircleButtonStyle(tint: l.status == .rejected ? t.ink : t.bad))
            .accessibilityLabel(l.status == .rejected ? "Bring back" : "Reject")

            Button {
                model.setStatus(l, l.status == .interesting ? .new : .interesting)
            } label: {
                Image(systemName: l.status == .interesting ? "bookmark.fill" : "bookmark")
            }
            .buttonStyle(GlassCircleButtonStyle(tint: l.status == .interesting ? t.tint : t.ink))
            .accessibilityLabel(l.status == .interesting ? "Shortlisted" : "Shortlist")

            Button {
                if let message = l.applicationMessage, !message.isEmpty {
                    UIPasteboard.general.string = message
                }
                if let s = l.url, let url = URL(string: s) {
                    openURL(url)
                } else {
                    sampleAlert = true
                }
            } label: {
                Text(l.applicationMessage?.isEmpty == false ? "Copy message & open" : "Open on \(Words.portal(l.source))")
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
            }
            .buttonStyle(PrimaryButtonStyle(t: t))
        }
        .padding(.horizontal, 16)
        .padding(.top, 10)
        .padding(.bottom, 6)
        .background(alignment: .top) {
            LinearGradient(colors: [t.paper.opacity(0), t.paper.opacity(0.95), t.paper], startPoint: .top, endPoint: .bottom)
                .padding(.top, -24)
                .ignoresSafeArea()
        }
    }
}

/// The listing's photos, swiped through; the demo's are out-of-focus fields in each photo's colours.
struct PhotoGallery: View {
    let listing: Listing
    @Environment(\.tokens) private var t

    var body: some View {
        let urls = listing.photoURLs
        let colours = listing.placeholders ?? []
        if !urls.isEmpty {
            TabView {
                ForEach(urls, id: \.self) { url in
                    AsyncImage(url: url) { phase in
                        switch phase {
                        case .success(let image): image.resizable().scaledToFill()
                        case .failure: empty
                        default: ZStack { t.card; ProgressView() }
                        }
                    }
                }
            }
            .tabViewStyle(.page(indexDisplayMode: urls.count > 1 ? .automatic : .never))
        } else if !colours.isEmpty {
            TabView {
                ForEach(Array(colours.enumerated()), id: \.offset) { _, c in
                    PhotoPlaceholder(colours: c)
                }
            }
            .tabViewStyle(.page(indexDisplayMode: colours.count > 1 ? .automatic : .never))
            .accessibilityLabel("Photo placeholders: the demo has no real photos")
        } else {
            empty
        }
    }

    private var empty: some View {
        ZStack {
            t.card
            VStack(spacing: 8) {
                Image(systemName: "photo").font(.largeTitle)
                Text("No photos").font(.subheadline)
            }
            .foregroundStyle(t.ink3)
        }
    }
}

/// A photo while it loads: soft fields of its colours, so nothing pretends to be a real picture.
struct PhotoPlaceholder: View {
    let colours: [String]

    var body: some View {
        let c = colours.compactMap { Color(css: $0) }
        GeometryReader { geo in
            ZStack {
                LinearGradient(colors: c.isEmpty ? [.gray] : [c[0], c.count > 1 ? c[1] : c[0], c.last ?? c[0]],
                               startPoint: .top, endPoint: .bottom)
                if c.count > 2 {
                    Ellipse().fill(c[2]).frame(width: geo.size.width * 0.9, height: geo.size.height * 0.5)
                        .offset(x: geo.size.width * 0.15, y: geo.size.height * 0.1)
                }
                if c.count > 1 {
                    Circle().fill(c[1]).frame(width: geo.size.width * 0.6)
                        .offset(x: -geo.size.width * 0.2, y: -geo.size.height * 0.05)
                }
                LinearGradient(colors: [.white.opacity(0.25), .clear], startPoint: .topLeading, endPoint: .center)
            }
            .blur(radius: min(geo.size.width, geo.size.height) * 0.12)
            .frame(width: geo.size.width, height: geo.size.height)
            .clipped()
        }
        .accessibilityHidden(true)
    }
}
