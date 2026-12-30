import Foundation
import Network
#if !WHOLE_APP
@testable import Finode
#endif

/// finode's server for a test, on this Mac: it signs anyone in as asha, keeps their `books` and answers the rest
/// as a test says (`answers`: "GET /api/…" to a status and a body). What nobody gave an answer for is not found there.
final class Site: @unchecked Sendable {
    private let lock = NSLock()
    private let listener: NWListener
    private var given: [String: (Int, String)] = [:]
    private var all: [(what: String, query: String, body: String, by: String?)] = []
    private var refused = ""
    private var account = Server(Stored(mark: Mark(epoch: "one", revision: 0, today: "2026-01-01", phoneDay: "2026-01-01"), rows: []))
    private var away = false

    let address: String

    init() async throws {
        let listener = try NWListener(using: .tcp, on: .any)
        self.listener = listener
        let port: UInt16 = try await withCheckedThrowingContinuation { ready in
            listener.stateUpdateHandler = { state in
                switch state {
                case .ready:
                    listener.stateUpdateHandler = nil
                    ready.resume(returning: listener.port!.rawValue)
                case .failed(let error):
                    listener.stateUpdateHandler = nil
                    ready.resume(throwing: error)
                default: break
                }
            }
            listener.newConnectionHandler = { $0.cancel() }
            listener.start(queue: DispatchQueue(label: "site"))
        }
        address = "http://127.0.0.1:\(port)"
        listener.newConnectionHandler = { [weak self] one in
            one.start(queue: DispatchQueue(label: "site.one"))
            self?.read(one, Data())
        }
    }

    func close() { listener.cancel() }

    private func locked<Value>(_ work: () throws -> Value) rethrows -> Value {
        lock.lock()
        defer { lock.unlock() }
        return try work()
    }

    /// What it answers to "GET /api/…", with a query for only that one.
    subscript(_ what: String) -> (Int, String)? {
        get { locked { given[what] } }
        set { locked { given[what] = newValue } }
    }

    /// What the account has.
    var books: Server {
        get { locked { account } }
        set { locked { account = newValue } }
    }

    /// No network.
    var gone: Bool {
        get { locked { away } }
        set { locked { away = newValue } }
    }

    /// The sign-ins it no longer knows start with this.
    var refuse: String {
        get { locked { refused } }
        set { locked { refused = newValue } }
    }

    /// Everything it was asked, with the query.
    var asked: [String] { locked { all.map { $0.what + $0.query } } }

    /// Who asked last.
    var lastBy: String? { locked { all.last?.by } }

    /// What was last sent there.
    func sent(_ to: String) -> String { locked { all.last { $0.what == to }?.body ?? "" } }

    private func read(_ one: NWConnection, _ so: Data) {
        one.receive(minimumIncompleteLength: 1, maximumLength: 1 << 20) { [weak self] some, _, ended, error in
            guard let self else { return one.cancel() }
            let data = so + (some ?? Data())
            if let answer = self.answered(data) {
                one.send(content: answer, completion: .contentProcessed { _ in one.cancel() })
            } else if ended || error != nil {
                one.cancel()
            } else {
                self.read(one, data)
            }
        }
    }

    /// The answer, once all of it was asked.
    private func answered(_ data: Data) -> Data? {
        guard let end = data.range(of: Data("\r\n\r\n".utf8)) else { return nil }
        let head = String(decoding: data[..<end.lowerBound], as: UTF8.self).components(separatedBy: "\r\n")
        let length = said("content-length", in: head).flatMap { Int($0) } ?? 0
        let body = data[end.upperBound...]
        guard body.count >= length else { return nil }
        let asked = head[0].split(separator: " ").map(String.init)
        let parts = URLComponents(string: asked[1])!
        if gone { return Data() } // closed without a word, as a network that drops
        let (status, text) = answer("\(asked[0]) \(parts.path)", parts, String(decoding: body, as: UTF8.self), by: said("authorization", in: head))
        let written = Data(text.utf8)
        return Data("HTTP/1.1 \(status) x\r\nContent-Type: application/json\r\nContent-Length: \(written.count)\r\nConnection: close\r\n\r\n".utf8) + written
    }

    private func said(_ name: String, in head: [String]) -> String? {
        head.first { $0.lowercased().hasPrefix(name + ":") }.map { $0.dropFirst(name.count + 1).trimmingCharacters(in: .whitespaces) }
    }

