import CassiopeiaKit
import Foundation
import Observation
import SwiftUI

enum AppTab: Hashable {
    case listings, watches, you, ask
}

/// Your settings, saved on the phone. The access code is kept in the Keychain, not here.
struct AppSettings: Codable, Equatable {
    enum Source: String, Codable, CaseIterable, Identifiable {
        case demo, server
        var id: String { rawValue }
    }

    var source: Source = .demo
    var serverAddress = ""
    var appearance: Appearance = .automatic
    var palette: Palette = .verdigris
}

/// The best listing waiting on a watch, and how many are to review.
struct SkyInfo: Equatable {
    var best: Listing?
    var toReview: Int
}

/// A question to Ask and its answer.
struct AskTurn: Identifiable {
    let id = UUID()
    var question: String
    var reply: AskReply? = nil
    var failure: String? = nil
}

/// A short message at the bottom, sometimes with Undo.
struct Toast: Identifiable {
    let id = UUID()
    var text: String
    var undo: (() -> Void)? = nil
}

/// The app's state: settings, the watches and listings (from the demo or your server), what you decided, and Ask.
@MainActor
@Observable
final class AppModel {
    var settings: AppSettings
    private(set) var accessCode: String

    var tab: AppTab = .listings
    var watchID: String? = nil
    var status: ListingStatus = .new
    var sort: ListOrder = .score
    var weaker = false

    private(set) var watches: [Watch] = []
    private(set) var items: [Listing] = []
    private(set) var counts = Counts()
    private(set) var sky: [String: SkyInfo] = [:]
    private(set) var loading = false
    var problem: String? = nil
    private(set) var turns: [AskTurn] = []
    private(set) var asking = false
    private(set) var opened: Set<String>

    var showOpening: Bool
    var rejecting: Listing? = nil
    var adding = false
    var toast: Toast? = nil

    /// UI tests: the demo, nothing saved, no opening unless asked (-Opening), and -OpeningHold keeps it until a tap.
    let testing = ProcessInfo.processInfo.arguments.contains("-UITesting")
    let holdOpening = ProcessInfo.processInfo.arguments.contains("-OpeningHold")
    let lastVisit: Date

    @ObservationIgnored private var demo: DemoData?
    @ObservationIgnored private var demoListings: [Listing] = []
    @ObservationIgnored private var incomingAdded = false
    @ObservationIgnored private var details: [String: Listing] = [:]
    @ObservationIgnored private let defaults = UserDefaults.standard

    private static let settingsKey = "cassiopeia.settings"
    private static let demoKey = "cassiopeia.demo.decisions"
    private static let openedKey = "cassiopeia.opened"
    private static let visitKey = "cassiopeia.lastVisit"

    init() {
        let d = UserDefaults.standard
        let args = ProcessInfo.processInfo.arguments
        if args.contains("-UITesting") {
            var s = AppSettings()
            s.appearance = args.contains("-Dark") ? .dark : .light
            s.palette = Palette(rawValue: d.string(forKey: "Palette") ?? "") ?? .verdigris
            settings = s
            accessCode = ""
            opened = []
            showOpening = args.contains("-Opening")
            lastVisit = Date().addingTimeInterval(-6 * 3600)
        } else {
            if let data = d.data(forKey: AppModel.settingsKey), let s = try? JSONDecoder().decode(AppSettings.self, from: data) {
                settings = s
            } else {
                settings = AppSettings()
            }
            accessCode = Keychain.get("server-code")
            opened = Set(d.stringArray(forKey: AppModel.openedKey) ?? [])
            showOpening = true
            let last = d.double(forKey: AppModel.visitKey)
            lastVisit = last > 0 ? Date(timeIntervalSince1970: last) : Date().addingTimeInterval(-24 * 3600)
        }
    }

    var tokens: Tokens { settings.palette.tokens }
    var isDemo: Bool { settings.source == .demo }

    func saveSettings() {
        guard !testing, let data = try? JSONEncoder().encode(settings) else { return }
        defaults.set(data, forKey: AppModel.settingsKey)
    }

    func noteVisit() {
        guard !testing else { return }
        defaults.set(Date().timeIntervalSince1970, forKey: AppModel.visitKey)
    }

    private var client: ServerClient? {
        guard settings.source == .server, let url = ServerClient.url(from: settings.serverAddress) else { return nil }
        return ServerClient(base: url, token: accessCode)
    }

    func watch(_ id: String?) -> Watch? {
        guard let id else { return nil }
        return watches.first { $0.id == id }
    }

    /// New since your last visit and not opened yet.
    func isNew(_ l: Listing) -> Bool {
        guard l.status == .new, l.seen != true, !opened.contains(l.id), let first = l.firstSeenDate() else { return false }
        return isDemo ? first > Date().addingTimeInterval(-24 * 3600) : first > lastVisit
    }

