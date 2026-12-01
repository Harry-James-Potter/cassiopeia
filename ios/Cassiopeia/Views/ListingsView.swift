import CassiopeiaKit
import SwiftUI
import UIKit

/// The listings: the night sky at the top with your watches, then the listings of the chosen watch and tab.
/// Swipe right to shortlist, left to reject.
struct ListingsTab: View {
    @Environment(AppModel.self) private var model
    @Environment(\.tokens) private var t
    @State private var path: [String] = []

    var body: some View {
        NavigationStack(path: $path) {
            List {
                controls
                    .listRowInsets(EdgeInsets(top: 12, leading: 16, bottom: 4, trailing: 16))
                    .listRowSeparator(.hidden)
                    .listRowBackground(Color.clear)
                if let problem = model.problem {
                    ProblemRow(text: problem)
                        .listRowSeparator(.hidden)
                        .listRowBackground(Color.clear)
                }
                ForEach(model.items) { l in
                    Button {
                        path.append(l.id)
                    } label: {
                        ListingRow(listing: l, isNew: model.isNew(l), watchName: watchName(l))
                    }
                    .buttonStyle(.plain)
                    .accessibilityIdentifier("row-\(l.id)")
                    .listRowInsets(EdgeInsets(top: 5, leading: 16, bottom: 5, trailing: 16))
                    .listRowSeparator(.hidden)
                    .listRowBackground(Color.clear)
                    .swipeActions(edge: .leading, allowsFullSwipe: true) { leadingActions(l) }
                    .swipeActions(edge: .trailing, allowsFullSwipe: false) { trailingActions(l) }
                    .contextMenu { menu(l) }
                }
                if model.items.isEmpty && model.problem == nil && !model.loading {
                    EmptyListRow()
                        .listRowSeparator(.hidden)
                        .listRowBackground(Color.clear)
                }
                if model.hiddenWeaker > 0 {
                    Button {
                        model.showWeaker()
                    } label: {
                        Text("Show \(model.hiddenWeaker) weaker match\(model.hiddenWeaker > 1 ? "es" : "")")
                            .font(.subheadline.weight(.semibold))
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 12)
                    }
                    .listRowSeparator(.hidden)
                    .listRowBackground(Color.clear)
                }
            }
            .listStyle(.plain)
            .scrollContentBackground(.hidden)
            .background(t.paper)
            .safeAreaInset(edge: .top, spacing: 0) { SkyStrip() }
            .refreshable { await model.refresh() }
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .principal) {
                    HStack(spacing: 9) {
                        BrandMark(width: 34)
                        Text("Cassiopeia").font(.title3.weight(.bold)).foregroundStyle(.white)
                    }
                    .accessibilityElement(children: .combine)
                    .accessibilityLabel("Cassiopeia")
                    .accessibilityAddTraits(.isHeader)
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button {
                        model.adding = true
                    } label: {
                        Image(systemName: "plus")
                    }
                    .accessibilityLabel("Add a listing")
                }
            }
            .toolbarBackground(t.night, for: .navigationBar)
            .toolbarBackground(.visible, for: .navigationBar)
            .toolbarColorScheme(.dark, for: .navigationBar)
            .navigationDestination(for: String.self) { id in
                ListingDetailView(id: id)
            }
        }
    }

    private func watchName(_ l: Listing) -> String? {
        guard model.watchID == nil else { return nil }
        return l.match?.name ?? model.watch(l.match?.watch)?.name
    }

    /// The tabs (To review, Shortlist...) and the order.
    private var controls: some View {
        VStack(spacing: 10) {
            Picker("Show", selection: Binding(get: { model.status }, set: { model.select(status: $0) })) {
                ForEach(ListingStatus.allCases) { s in
                    Text(tabTitle(s)).tag(s)
                }
            }
            .pickerStyle(.segmented)
            .accessibilityIdentifier("status")
            HStack {
                Text(countLine)
                    .font(.subheadline)
                    .foregroundStyle(t.ink2)
                Spacer()
                Menu {
                    Picker("Order", selection: Binding(get: { model.sort }, set: { model.select(sort: $0) })) {
                        ForEach(SortOrder.allCases) { s in
                            Text(s.title).tag(s)
                        }
                    }
                } label: {
                    HStack(spacing: 4) {
                        Text(model.sort.title).font(.subheadline.weight(.semibold))
                        Image(systemName: "chevron.up.chevron.down").font(.caption.weight(.semibold))
                    }
                    .foregroundStyle(t.ink)
                }
                .accessibilityLabel("Order: \(model.sort.title)")
            }
        }
    }

    private func tabTitle(_ s: ListingStatus) -> String {
        let n = model.counts.count(s)
        let short = s == .new ? "To review" : s.title
        return n > 0 ? "\(short) \(n)" : short
    }

    private var countLine: String {
        let n = model.items.count
        if model.loading && n == 0 { return "Loading…" }
        return n == 1 ? "1 listing" : "\(n) listings"
    }

    @ViewBuilder private func leadingActions(_ l: Listing) -> some View {
        if l.status == .interesting {
            Button {
                model.setStatus(l, .new)
            } label: {
                Label("Unshortlist", systemImage: "bookmark.slash")
            }
            .tint(t.ink3)
        } else {
            Button {
                model.setStatus(l, .interesting)
            } label: {
                Label("Shortlist", systemImage: "bookmark")
            }
            .tint(t.tint)
        }
    }

    @ViewBuilder private func trailingActions(_ l: Listing) -> some View {
        if l.status == .rejected {
            Button {
                model.setStatus(l, .new)
            } label: {
                Label("Bring back", systemImage: "arrow.uturn.backward")
            }
            .tint(t.ink3)
        } else {
            Button {
                model.rejecting = l
            } label: {
                Label("Reject", systemImage: "xmark")
            }
            .tint(t.bad)
        }
    }

    @ViewBuilder private func menu(_ l: Listing) -> some View {
        if l.status != .interesting {
            Button("Shortlist", systemImage: "bookmark") { model.setStatus(l, .interesting) }
        }
        if l.status != .visited {
            Button("Mark as visited", systemImage: "figure.walk") { model.setStatus(l, .visited) }
        }
        if l.status != .new {
            Button("Back to review", systemImage: "tray") { model.setStatus(l, .new) }
        }
        if l.status != .rejected {
            Button("Reject…", systemImage: "xmark", role: .destructive) { model.rejecting = l }
        }
    }
}

