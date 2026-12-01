import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

/// Why a call to your server failed, in words the app can show.
public enum ServerError: Error, Equatable, LocalizedError {
    /// The access code is missing or wrong (401).
    case locked(String)
    /// The server answered with an error.
    case server(String)
    /// The server couldn't be reached.
    case unreachable(String)
    /// The answer wasn't what the app expected.
    case unreadable

    public var errorDescription: String? {
        switch self {
        case .locked(let m): return m.isEmpty ? "Your server asks for its access code. Check it in You." : m
        case .server(let m): return m
        case .unreachable(let m): return m
        case .unreadable: return "Your server's answer couldn't be read. Is it running Cassiopeia 0.5 or later?"
        }
    }
}

/// The server's error answers: {"error": "..."}.
private struct ServerFailure: Decodable {
    var error: String?
}

/// Your Cassiopeia server's API (cassiopeia/web.py). Every call carries the access code as a bearer token.
public final class ServerClient {
    public let base: URL
    private let token: String
    private let session: URLSession

    public init(base: URL, token: String, session: URLSession = .shared) {
        self.base = base
        self.token = token
        self.session = session
    }

    /// Reads "nas.local:8080", "192.168.1.20:8080" or "https://cassiopeia.example.fr" into a base URL.
    public static func url(from text: String) -> URL? {
        var t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty else { return nil }
        if !t.lowercased().hasPrefix("http://") && !t.lowercased().hasPrefix("https://") { t = "http://" + t }
        while t.hasSuffix("/") { t.removeLast() }
        guard let url = URL(string: t), let host = url.host, !host.isEmpty else { return nil }
        return url
    }

    public func health() async throws -> Bool {
        struct Health: Decodable { var ok: Bool? }
        let h: Health = try await call("GET", "/api/health")
        return h.ok ?? true
    }

    public func watches() async throws -> [Watch] {
        let page: WatchesPage = try await call("GET", "/api/watches")
        return page.watches
    }

    /// GET /api/listings with the same filters as the web app.
    public func listings(watch: String?, statuses: [ListingStatus], weaker: Bool, sort: SortOrder, limit: Int = 100,
                         query: String? = nil) async throws -> ListingsPage {
        var items = [
            URLQueryItem(name: "status", value: statuses.map(\.rawValue).joined(separator: ",")),
            URLQueryItem(name: "verdict", value: weaker ? "strong,possible,unknown,unlikely" : "strong,possible,unknown"),
            URLQueryItem(name: "sort", value: sort.rawValue),
            URLQueryItem(name: "limit", value: String(limit))
        ]
        if let watch { items.append(URLQueryItem(name: "watch", value: watch)) }
        if let query, !query.isEmpty { items.append(URLQueryItem(name: "q", value: query)) }
        return try await call("GET", "/api/listings", query: items)
    }

    public func listing(_ id: String) async throws -> Listing {
        try await call("GET", "/api/listings/" + Self.pathEscaped(id))
    }

    public func setStatus(_ id: String, _ status: ListingStatus, note: String = "") async throws {
        struct Reply: Decodable { var ok: Bool? }
        let _: Reply = try await call("POST", "/api/listings/" + Self.pathEscaped(id) + "/status",
                                      body: ["status": status.rawValue, "note": note])
    }

    public func ask(_ question: String) async throws -> AskReply {
        try await call("POST", "/api/ask", body: ["question": question])
    }

    /// Adds a listing by its link (and, for a page the server can't read, its text).
    public func add(url: String, text: String = "") async throws -> Listing {
        let reply: AddReply = try await call("POST", "/api/add", body: ["url": url, "text": text])
        return reply.item
    }

    // MARK: - Plumbing

    static func pathEscaped(_ s: String) -> String {
        s.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed.subtracting(CharacterSet(charactersIn: "/"))) ?? s
    }

    func request(_ method: String, _ path: String, query: [URLQueryItem] = [], body: [String: String]? = nil) throws -> URLRequest {
        var root = base.absoluteString
        while root.hasSuffix("/") { root.removeLast() }
        guard var parts = URLComponents(string: root + path) else {
            throw ServerError.unreachable("That server address doesn't look right.")
        }
        if !query.isEmpty { parts.queryItems = query }
        guard let url = parts.url else { throw ServerError.unreachable("That server address doesn't look right.") }
        var req = URLRequest(url: url, timeoutInterval: method == "POST" && path == "/api/ask" ? 120 : 30)
        req.httpMethod = method
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        req.setValue("Bearer " + token, forHTTPHeaderField: "Authorization")
        if let body {
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.httpBody = try JSONSerialization.data(withJSONObject: body)
        }
        return req
    }

    func call<T: Decodable>(_ method: String, _ path: String, query: [URLQueryItem] = [], body: [String: String]? = nil) async throws -> T {
        let req = try request(method, path, query: query, body: body)
        let (data, response) = try await send(req)
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
        let message = (try? JSONDecoder().decode(ServerFailure.self, from: data))?.error ?? ""
        if code == 401 { throw ServerError.locked(message) }
        guard (200..<300).contains(code) else {
            throw ServerError.server(message.isEmpty ? "Your server answered \(code)." : message)
        }
        do {
            return try Coding.decoder.decode(T.self, from: data)
        } catch {
            throw ServerError.unreadable
        }
    }

    /// URLSession's data task, wrapped for async (works the same on Linux).
    func send(_ req: URLRequest) async throws -> (Data, URLResponse) {
        try await withCheckedThrowingContinuation { (cont: CheckedContinuation<(Data, URLResponse), Error>) in
            let task = session.dataTask(with: req) { data, response, error in
                if let error {
                    cont.resume(throwing: ServerError.unreachable(ServerClient.describe(error)))
                } else if let data, let response {
                    cont.resume(returning: (data, response))
                } else {
                    cont.resume(throwing: ServerError.unreadable)
                }
            }
            task.resume()
        }
    }

    static func describe(_ error: Error) -> String {
        let ns = error as NSError
        // URLError codes, by number so they read the same on Linux.
        switch ns.code {
        case -1001: return "Your server took too long to answer."
        case -1003, -1004, -1006:
            return "Your server can't be reached. Check its address, and that your phone is on the same network."
        case -1009: return "Your phone is offline."
        case -1022:
            return "iOS needs https for a server on the internet. Use https, or the server's address on your home network."
        default: return ns.localizedDescription
        }
    }
}