    // MARK: - Loading

    func start() async {
        await reloadAll()
    }

    func reloadAll() async {
        if isDemo {
            loadDemo()
            refreshDemo()
            return
        }
        guard let client else {
            problem = "Add your server's address in You, or switch back to the demo."
            watches = []
            items = []
            return
        }
        loading = true
        defer { loading = false }
        do {
            watches = try await client.watches()
            problem = nil
        } catch {
            problem = error.localizedDescription
            return
        }
        await reloadList()
        await reloadSky()
    }

    /// The list for the current watch, tab, order and filter.
    func reloadList() async {
        if isDemo {
            refreshDemo()
            return
        }
        guard let client else { return }
        do {
            let page = try await client.listings(watch: watchID, statuses: [status], weaker: weaker, sort: sort)
            items = page.items
            counts = page.counts ?? Counts()
            for l in page.items where details[l.id] == nil { details[l.id] = l }
            problem = nil
        } catch {
            problem = error.localizedDescription
        }
    }

    /// For each watch, the best listing waiting and how many are to review.
    func reloadSky() async {
        guard let client, !isDemo else { return }
        var out: [String: SkyInfo] = [:]
        let keys: [String?] = [nil] + watches.map { Optional($0.id) }
        for key in keys {
            if let page = try? await client.listings(watch: key, statuses: [.new, .interesting], weaker: false, sort: .score, limit: 1) {
                out[key ?? ""] = SkyInfo(best: page.items.first, toReview: page.counts?.count(ListingStatus.new) ?? 0)
            }
        }
        sky = out
    }

    /// Pull to refresh. In the demo, a new flat arrives the first time.
    func refresh() async {
        if isDemo, !incomingAdded, var incoming = demo?.incoming {
            incoming.minutesAgo = 0
            demoListings.insert(incoming, at: 0)
            incomingAdded = true
            refreshDemo()
            toast = Toast(text: "New: \(Words.title(incoming)), \(Words.price(incoming))")
            return
        }
        await reloadAll()
    }

    func select(watch id: String?) {
        guard watchID != id else { return }
        watchID = id
        weaker = false
        Task { await reloadList() }
    }

    func select(status s: ListingStatus) {
        guard status != s else { return }
        status = s
        weaker = false
        Task { await reloadList() }
    }

    func select(sort s: ListOrder) {
        sort = s
        Task { await reloadList() }
    }

    func showWeaker() {
        weaker = true
        Task { await reloadList() }
    }

    /// How many unlikely matches the list hides.
    var hiddenWeaker: Int {
        weaker ? 0 : counts.count(Verdict.unlikely)
    }

    // MARK: - Demo

    private func loadDemo() {
        if demo == nil {
            do {
                demo = try DemoData.load()
            } catch {
                problem = "The demo listings couldn't be read."
                return
            }
        }
        guard let demo else { return }
        problem = nil
        watches = demo.watches
        let decisions = testing ? [:] : (defaults.dictionary(forKey: AppModel.demoKey) as? [String: [String]] ?? [:])
        demoListings = demo.listings.map { l in
            var l = l
            if let d = decisions[l.id], d.count == 2, let s = ListingStatus(rawValue: d[0]) {
                l.status = s
                l.statusNote = d[1]
            }
            return l
        }
        if incomingAdded {
            var incoming = demo.incoming
            incoming.minutesAgo = 0
            demoListings.insert(incoming, at: 0)
        }
    }

    private func refreshDemo() {
        items = Library.listings(demoListings, watch: watchID, status: status, sort: sort, weaker: weaker)
        counts = Library.counts(demoListings, watch: watchID, status: status, weaker: weaker)
        var out: [String: SkyInfo] = [:]
        let keys: [String?] = [nil] + watches.map { Optional($0.id) }
        for key in keys {
            out[key ?? ""] = SkyInfo(best: Library.best(demoListings, watch: key), toReview: Library.toReview(demoListings, watch: key))
        }
        sky = out
    }

    private func saveDemoDecisions() {
        guard !testing, let demo else { return }
        var out: [String: [String]] = [:]
        for l in demoListings {
            if let original = demo.listings.first(where: { $0.id == l.id }),
               original.status != l.status || (original.statusNote ?? "") != (l.statusNote ?? "") {
                out[l.id] = [l.status.rawValue, l.statusNote ?? ""]
            }
        }
        defaults.set(out, forKey: AppModel.demoKey)
    }

    func resetDemo() {
        defaults.removeObject(forKey: AppModel.demoKey)
        defaults.removeObject(forKey: AppModel.openedKey)
        opened = []
        incomingAdded = false
        demo = nil
        turns = []
        Task { await reloadAll() }
        toast = Toast(text: "The demo is back to its start.")
    }

