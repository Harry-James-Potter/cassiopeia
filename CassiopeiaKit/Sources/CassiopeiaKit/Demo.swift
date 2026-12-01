import Foundation

/// The sample watches and listings around Nantes that the app shows until it's connected to your server.
/// They come from the prototype and are in the server's own format (tools/make_demo_data.py writes demo.json).
public struct DemoData: Codable {
    public var watches: [Watch]
    public var listings: [Listing]
    /// The listing that arrives when you pull to refresh in the demo.
    public var incoming: Listing
    /// Answers to the suggested questions, with [listing-id] marks.
    public var canned: [String: String]
    public var profile: String

    public static func load() throws -> DemoData {
        guard let url = Bundle.module.url(forResource: "demo", withExtension: "json") else {
            throw CocoaError(.fileNoSuchFile)
        }
        return try Coding.decoder.decode(DemoData.self, from: Data(contentsOf: url))
    }

    /// The questions Ask suggests, in a fixed order.
    public static let suggestions = [
        "Which one should I visit first?",
        "Compare my shortlist",
        "Which flats have a balcony under 1 050 €?",
        "What should I check about the Saint-Sébastien garage?"
    ]

    /// Ask without a server: a prepared answer for a suggested question, otherwise a short honest reply.
    public func answer(_ question: String, listings: [Listing]) -> AskReply {
        let key = canned.keys.first { $0.caseInsensitiveCompare(question.trimmingCharacters(in: .whitespacesAndNewlines)) == .orderedSame }
        if let key, let text = canned[key] {
            let ids = AnswerText(text, known: Set(listings.map(\.id))).citations
            return AskReply(answer: text, items: ids.compactMap { id in listings.first { $0.id == id } })
        }
        let best = Library.best(listings, watch: nil)
        var text = "In the demo, Ask only knows the suggested questions. Connect your Cassiopeia server in You to ask anything about your listings."
        if let best { text += "\n\nYour best match waiting right now is [\(best.id)]." }
        return AskReply(answer: text, items: best.map { [$0] } ?? [])
    }
}
