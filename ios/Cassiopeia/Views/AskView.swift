import CassiopeiaKit
import SwiftUI

/// Ask about your listings. Answers link to the listings they mention.
struct AskTab: View {
    @Environment(AppModel.self) private var model
    @Environment(\.tokens) private var t
    @State private var question = ""
    @State private var path: [String] = []
    @FocusState private var focused: Bool

    var body: some View {
        NavigationStack(path: $path) {
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: 18) {
                        if model.turns.isEmpty { intro }
                        ForEach(model.turns) { turn in
                            TurnView(turn: turn) { id in path.append(id) }
                                .id(turn.id)
                        }
                        if model.asking {
                            HStack(spacing: 8) {
                                ProgressView()
                                Text(model.isDemo ? "Reading the listings…" : "Claude is reading your listings…")
                                    .font(.subheadline).foregroundStyle(t.ink2)
                            }
                            .id("thinking")
                        }
                    }
                    .padding(.horizontal, 16)
                    .padding(.vertical, 12)
                }
                .scrollDismissesKeyboard(.interactively)
                .onChange(of: model.turns.count) { _, _ in
                    guard let last = model.turns.last?.id else { return }
                    withAnimation { proxy.scrollTo(last, anchor: .top) }
                }
            }
            .background(t.paper)
            .safeAreaInset(edge: .bottom) { composer }
            .navigationTitle("Ask")
            .toolbar {
                if !model.turns.isEmpty {
                    ToolbarItem(placement: .topBarTrailing) {
                        Button("Clear") { model.clearAsk() }
                    }
                }
            }
            .navigationDestination(for: String.self) { id in
                ListingDetailView(id: id)
            }
        }
    }

    private var intro: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(model.isDemo
                 ? "Ask about the listings Cassiopeia has seen. In the demo, try one of these:"
                 : "Ask about the listings Cassiopeia has seen. Claude answers from them and links each one.")
                .font(.subheadline)
                .foregroundStyle(t.ink2)
            ForEach(DemoData.suggestions, id: \.self) { s in
                Button {
                    send(s)
                } label: {
                    HStack {
                        Text(Words.tidy(s)).font(.body.weight(.medium)).foregroundStyle(t.ink).multilineTextAlignment(.leading)
                        Spacer(minLength: 8)
                        Image(systemName: "arrow.up.circle").foregroundStyle(t.ink3)
                    }
                    .padding(14)
                    .card(t, radius: 16)
                }
                .buttonStyle(.plain)
            }
        }
    }

    private var composer: some View {
        HStack(spacing: 10) {
            TextField("Ask about your listings", text: $question, axis: .vertical)
                .lineLimit(1...4)
                .focused($focused)
                .submitLabel(.send)
                .onSubmit { send(question) }
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
                .glassCapsule()
                .accessibilityIdentifier("ask-field")
            Button {
                send(question)
            } label: {
                Image(systemName: "arrow.up")
                    .font(.headline)
                    .foregroundStyle(t.card)
                    .frame(width: 44, height: 44)
                    .background(t.ink, in: Circle())
            }
            .disabled(question.trimmingCharacters(in: .whitespaces).isEmpty || model.asking)
            .opacity(question.trimmingCharacters(in: .whitespaces).isEmpty ? 0.4 : 1)
            .accessibilityLabel("Send")
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 8)
    }

    private func send(_ text: String) {
        let q = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !q.isEmpty else { return }
        question = ""
        focused = false
        Task { await model.ask(q) }
    }
}

/// A question and its answer. Listings named in the answer are links.
struct TurnView: View {
    let turn: AskTurn
    let open: (String) -> Void
    @Environment(\.tokens) private var t

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Spacer(minLength: 50)
                Text(Words.tidy(turn.question))
                    .font(.body)
                    .foregroundStyle(t.card)
                    .padding(.horizontal, 14)
                    .padding(.vertical, 10)
                    .background(t.ink, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
            }
            if let failure = turn.failure {
                Text(failure).font(.subheadline).foregroundStyle(t.bad)
            }
            if let reply = turn.reply {
                answer(reply)
                    .padding(14)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .card(t, radius: 18)
                    .environment(\.openURL, OpenURLAction { url in
                        if url.scheme == "cassiopeia-listing" {
                            open(url.host ?? url.path.replacingOccurrences(of: "/", with: ""))
                            return .handled
                        }
                        return .systemAction
                    })
            }
        }
    }

    private func answer(_ reply: AskReply) -> some View {
        let byID = Dictionary(reply.items.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        let text = AnswerText(reply.answer, known: Set(byID.keys))
        return VStack(alignment: .leading, spacing: 10) {
            ForEach(Array(text.blocks.enumerated()), id: \.offset) { _, block in
                switch block {
                case .paragraph(let runs):
                    Text(attributed(runs, byID)).fixedSize(horizontal: false, vertical: true)
                case .bullets(let items):
                    VStack(alignment: .leading, spacing: 6) {
                        ForEach(Array(items.enumerated()), id: \.offset) { _, runs in
                            HStack(alignment: .firstTextBaseline, spacing: 8) {
                                Text("•").foregroundStyle(t.ink3)
                                Text(attributed(runs, byID)).fixedSize(horizontal: false, vertical: true)
                            }
                        }
                    }
                }
            }
        }
        .font(.body)
        .foregroundStyle(t.ink)
    }

    /// Plain text, bold, and listings as links (cassiopeia-listing://<id>), labelled "Flat 62 m²".
    private func attributed(_ runs: [AnswerText.Run], _ byID: [String: Listing]) -> AttributedString {
        var out = AttributedString()
        for run in runs {
            switch run {
            case .text(let s):
                out += AttributedString(s)
            case .bold(let s):
                var a = AttributedString(s)
                a.font = .body.bold()
                out += a
            case .cite(let id):
                var a = AttributedString(label(byID[id], id))
                a.font = .body.weight(.semibold)
                a.underlineStyle = Text.LineStyle.single
                a.foregroundColor = t.tint
                var parts = URLComponents()
                parts.scheme = "cassiopeia-listing"
                parts.host = id
                a.link = parts.url
                out += a
            }
        }
        return out
    }

    private func label(_ l: Listing?, _ id: String) -> String {
        guard let l else { return id }
        var s = Words.capitalized(Words.kind(l.propertyType))
        if let m2 = l.surfaceM2 { s += " \(Words.number(m2))\u{00A0}m²" }
        if let c = l.city { s += " in \(c)" }
        return s
    }
}