/// The night strip under the bar: all watches, then each watch with its best candidate's constellation.
struct SkyStrip: View {
    @Environment(AppModel.self) private var model
    @Environment(\.tokens) private var t

    var body: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                SkyChip(selected: model.watchID == nil, title: "All watches", info: model.sky[""]) {
                    BrandMark(width: 40)
                } action: {
                    model.select(watch: nil)
                }
                ForEach(model.watches) { w in
                    let info = model.sky[w.id]
                    SkyChip(selected: model.watchID == w.id, title: w.name, info: info) {
                        ConstellationView(statuses: statuses(w, info), seed: w.id, step: 18, height: 30, night: true)
                    } action: {
                        model.select(watch: w.id)
                    }
                }
            }
            .padding(.horizontal, 12)
            .padding(.top, 4)
            .padding(.bottom, 12)
        }
        .background(NightBackground(seed: "strip").ignoresSafeArea(edges: .top))
    }

    /// The best candidate's statuses, or rings when nothing waits.
    private func statuses(_ w: Watch, _ info: SkyInfo?) -> [CheckStatus] {
        if let m = info?.best?.match, m.watch == w.id, m.checks.count == w.requirements.count { return m.statuses }
        return w.requirements.map { _ in .unknown }
    }
}

struct SkyChip<Art: View>: View {
    let selected: Bool
    let title: String
    let info: SkyInfo?
    @ViewBuilder let art: () -> Art
    let action: () -> Void
    @Environment(\.tokens) private var t

    var body: some View {
        Button(action: action) {
            VStack(alignment: .leading, spacing: 6) {
                art()
                    .frame(height: 30, alignment: .leading)
                Text(title)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(.white.opacity(selected ? 1 : 0.86))
                    .lineLimit(1)
                Text(reviewLine)
                    .font(.footnote.weight((info?.toReview ?? 0) > 0 ? .semibold : .regular))
                    .foregroundStyle((info?.toReview ?? 0) > 0 ? t.nightAccentInk : .white.opacity(0.6))
                    .lineLimit(1)
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 10)
            .frame(minWidth: 120, alignment: .leading)
            .background(.white.opacity(selected ? 0.1 : 0), in: RoundedRectangle(cornerRadius: 16, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).strokeBorder(.white.opacity(selected ? 0.16 : 0)))
        }
        .buttonStyle(.plain)
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(title), \(reviewLine)")
        .accessibilityAddTraits(selected ? [.isButton, .isSelected] : .isButton)
    }