    // MARK: - One listing

    /// Everything about a listing: from memory in the demo, from your server otherwise.
    func detail(_ id: String) async -> Listing? {
        if isDemo { return demoListings.first { $0.id == id } }
        if let full = details[id], full.description != nil { return full }
        guard let client else { return details[id] }
        do {
            let full = try await client.listing(id)
            details[id] = full
            return full
        } catch {
            problem = error.localizedDescription
            return details[id]
        }
    }

    func cached(_ id: String) -> Listing? {
        if isDemo { return demoListings.first { $0.id == id } }
        return details[id] ?? items.first { $0.id == id }
    }

    func markOpened(_ id: String) {
        guard !opened.contains(id) else { return }
        opened.insert(id)
        if !testing { defaults.set(Array(opened), forKey: AppModel.openedKey) }
    }

    /// Shortlist, reject, visit or bring back a listing. Undo is offered.
    func setStatus(_ l: Listing, _ s: ListingStatus, note: String = "", offerUndo: Bool = true) {
        let before = (status: l.status, note: l.statusNote ?? "")
        apply(l.id, s, note.isEmpty ? (l.statusNote ?? "") : note)
        if offerUndo {
            let words: String
            switch s {
            case .interesting: words = "Shortlisted."
            case .rejected: words = "Rejected."
            case .visited: words = "Marked as visited."
            case .new: words = "Back to review."
            }
            toast = Toast(text: words) { [weak self] in
                guard let self else { return }
                self.setStatus(l, before.status, note: before.note, offerUndo: false)
            }
        }
        guard let client, !isDemo else { return }
        Task {
            do {
                try await client.setStatus(l.id, s, note: note)
            } catch {
                apply(l.id, before.status, before.note)
                problem = error.localizedDescription
            }
            await reloadList()
            await reloadSky()
        }
    }

    private func apply(_ id: String, _ s: ListingStatus, _ note: String) {
        if isDemo {
            if let i = demoListings.firstIndex(where: { $0.id == id }) {
                demoListings[i].status = s
                demoListings[i].statusNote = note
            }
            saveDemoDecisions()
            refreshDemo()
        } else {
            if var d = details[id] {
                d.status = s
                d.statusNote = note
                details[id] = d
            }
            if let i = items.firstIndex(where: { $0.id == id }) {
                if s == status {
                    items[i].status = s
                } else {
                    items.remove(at: i)
                }
            }
        }
    }

    // MARK: - Ask

    func ask(_ question: String) async {
        let q = question.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !q.isEmpty, !asking else { return }
        turns.append(AskTurn(question: q))
        let index = turns.count - 1
        asking = true
        defer { asking = false }
        let id = turns[index].id
        func record(_ reply: AskReply?, _ failure: String?) {
            guard let i = turns.firstIndex(where: { $0.id == id }) else { return }
            turns[i].reply = reply
            turns[i].failure = failure
        }
        if isDemo {
            try? await Task.sleep(for: .seconds(testing ? 0.2 : 0.9))
            if let demo { record(demo.answer(q, listings: demoListings), nil) }
            return
        }
        guard let client else {
            record(nil, "Connect your server in You to ask about your listings.")
            return
        }
        do {
            let reply = try await client.ask(q)
            for l in reply.items where details[l.id] == nil { details[l.id] = l }
            record(reply, nil)
        } catch {
            record(nil, error.localizedDescription)
        }
    }

    func clearAsk() {
        turns = []
    }

    // MARK: - Your server

    /// Saves the address and code, then checks them with your server. Returns what went wrong, if anything.
    func connect(address: String, code: String) async -> String? {
        guard let url = ServerClient.url(from: address) else { return "Type your server's address, like 192.168.1.20:8080." }
        let trial = ServerClient(base: url, token: code)
        do {
            _ = try await trial.watches()
        } catch {
            return error.localizedDescription
        }
        accessCode = code
        if !testing { Keychain.set(code, for: "server-code") }
        settings.serverAddress = address
        settings.source = .server
        saveSettings()
        details = [:]
        watchID = nil
        await reloadAll()
        return nil
    }

    func useDemo() {
        settings.source = .demo
        saveSettings()
        watchID = nil
        Task { await reloadAll() }
    }

    /// Adds a listing by its link (your server reads it and checks it against your watches).
    func add(url: String) async -> String? {
        guard let client else { return "Adding a listing needs your server. Connect it in You." }
        do {
            let item = try await client.add(url: url)
            details[item.id] = item
            await reloadList()
            await reloadSky()
            toast = Toast(text: "Added: \(Words.title(item)).")
            return nil
        } catch {
            return error.localizedDescription
        }
    }
}