    private func answer(_ what: String, _ url: URLComponents, _ body: String, by: String?) -> (Int, String) {
        locked {
            // Swift hands a query over in any order.
            let query = url.query.map { "?" + $0.split(separator: "&").sorted().joined(separator: "&") } ?? ""
            all.append((what, query, body, by))
            if !refused.isEmpty, let by, by.hasPrefix("Bearer " + refused) { return (401, "{}") }
            return given[what + query] ?? given[what] ?? usual(what, url, body)
        }
    }

    private func usual(_ what: String, _ url: URLComponents, _ body: String) -> (Int, String) {
        func query(_ name: String) -> String? { url.queryItems?.first { $0.name == name }?.value }
        func json<One: Encodable>(_ one: One) -> String { String(decoding: try! Api.encoder.encode(one), as: UTF8.self) }
        switch what {
        case "POST /api/auth/token", "POST /api/auth/token/code", "POST /api/auth/token/sign-up/confirm", "POST /api/auth/token/refresh":
            return (200, Site.pair())
        case "GET /api/auth/session": return (200, #"{"email": "asha@example.com", "today": "\#(Day(local: Date()).iso)"}"#)
        case "GET /api/auth/two-step": return (200, #"{"on": false}"#)
        case "GET /api/auth/options": return (200, #"{"signup_enabled": true, "signup_open": true, "reset_enabled": true, "test_notice": false}"#)
        case "GET /api/sync":
            guard let page = try? account.answer(query("epoch"), query("after").flatMap(Int.init) ?? 0) else { return (500, "{}") }
            return (200, Site.text(page))
        case "POST /api/sync":
            guard let change = try? Api.decoder.decode(SyncSend.self, from: Data(body.utf8)), let made = try? account.take(change) else { return (422, "{}") }
            return (200, json(made))
        case "POST /api/restore":
            guard let from = body.range(of: "filename="), let start = body.range(of: "\r\n\r\n", range: from.upperBound..<body.endIndex),
                  let end = body.range(of: "\r\n--", range: start.upperBound..<body.endIndex) else { return (422, "{}") }
            account = Site.opened(String(body[start.upperBound..<end.lowerBound]))
            return (200, Site.restored())
        case "POST /api/auth/token/sign-out", "POST /api/auth/sign-out-others": return (204, "")
        default: return (404, #"{"detail": "Not found: \#(what)"}"#)
        }
    }

    /// A page of the feed as the server writes it.
    private static func text(_ page: SyncPage) -> String {
        var rows: [String: [Any]] = [:], deleted: [String: [String]] = [:]
        for row in page.rows { rows[row.table, default: []].append(Server.values(row)) }
        for key in page.deleted { deleted[key.table, default: []].append(key.key) }
        var whole: [String: Any] = ["epoch": page.epoch, "revision": page.revision, "reset": page.reset, "more": page.more,
                                    "today": Day(local: Date()).iso, "rows": rows, "deleted": deleted]
        if let totals = page.totals { whole["totals"] = ["accounts": totals.accounts, "envelopes": totals.envelopes] }
        return String(decoding: try! JSONSerialization.data(withJSONObject: whole), as: UTF8.self)
    }

    /// The books in a backup file.
    private static func opened(_ file: String) -> Server {
        let shelf = MemoryShelf(), done = DispatchSemaphore(value: 0)
        Task.detached {
            let copy = Copy(shelf: shelf, fetch: { _, _ in throw CancellationError() }, send: { _ in throw CancellationError() })
            _ = try? await copy.restore(Data(file.utf8))
            done.signal()
        }
        done.wait()
        return Server(shelf.stored!)
    }

    /// What it says of a backup it opened, or would not.
    static func restored(_ error: String? = nil) -> String {
        #"{"errors": [\#(error.map { "\"\($0)\"" } ?? "")], "accounts": 0, "categories": 0, "contacts": 0, "transactions": 0, "recurring_left_out": 0, "tags": 0}"#
    }

    static func pair(_ who: String = "asha", access: String = "a") -> String {
        let claims = Data(#"{"sub": "\#(who)"}"#.utf8).base64EncodedString().replacingOccurrences(of: "=", with: "")
        return #"{"access_token": "\#(access).\#(claims).c", "refresh_token": "r", "expires_in": 3600}"#
    }
}