    private var reviewLine: String {
        let n = info?.toReview ?? 0
        return n > 0 ? "\(n) to review" : "Nothing new"
    }
}

/// One listing in the list: the watch's constellation and score, the price, what it is, the price check and the trip.
struct ListingRow: View {
    let listing: Listing
    let isNew: Bool
    var watchName: String? = nil
    @Environment(\.tokens) private var t

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            ZStack(alignment: .topLeading) {
                ListingThumb(listing: listing)
                    .frame(width: 66, height: 66)
                    .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
                if isNew {
                    Circle()
                        .fill(t.accent)
                        .frame(width: 14, height: 14)
                        .overlay(Circle().strokeBorder(t.card, lineWidth: 2.5))
                        .offset(x: -4, y: -4)
                        .accessibilityHidden(true)
                }
            }
            VStack(alignment: .leading, spacing: 4) {
                HStack(spacing: 8) {
                    if let m = listing.match, !m.checks.isEmpty {
                        ConstellationView(statuses: m.statuses, seed: m.watch, step: 13, height: 20)
                    }
                    if let m = listing.match {
                        Text("\(m.scoreInt)")
                            .font(.headline.monospacedDigit())
                            .foregroundStyle(m.verdict == .unlikely ? t.ink3 : t.ink)
                    }
                    Spacer(minLength: 4)
                    Text(Words.price(listing))
                        .font(.subheadline.weight(.bold))
                        .foregroundStyle(t.ink)
                        .lineLimit(1)
                        .minimumScaleFactor(0.8)
                }
                if let watchName {
                    Text(watchName)
                        .font(.footnote.weight(.medium))
                        .foregroundStyle(t.ink2)
                        .lineLimit(1)
                }
                Text(Words.what(listing) + (listing.city.map { " in \($0)" } ?? ""))
                    .font(.body.weight(.semibold))
                    .foregroundStyle(t.ink)
                    .lineLimit(2)
                    .fixedSize(horizontal: false, vertical: true)
                meta
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .card(t)
        .contentShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
        .accessibilityElement(children: .combine)
        .accessibilityLabel(spoken)
    }

    private var meta: some View {
        let seen = Words.ago(listing.firstSeenDate())
        let parts = [Words.marketShort(listing.market), Words.tripShort(listing.commute)].compactMap { $0 }
        return (Text(parts.joined(separator: ", ") + (parts.isEmpty || seen.text.isEmpty ? "" : ", "))
            .foregroundStyle(t.ink2)
            + Text(seen.text).foregroundStyle(seen.fresh ? t.accentInk : t.ink2).fontWeight(seen.fresh ? .semibold : .regular))
            .font(.footnote)
            .lineLimit(2)
    }

    private var spoken: String {
        var s = (isNew ? "New. " : "") + Words.what(listing)
        if let c = listing.city { s += " in \(c)" }
        s += ", \(Words.price(listing))"
        if let m = listing.match { s += ", match \(m.scoreInt), \(Words.statuses(m.statuses))" }
        return s
    }
}

/// A listing's first photo, or its demo colours, or a house.
struct ListingThumb: View {
    let listing: Listing
    @Environment(\.tokens) private var t

    var body: some View {
        if let url = listing.photoURLs.first {
            AsyncImage(url: url) { phase in
                switch phase {
                case .success(let image): image.resizable().scaledToFill()
                default: fallback
                }
            }
        } else if let colours = listing.placeholders?.first, !colours.isEmpty {
            PhotoPlaceholder(colours: colours)
        } else {
            fallback
        }
    }

    private var fallback: some View {
        ZStack {
            t.paper
            Image(systemName: listing.propertyType == "appartement" ? "building.2" : "house")
                .font(.title2)
                .foregroundStyle(t.ink3)
        }
    }
}

/// While there's nothing in this tab.
struct EmptyListRow: View {
    @Environment(AppModel.self) private var model
    @Environment(\.tokens) private var t

    var body: some View {
        VStack(spacing: 8) {
            Image(systemName: "sparkles").font(.title2).foregroundStyle(t.ink3)
            Text(text).font(.subheadline).foregroundStyle(t.ink2).multilineTextAlignment(.center)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 40)
    }

    private var text: String {
        switch model.status {
        case .new: return "Nothing to review. New listings that pass your watches appear here."
        case .interesting: return "Swipe a listing to the right to shortlist it."
        case .visited: return "Listings you've visited appear here."
        case .rejected: return "Swipe a listing to the left to reject it. Your note helps with the next ones."
        }
    }
}

/// What went wrong with your server, and what to do.
struct ProblemRow: View {
    let text: String
    @Environment(\.tokens) private var t

    var body: some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(t.bad)
            Text(text).font(.subheadline).foregroundStyle(t.ink)
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .card(t, radius: 16)
    }
}

/// Reject with a reason: it's kept with the listing, and the server uses it to judge the next ones.
struct RejectSheet: View {
    let listing: Listing
    @Environment(AppModel.self) private var model
    @Environment(\.tokens) private var t
    @Environment(\.dismiss) private var dismiss
    @State private var note = ""
    @State private var picked: Set<String> = []

    private let reasons = ["Too expensive", "Too far", "Too small", "Noisy", "Needs work", "Dark", "No outdoor space"]

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Text(Words.title(listing) + ", " + Words.price(listing))
                        .font(.headline)
                }
                Section("Why?") {
                    FlowLayout(spacing: 8) {
                        ForEach(reasons, id: \.self) { r in
                            Button {
                                if picked.contains(r) { picked.remove(r) } else { picked.insert(r) }
                            } label: {
                                Text(r)
                                    .font(.subheadline.weight(.semibold))
                                    .padding(.horizontal, 12)
                                    .padding(.vertical, 8)
                                    .foregroundStyle(picked.contains(r) ? t.card : t.ink)
                                    .background(picked.contains(r) ? t.ink : t.ink.opacity(0.07), in: Capsule())
                            }
                            .buttonStyle(.plain)
                            .accessibilityAddTraits(picked.contains(r) ? .isSelected : [])
                        }
                    }
                    .padding(.vertical, 4)
                    TextField("A note (optional)", text: $note, axis: .vertical)
                        .lineLimit(1...4)
                }
            }
            .navigationTitle("Reject")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Reject") {
                        let words = (reasons.filter { picked.contains($0) } + [note.trimmingCharacters(in: .whitespacesAndNewlines)])
                            .filter { !$0.isEmpty }.joined(separator: ". ")
                        model.setStatus(listing, .rejected, note: words)
                        dismiss()
                    }
                    .fontWeight(.semibold)
                }
            }
        }
    }
}

/// Paste a listing's link: your server reads it and checks it against your watches.
struct AddListingSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var link = ""
    @State private var working = false
    @State private var failure: String? = nil

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("https://www.leboncoin.fr/ad/…", text: $link)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    PasteButton(payloadType: String.self) { texts in
                        if let first = texts.first { link = first.trimmingCharacters(in: .whitespacesAndNewlines) }
                    }
                } footer: {
                    Text(model.isDemo
                         ? "Adding a listing needs your Cassiopeia server. Connect it in You; the demo can't read links."
                         : "Your server reads the listing, checks it against your watches and adds it to the list.")
                }
                if let failure {
                    Section { Text(failure).foregroundStyle(.red) }
                }
            }
            .navigationTitle("Add a listing")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    if working {
                        ProgressView()
                    } else {
                        Button("Add") {
                            working = true
                            Task {
                                failure = await model.add(url: link.trimmingCharacters(in: .whitespacesAndNewlines))
                                working = false
                                if failure == nil { dismiss() }
                            }
                        }
                        .fontWeight(.semibold)
                        .disabled(model.isDemo || !link.lowercased().hasPrefix("http"))
                    }
                }
            }
        }
    }
}

/// Lays children out in rows, wrapping like words.
struct FlowLayout: Layout {
    var spacing: CGFloat = 8

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let width = proposal.width ?? 320
        var x: CGFloat = 0, y: CGFloat = 0, row: CGFloat = 0
        for s in subviews {
            let size = s.sizeThatFits(.unspecified)
            if x > 0 && x + size.width > width {
                x = 0
                y += row + spacing
                row = 0
            }
            x += size.width + spacing
            row = max(row, size.height)
        }
        return CGSize(width: width, height: y + row)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var x = bounds.minX, y = bounds.minY, row: CGFloat = 0
        for s in subviews {
            let size = s.sizeThatFits(.unspecified)
            if x > bounds.minX && x + size.width > bounds.maxX {
                x = bounds.minX
                y += row + spacing
                row = 0
            }
            s.place(at: CGPoint(x: x, y: y), proposal: ProposedViewSize(size))
            x += size.width + spacing
            row = max(row, size.height)
        }
    }
}
