import Foundation

/// A refusal in the server's own words ({"detail": ...}), or a plain network failure (`offline`).
struct ApiError: LocalizedError {
    let message: String
    var status = 0
    var code: String? = nil
    var offline = false
    /// What a sign-in's second step goes on with (`code-needed`).
    var pending: String? = nil
    /// Where a newer version of the app is (`app-too-old`).
    var update: URL? = nil
    var errorDescription: String? { message }
}

/// The app's version and build, as the store and a person asking for help name them.
var appVersion: String {
    let info = Bundle.main.infoDictionary
    return "\(info?["CFBundleShortVersionString"] as? String ?? "") (\(info?["CFBundleVersion"] as? String ?? ""))"
}

/// The JSON API under /api, signed in with the bearer token from /api/auth/token and renewed with the refresh token
/// when the server answers 401 (Supabase rotates it: the new one is kept). One renewal at a time. The books are kept on
/// the phone (`books`) and the pages and forms worked out from them; Home, which the server still answers, is kept in `cache`
/// and read from there while there is no network. What the person does is done to the books on the phone and sent from there
/// (`changes` shows what waits).
actor Api {
    private let base: URL
    private let tokens = TokenStore()
    private let session: URLSession
    private var renewing: Task<TokenPair?, Error>?
    /// Told whenever sync is turned on or off, or the sign-in runs out.
    private let onSession: @Sendable (Bool) -> Void
    /// A sign-in that waits for the person to pick which books to keep.
    private var joining: (join: Joining, pair: TokenPair)?
    /// A sign-in whose password was right and which waits for the code of the person's authenticator app.
    private var half: (pending: String, password: String)?
    private let cache = ViewCache()
    /// The person's books on this phone, brought up to date from the server's change feed.
    private lazy var books = Copy(
        shelf: SqliteShelf(file: booksFile ?? offlineFolder("books", backedUp: true).appendingPathComponent("books.db")), told: { [changes] in changes.show($0) },
        fetch: { [weak self] epoch, after in
            guard let self else { throw CancellationError() }
            return try await self.changes(epoch, after)
        },
        send: { [weak self] change in
            guard let self else { throw CancellationError() }
            return try await self.deliver(change)
        })
    nonisolated let changes: Changes
    private let booksFile: URL?

    /// `booksFile`: where the books are, when not in the app's own place (a test's are its own, and so is its `network`).
    init(base: URL, changes: Changes, booksFile: URL? = nil, network: URLSessionConfiguration = .ephemeral, onSession: @escaping @Sendable (Bool) -> Void) {
        self.base = base
        session = URLSession(configuration: network)
        self.changes = changes
        self.booksFile = booksFile
        self.onSession = onSession
    }

    nonisolated var hasSession: Bool { TokenStore().load() != nil }


    static let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.keyDecodingStrategy = .convertFromSnakeCase
        return d
    }()

    static let encoder: JSONEncoder = {
        let e = JSONEncoder()
        e.keyEncodingStrategy = .convertToSnakeCase
        return e
    }()

    private func url(_ path: String, _ query: [String: String?] = [:]) -> URL {
        var components = URLComponents(url: base.appendingPathComponent(path), resolvingAgainstBaseURL: false)!
        // appendingPathComponent drops a trailing slash; the API's collections keep theirs (/api/profile/).
        if path.hasSuffix("/") && !components.path.hasSuffix("/") { components.path += "/" }
        let items = query.compactMap { key, value in value.map { URLQueryItem(name: key, value: $0) } }
        if !items.isEmpty { components.queryItems = items }
        return components.url!
    }

    private func request(_ url: URL, method: String = "GET", body: Data? = nil, bearer: String? = nil,
                         contentType: String = "application/json", wait: TimeInterval = 30) -> URLRequest {
        var r = URLRequest(url: url, timeoutInterval: wait)
        r.httpMethod = method
        r.setValue("application/json", forHTTPHeaderField: "Accept")
        // Which app and version asks, for the server's log.
        r.setValue("ios/\(appVersion)", forHTTPHeaderField: "X-Finode-Client")
        if let body {
            r.httpBody = body
            r.setValue(contentType, forHTTPHeaderField: "Content-Type")
        }
        if let bearer { r.setValue("Bearer \(bearer)", forHTTPHeaderField: "Authorization") }
        return r
    }

    private func send(_ r: URLRequest) async throws -> (Data, Int) {
        do {
            let (data, response) = try await session.data(for: r)
            return (data, (response as? HTTPURLResponse)?.statusCode ?? 0)
        } catch {
            throw ApiError(message: "Can't reach finode. Check your connection and try again.", offline: true)
        }
    }

    /// The server's message: {"detail": "..."}, {"detail": {"message", "code"}} or a 422 list of field errors.
    private func refusal(_ data: Data, _ status: Int) -> ApiError {
        let detail = (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["detail"]
        if let text = detail as? String { return ApiError(message: text, status: status) }
        if let object = detail as? [String: Any] {
            return ApiError(
                message: object["message"] as? String ?? "Something went wrong.", status: status,
                code: object["code"] as? String, pending: object["pending"] as? String,
                update: (object["update_url"] as? String).flatMap(URL.init(string:)))
        }
        if let list = detail as? [[String: Any]], let first = list.first?["msg"] as? String {
            return ApiError(message: first, status: status)
        }
        return ApiError(message: status >= 500 ? "finode is having trouble. Please try again." : "Something went wrong.",
                        status: status)
    }

    private func signedOut() {
        tokens.clear()
        onSession(false)
    }

    /// Ends a sign-in at the server as well, so a copy of it is worth nothing. Nobody waits for it: with no network the
    /// phone has still let go of it, and that is what the person asked for.
    private func endAtServer(_ pair: TokenPair) {
        guard let body = try? Api.encoder.encode(RefreshBody(refreshToken: pair.refreshToken)) else { return }
        Task { _ = try? await self.send(self.request(self.url("/api/auth/token/sign-out"), method: "POST", body: body)) }
    }

    /// The renewed pair, or nil when the server refused to renew (signed out). No network throws instead: being
    /// offline never signs anyone out.
    private func renew(after sent: String) async throws -> TokenPair? {
        if let current = tokens.load(), current.accessToken != sent { return current } // already renewed
        if let renewing { return try await renewing.value }
        guard let refresh = tokens.load()?.refreshToken else { return nil }
        let task = Task<TokenPair?, Error> {
            let body = try? Api.encoder.encode(RefreshBody(refreshToken: refresh))
            let answer = try await self.send(self.request(self.url("/api/auth/token/refresh"), method: "POST", body: body))
            if answer.1 == 401 { return nil }
            // A server in trouble is not a refused sign-in either.
            guard answer.1 == 200 else { throw self.refusal(answer.0, answer.1) }
            return try? Api.decoder.decode(TokenPair.self, from: answer.0)
        }
        renewing = task
        defer { renewing = nil }
        let pair = try await task.value
        // Turning two-step sign-in on or off gave a new sign-in meanwhile: that one counts, whatever came of this.
        if let now = tokens.load(), now.refreshToken != refresh { return now }
        if let pair { tokens.save(pair) }
        return pair
    }

    /// A signed-in call's answer as it came, renewed once on a 401; signed out when renewing fails. A screen's data
    /// (GET) is kept on the phone, and read from there when there is no network; `saved` says when it was.
    private func fetch(_ url: URL, method: String = "GET", body: Data? = nil, contentType: String = "application/json") async throws -> Data {
        try await fetchSaved(url, method: method, body: body, contentType: contentType).0
    }

    private func fetchSaved(_ url: URL, method: String = "GET", body: Data? = nil, contentType: String = "application/json") async throws -> (Data, Bool) {
        if SavedFirst.only && method == "GET" {
            guard let copy = cache.read(url.absoluteString) else { throw ApiError(message: "Not saved on this phone yet.", offline: true) }
            return (copy, true)
        }
        // Something only the server does comes after what was done on the phone before it: it may be about the same entry.
        if method != "GET", await !books.waiting.unsent.isEmpty { try await sendWaiting() }
        do {
            let data: Data
            do {
                data = try await live(url, method: method, body: body, contentType: contentType)
            } catch {
                if method != "GET" { await books.touch() } // refused or never answered: it may have been saved all the same
                throw error
            }
            if method != "GET" { await books.touch() }
            if method == "GET" { cache.write(url.absoluteString, data) }
            return (data, false)
        } catch let error as ApiError where error.offline && method == "GET" {
            guard let copy = cache.read(url.absoluteString) else {
                throw ApiError(message: "You're offline, and this page hasn't been opened on this phone yet.", offline: true)
            }
            return (copy, true)
        }
    }

    /// A page of the change feed, asked as whoever `bearer` is before they are signed in for good. Never read from a saved
    /// copy: only the books themselves are kept.
    private func changes(_ epoch: String?, _ after: Int, bearer: String? = nil) async throws -> SyncPage {
        let address = url("/api/sync", epoch == nil ? [:] : ["epoch": epoch, "after": String(after)])
        let data: Data
        if let bearer {
            let (answer, status) = try await send(request(address, bearer: bearer))
            guard status == 200 else { throw tooOld(refusal(answer, status)) }
            data = answer
        } else {
            data = try await synced(address)
        }
        guard let page = SyncPage(json: data) else {
            throw ApiError(message: "finode answered in a way this app doesn't understand. Please update the app.")
        }
        return page
    }

    /// Asks the feed. It is what tells an app too old for the server, and that it no longer is.
    private func synced(_ url: URL, method: String = "GET", body: Data? = nil) async throws -> Data {
        do {
            let data = try await live(url, method: method, body: body, contentType: "application/json")
            changes.show(old: nil)
            return data
        } catch let error as ApiError {
            throw tooOld(error)
        }
    }

    private func tooOld(_ error: ApiError) -> ApiError {
        if error.code == "app-too-old" { changes.show(old: OldVersion(update: error.update)) }
        return error
    }

    /// Sends one change made on the phone.
    private func deliver(_ change: SyncSend) async throws -> SyncSent {
        let data = try await synced(url("/api/sync"), method: "POST", body: try Api.encoder.encode(change))
        guard let answer = try? Api.decoder.decode(SyncSent.self, from: data) else {
            throw ApiError(message: "finode answered in a way this app doesn't understand. Please update the app.")
        }
        return answer
    }

    /// Sends what waits and reads what changed. False while something still waits to be sent.
    @discardableResult
    func sendWaiting() async throws -> Bool {
        guard hasSession else { return true }
        try await books.sync()
        return await books.waiting.unsent.isEmpty
    }

    /// Does something to the books on the phone, to be sent when it can be. False when only the server can do it: the
    /// phone has no books yet or no room to keep it. With nobody signed in there is no server to do it, so that is said.
    private func make(_ actions: [Action], seen: String? = nil) async throws -> Bool {
        await books.belong(to: tokens.load().flatMap { Api.person(of: $0.accessToken) })
        do {
            return try await books.make(actions, seen: seen)
        } catch let refusal as Refused {
            throw ApiError(message: refusal.message, status: 400)
        } catch {
            if hasSession { return false }
            throw ApiError(message: "finode couldn’t save that on this phone. Free some space, then try again.")
        }
    }

    /// What the phone has of an entry right now, taken just before reading it to change it: a change says what it was made
    /// from, so nothing done elsewhere meanwhile is written over unseen.
    func seen(_ entryId: String) async -> String? { await books.seen(entryId) }

    /// What a change made here says, for the person to decide on one that is stuck.
    func said(_ change: Waiting) async -> Said? { await books.pages()?.forms.said(change.action) }

    /// A change that is stuck: `again` sends it over what the server has, otherwise it is dropped.
    func decide(_ change: Waiting, again: Bool) async throws {
        if again { try await books.again(change.key) } else { try await books.giveUp(change.key) }
    }

    /// Whose token it is: the id in it, the same at every sign-in.
    static func person(of token: String) -> String? {
        let parts = token.split(separator: ".")
        guard parts.count == 3 else { return nil }
        var text = parts[1].replacingOccurrences(of: "-", with: "+").replacingOccurrences(of: "_", with: "/")
        text += String(repeating: "=", count: (4 - text.count % 4) % 4)
        let claims = Data(base64Encoded: text).flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
        return claims?["sub"] as? String
    }

    /// Brings the books on the phone up to date; true when they are not what they were then, or at `seen`: another part of
    /// the app may have brought them up to date first. The first time, downloads them all.
    @discardableResult
    func refreshBooks(since seen: String? = nil) async throws -> Bool {
        guard hasSession else { return false }
        let now = await books.revision
        try await books.freshen()
        return await books.revision != seen ?? now
    }

    /// Where the books on the phone stand, for `refreshBooks(since:)`.
    func booksRevision() async -> String? { await books.revision }

    /// Whether the phone has the books, so the pages worked out from them need no saved copy.
    func hasBooks() async -> Bool { await books.revision != nil }

    /// Clears away saved answers a month old, once the phone has the books and has just read the rest again.
    func forgetOldCopies() async {
        if await hasBooks() { cache.forget(before: Date(timeIntervalSinceNow: -30 * 86_400)) }
    }

    /// A page worked out from the books on the phone, up to date when the server can be reached; nil while the phone has
    /// no books yet (the server's page is read then). Straight from the phone under `SavedFirst`, and for what must not
    /// wait at all (`now`).
    private func local<T>(now: Bool = false, _ work: @Sendable (BookPages) -> T?) async throws -> T? {
        guard let kept = await books.pages() else { return nil }
        if now || SavedFirst.only || !hasSession { return work(kept) }
        try await books.freshen()
        return await books.pages().flatMap(work)
    }

    private func live(_ url: URL, method: String, body: Data?, contentType: String) async throws -> Data {
        guard let access = tokens.load()?.accessToken else {
            signedOut()
            throw ApiError(message: "Please sign in again.", status: 401)
        }
        func ask(_ bearer: String) -> URLRequest {
            request(url, method: method, body: body, bearer: bearer, contentType: contentType)
        }
        var (data, status) = try await send(ask(access))
        if status == 401 {
            guard let renewed = try await renew(after: access) else {
                signedOut()
                throw ApiError(message: "Your session has ended. Please sign in again.", status: 401)
            }
            (data, status) = try await send(ask(renewed.accessToken))
        }
        guard (200..<300).contains(status) else { throw refusal(data, status) }
        return data
    }

    private func call<T: Decodable>(_ url: URL, method: String = "GET", body: Data? = nil, contentType: String = "application/json") async throws -> T {
        let data = try await fetch(url, method: method, body: body, contentType: contentType)
        if T.self == Empty.self, data.isEmpty { return Empty() as! T }
        do {
            return try Api.decoder.decode(T.self, from: data)
        } catch {
            throw ApiError(message: "finode answered in a way this app doesn't understand. Please update the app.")
        }
    }

    /// Signs in and turns sync on. When the phone and the account both have books, nothing is changed yet: the answer says
    /// how much is in each, and `keep` goes on with the ones the person picks. With two-step sign-in it is refused as
    /// `code-needed`, and `giveCode` goes on.
    func signIn(email: String, password: String) async throws -> TwoBooks? {
        let body = try Api.encoder.encode(SignInBody(email: email.trimmingCharacters(in: .whitespaces), password: password))
        let (data, status) = try await send(request(url("/api/auth/token"), method: "POST", body: body))
        guard status == 200 else {
            let refused = refusal(data, status)
            half = refused.pending.map { ($0, password) }
            throw refused
        }
        return try await begin(data, password)
    }

    /// The second step: the code the person's authenticator app shows.
    func giveCode(_ code: String) async throws -> TwoBooks? {
        guard let half else { throw ApiError(message: "That took too long. Please sign in again.", code: "session-ended") }
        let body = try Api.encoder.encode(SignInCodeBody(pending: half.pending, code: code))
        let (data, status) = try await send(request(url("/api/auth/token/code"), method: "POST", body: body))
        guard status == 200 else { throw refusal(data, status) }
        self.half = nil
        return try await begin(data, half.password)
    }

    /// Whether signing in asks for a code as well. Only the server knows, so with no network this fails.
    func twoStep() async throws -> Bool {
        let answer: TwoStepRead = try await asked("/api/auth/two-step")
        return answer.on
    }

    /// A key for the person's authenticator app; nothing changes until a code from it comes back.
    func startTwoStep() async throws -> TwoStepSetup { try await asked("/api/auth/two-step/start", method: "POST") }

    /// Turns it on with the first code for the key `factorId`, or off with a code when there is none. Answers whether it
    /// is on now. The other devices are signed out as it is turned on.
    func turnTwoStep(factorId: String?, code: String) async throws -> Bool {
        let answer: TwoStepChanged = try await asked("/api/auth/two-step/\(factorId == nil ? "off" : "on")", method: "POST",
                                                     body: try Api.encoder.encode(TwoStepBody(factorId: factorId, code: code)))
        if let pair = answer.session {
            tokens.save(pair)
            onSession(true)
        }
        return answer.on
    }

    func signOutOthers() async throws {
        _ = try await live(url("/api/auth/sign-out-others"), method: "POST", body: nil, contentType: "application/json")
    }

    /// The sign-in's own questions, which have nothing to do with the books: nothing is kept, and nothing sent before.
    private func asked<T: Decodable>(_ path: String, method: String = "GET", body: Data? = nil) async throws -> T {
        let data = try await live(url(path), method: method, body: body, contentType: "application/json")
        guard let answer = try? Api.decoder.decode(T.self, from: data) else {
            throw ApiError(message: "finode answered in a way this app doesn't understand. Please update the app.")
        }
        return answer
    }

    private func begin(_ data: Data, _ password: String) async throws -> TwoBooks? {
        guard let pair = try? Api.decoder.decode(TokenPair.self, from: data) else {
            throw ApiError(message: "Sign-in is currently unavailable. Please try again later.")
        }
        return try await begin(pair, password)
    }

    /// Someone signed in: the phone's books and the account's become the same ones, and only then is the sign-in kept.
    private func begin(_ pair: TokenPair, _ password: String) async throws -> TwoBooks? {
        let bearer = pair.accessToken
        let join = Joining(
            who: Api.person(of: bearer), phone: books,
            fetch: { epoch, after in try await self.changes(epoch, after, bearer: bearer) },
            restore: { file, instead in try await self.give(file, bearer: bearer, password: instead ? password : nil) })
        if let both = try await join.begin() {
            joining = (join, pair)
            return both
        }
        await stay(pair)
        return nil
    }

    private func stay(_ pair: TokenPair) async {
        joining = nil
        cache.clear()
        tokens.save(pair)
        await books.touch()
        onSession(true)
    }

    /// Puts the phone's books in the account: `password` says they take the place of what it has.
    private func give(_ file: Data, bearer: String, password: String?) async throws {
        let form = UploadForm(file: file, name: "backup.json", fields: password.map { ["password": $0] } ?? [:])
        let (data, status) = try await send(request(url("/api/restore"), method: "POST", body: form.body, bearer: bearer, contentType: form.type, wait: 300))
        guard status == 200, let answer = try? Api.decoder.decode(RestoreSummary.self, from: data) else { throw refusal(data, status) }
        if let error = answer.errors.first { throw ApiError(message: error) }
    }

    /// The books that `keep` would leave behind, as a backup file: its name and what is in it.
    func leftBehind(phones: Bool) async throws -> (name: String, file: Data) {
        guard let joining else { throw ApiError(message: "Something went wrong.") }
        return (backupName(phones ? "account" : "phone"), try await joining.join.leftBehind(phones: phones))
    }

    /// Goes on with one of the two: the phone's books take the place of the account's, or the other way round.
    func keep(phones: Bool) async throws {
        guard let joining else { throw ApiError(message: "Something went wrong.") }
        try await joining.join.keep(phones: phones)
        await stay(joining.pair)
    }

    /// Neither: the phone stays as it was, not signed in.
    func keepNeither() {
        if let joining { endAtServer(joining.pair) }
        joining = nil
    }

    /// Turns sync off: the books stay on this phone, with what was not sent yet, and the account's stay on the server.
    func stopSync() async throws {
        _ = try? await sendWaiting() // what the server does not get stays here with the rest
        guard try await books.part() else { throw ApiError(message: "Your books aren't on this phone yet. Try again once they are.") }
        cache.clear()
        let ended = tokens.load()
        signedOut()
        if let ended { endAtServer(ended) }
    }

    private func backupName(_ of: String? = nil) -> String {
        (["finode-backup", of, Day(local: Date()).iso].compactMap { $0 }).joined(separator: "-") + ".json"
    }

    /// Everything in the books, as a file: made on the phone, whether they are synced or not.
    func backup() async throws -> (name: String, file: Data) {
        _ = try? await refreshBooks()
        if let file = try await books.backup() { return (backupName(), file) }
        return (backupName(), try await download("/api/backup"))
    }

    /// The books as a file other programs read: `csv` for a spreadsheet, or a `ledger` journal. Made on the phone.
    func export(_ kind: String) async throws -> (name: String, file: Data) {
        let name = "finode-\(await today()).\(kind)"
        if let text = try await local({ kind == "csv" ? $0.export.csv() : $0.export.journal() }) { return (name, Data(text.utf8)) }
        return (name, try await download("/api/export", ["format": kind]))
    }

    /// What the sign-in screen offers on this server (sign-up may be by invite, open or off).
    func options() async -> AuthOptions {
        guard let (data, status) = try? await send(request(url("/api/auth/options"))), status == 200,
              let options = try? Api.decoder.decode(AuthOptions.self, from: data)
        else { return AuthOptions(signupEnabled: false, resetEnabled: false, testNotice: false) }
        return options
    }

    /// Signs up, for an account that has no books yet: the phone's become its books. With an invite code the person is signed in straight away (or signs in next, when that failed); where
    /// sign-up is open a code is emailed, and `confirmSignUp` finishes with it.
    func signUp(_ form: SignUpBody) async throws -> SignUpOutcome {
        let (data, status) = try await send(request(url("/api/auth/token/sign-up"), method: "POST", body: try Api.encoder.encode(form)))
        guard status == 201 else { throw refusal(data, status) }
        guard let answer = try? Api.decoder.decode(TokenSignUpResult.self, from: data) else {
            throw ApiError(message: "Sign-up is currently unavailable. Please try again later.")
        }
        if answer.checkEmail == true { return .codeEmailed }
        guard let pair = answer.session else { return .signInNext }
        _ = try await begin(pair, form.password)
        return .signedIn
    }

    /// Finishes an open sign-up with the emailed code. The account keeps the password sent here.
    func confirmSignUp(email: String, code: String, password: String) async throws {
        let body = try Api.encoder.encode(
            SignUpConfirmBody(email: email.trimmingCharacters(in: .whitespaces), code: code, password: password))
        let (data, status) = try await send(request(url("/api/auth/token/sign-up/confirm"), method: "POST", body: body))
        guard status == 200 else { throw refusal(data, status) }
        _ = try await begin(data, password)
    }

    /// Emails a new sign-up code.
    func sendSignUpCode(email: String) async throws {
        let body = try Api.encoder.encode(SignUpCodeBody(email: email.trimmingCharacters(in: .whitespaces)))
        let (data, status) = try await send(request(url("/api/auth/token/sign-up/code"), method: "POST", body: body))
        guard status == 202 else { throw refusal(data, status) }
    }

    /// The account is gone: nothing of the person's stays on the phone (the books, what was not sent yet, saved screens).
    func forgetAccount() async {
        await books.forget()
        cache.clear()
        UserDefaults.standard.removeObject(forKey: "homeGreeting") // kept by Home before it was put off (2026-12-23)
        signedOut()
    }

    /// After a page where the account can be deleted: signs out, leaving nothing on the phone, if the sign-in is gone.
    func leaveIfDeleted() async {
        guard let current = tokens.load() else { return }
        do {
            if try await renew(after: current.accessToken) == nil { await forgetAccount() }
        } catch {} // no answer: still signed in, as far as anyone knows
    }

    func session() async throws -> SessionRead { try await sessionOrSaved().0 }

    /// The session, and whether it is the copy kept on the phone (so its day may be an old one).
    func sessionOrSaved() async throws -> (SessionRead, Bool) {
        if !hasSession, let pages = await books.pages() { return (SessionRead(email: nil, today: pages.today.iso), false) }
        let (data, saved) = try await fetchSaved(url("/api/auth/session"))
        guard let session = try? Api.decoder.decode(SessionRead.self, from: data) else {
            throw ApiError(message: "finode answered in a way this app doesn't understand. Please update the app.")
        }
        return (session, saved)
    }

    func profile() async throws -> ProfileRead {
        if let pages = await books.pages() { return pages.profile }
        return try await call(url("/api/profile/"))
    }

    /// Whether the books are only this phone's. A phone that is not signed in has the server's when its sign-in ran out.
    func ownBooks() async -> Bool { await books.own }

    /// Whether anything was put in the books yet, or an account's are here.
    func begun() async -> Bool {
        if await books.own { return await books.size != nil }
        return true
    }

    /// Opens the books: the phone's, or new ones in `currency` when it has none and nobody is signed in. False when the
    /// phone can't open what it has just now.
    func open(currency: String) async -> Bool {
        if await books.pages() != nil || hasSession { return true }
        return (try? await books.begin(currency: currency)) ?? false
    }

    func home() async throws -> HomeView {
        if let page = try await local({ $0.envelopes.glance() }) { return page }
        return try await call(url("/api/views/home"))
    }

    /// A month's list: at least `shown` of its entries, read together, as an account's page is.
    func transactions(month: String? = nil, shown: Int = 0, filter: ListFilter = ListFilter()) async throws -> TransactionsView {
        let atLeast = max(ListPages.page, shown)
        if let page = try await local({ $0.lists.transactions(month: month, filter: filter, limit: atLeast) }) { return page }
        func read(_ offset: Int) async throws -> TransactionsView {
            try await call(url("/api/views/transactions", [
                "month": month, "offset": String(offset), "limit": String(min(100, atLeast - offset)), "tag": filter.tag,
                "account": filter.account, "category": filter.category, "merchant": filter.merchant,
            ]))
        }
        var page = try await read(0)
        while page.rows.count < min(atLeast, page.total) {
            let next = try await read(page.rows.count)
            if next.rows.isEmpty { break }
            page.rows += next.rows
            page.days = (page.days ?? []) + (next.days ?? [])
        }
        return page
    }

    func transactionFilters() async throws -> FilterOptions {
        if let choices = try await local({ $0.lists.filters() }) { return choices }
        return try await call(url("/api/views/transaction-filters"))
    }

    /// The Envelopes page and one envelope's page (classic envelopes, 2026-12-17).
    func envelopes() async throws -> EnvelopesView {
        if let page = try await local({ $0.sorting.envelopes() }) { return page }
        return try await call(url("/api/views/envelopes"))
    }
    func envelope(_ envelopeId: String, month: String? = nil) async throws -> EnvelopeView {
        if let page = try await local({ $0.envelopes.envelope(envelopeId, month: month) }) { return page }
        return try await call(url("/api/views/envelope/\(envelopeId)", ["month": month]))
    }
    /// Moves money into, between or out of envelopes; refused, in the server's words, when it would leave one short
    /// unless `allowShort`.
    func moveEnvelopeMoney(_ body: EnvelopeMoveBody) async throws {
        if try await make([await moving(body.amount, from: body.fromEnvelopeId, to: body.toEnvelopeId, allowShort: body.allowShort)]) { return }
        try await write("/api/envelopes/moves", body)
    }
    /// Money moved between envelopes today.
    private func moving(_ amount: String, from: String?, to: String?, allowShort: Bool = false) async -> Action {
        .move(id: newId(), move: MoveForm(date: await today(), fromEnvelopeId: from, toEnvelopeId: to, amount: amount, allowShort: allowShort))
    }
    /// The day it is now, as the pages count it. It moves on with the phone's own when the server can't be asked.
    func today() async -> String { await books.pages()?.today.iso ?? Day(local: Date()).iso }
    /// What Opening Balances is called on this phone (see `BooksAction.addAccount`).
    private func openingBalances() async -> String { await books.pages()?.openingBalances ?? newId() }
    /// Fills several envelopes at once from Unallocated.
    func fillEnvelopes(_ fills: [String: String]) async throws {
        var moves: [Action] = []
        for (envelope, amount) in fills { moves.append(await moving(amount, from: nil, to: envelope)) }
        if try await make(moves) { return }
        // The answer is the fills made, a list: read as such, nothing kept.
        let _: [Empty] = try await call(url("/api/envelopes/fill"), method: "POST", body: try Api.encoder.encode(EnvelopeFillBody(fills: fills)))
    }

    /// To sort (2026-12-20): entries not all in envelopes, or with a part on no category.
    func toSort() async throws -> ToSortView {
        if let page = try await local({ $0.sorting.toSort() }) { return page }
        return try await call(url("/api/views/to-sort"))
    }
    /// An entry's whole category split; what the parts leave waits on its root.
    func setEntryCategories(_ transactionId: String, _ parts: [SplitPart], seen: String? = nil) async throws {
        let split = parts.map { CategoryPartBody(categoryId: $0.id, amount: $0.amount) }
        if try await make([.categories(id: transactionId, basedOn: 0, parts: split)], seen: seen) { return }
        let _: Empty = try await call(url("/api/transactions/\(transactionId)/categories"), method: "PUT",
                                      body: try Api.encoder.encode(CategorySplitBody(parts: split)))
    }
    /// An entry's whole envelope split; what the parts leave is in no envelope.
    func setEntryEnvelopes(_ transactionId: String, _ parts: [SplitPart], seen: String? = nil) async throws {
        let split = parts.map { EnvelopePartBody(envelopeId: $0.id, amount: $0.amount) }
        if try await make([.envelopes(id: transactionId, basedOn: 0, parts: split)], seen: seen) { return }
        let _: Empty = try await call(url("/api/envelopes/entries/\(transactionId)"), method: "PUT",
                                      body: try Api.encoder.encode(EnvelopeSplitBody(parts: split)))
    }
    /// The open categories of a kind (`expense` or `income`), for a split's choices.
    func categoryChoices(_ kind: String) async throws -> [PickOption] {
        if let choices = try await local({ $0.forms.categories(kind) }) { return choices }
        let all: [CategoryRead] = try await call(url("/api/categories/", ["kind": kind]))
        return all.filter { $0.systemKey == nil && $0.closedOn == nil }
            .map { PickOption(id: $0.id, label: $0.name, balance: nil, icon: $0.icon, tint: $0.tint) }
    }
    /// An envelope's own fields, and adding, changing or removing one (envelopes are apart from categories).
    func envelopeInfo(_ id: String) async throws -> EnvelopeInfo {
        if let form = try await local({ $0.books.envelope(id) }) { return form }
        return try await call(url("/api/envelopes/\(id)"))
    }
    func newEnvelope(_ body: NewEnvelope) async throws {
        if try await make([.books(.addEnvelope(id: newId(), envelope: body))]) { return }
        try await write("/api/envelopes/", body)
    }
    /// Only what the person changed: the last to change something of it is right.
    func updateEnvelope(_ id: String, _ change: CategoryUpdate) async throws {
        if change == CategoryUpdate() { return }
        if try await make([.books(.changeEnvelope(id: id, change: change))]) { return }
        try await write("/api/envelopes/\(id)", change, method: "PATCH")
    }
    /// What making an envelope part of another would do; nothing is changed.
    func envelopeMerge(_ id: String, into: String) async throws -> EnvelopeMerge {
        if let merge = try await local({ $0.books.merge(id, into: into) }) { return merge }
        return try await merge(id, into: into, dryRun: true)
    }
    /// Makes an envelope part of another.
    func mergeEnvelope(_ id: String, into: String) async throws {
        if try await make([.books(.mergeEnvelope(id: id, into: into))]) { return }
        _ = try await merge(id, into: into, dryRun: false)
    }
    private func merge(_ id: String, into: String, dryRun: Bool) async throws -> EnvelopeMerge {
        try await call(url("/api/envelopes/\(id)/merge", ["dry_run": dryRun ? "true" : nil]), method: "POST",
                       body: try Api.encoder.encode(EnvelopeMergeBody(into: into)))
    }
    /// Removes an unused envelope for good, or closes one with history: the answer says which.
    func deleteEnvelope(_ id: String) async throws -> EnvelopeDeleted {
        if let used = try await local(now: true, { $0.books.envelopeUsed(id) }),
           try await make([.books(.removeEnvelope(id: id, date: await today(), moveId: newId()))]) { return EnvelopeDeleted(outcome: used ? "closed" : "deleted") }
        return try await call(url("/api/envelopes/\(id)"), method: "DELETE")
    }
    func accounts() async throws -> AccountsView {
        if let page = try await local({ $0.accounts.accounts() }) { return page }
        return try await call(url("/api/views/accounts"))
    }
    /// The categories of one kind: `expense` (spending) or `income` (earning).
    func categories(tab: String) async throws -> CategoriesView {
        if let page = try await local({ $0.sorting.categories(tab) }) { return page }
        return try await call(url("/api/views/categories", ["tab": tab]))
    }
    /// An account's page: `cycle` (a statement date) picks a card's billing cycle, `month` any other account's month. At
    /// least `shown` of its entries, read together: a part kept from an earlier read goes stale when the books change.
    func account(_ id: String, shown: Int = 0, cycle: String? = nil, month: String? = nil) async throws -> AccountView {
        if let page = try await local({ $0.accounts.account(id, shown: shown, cycle: cycle, month: month) }) { return page }
        func read(_ offset: Int) async throws -> AccountView {
            try await call(url("/api/views/accounts/\(id)", ["offset": offset > 0 ? String(offset) : nil, "cycle": cycle, "month": month]))
        }
        var page = try await read(0)
        while page.hasMore, page.nextOffset < shown {
            let next = try await read(page.nextOffset)
            page.entries += next.entries
            page.hasMore = next.hasMore
            page.nextOffset = next.nextOffset
        }
        return page
    }
    func category(_ id: String, month: String? = nil) async throws -> CategoryView {
        if let page = try await local({ $0.sorting.category(id, month: month) }) { return page }
        return try await call(url("/api/views/categories/\(id)", ["month": month]))
    }
    /// `show`: all, owed (they owe you), owe (you owe them) or archived.
    func contacts(show: String = "all") async throws -> ContactsView {
        if let page = try await local({ $0.contacts.contacts(show: show) }) { return page }
        return try await call(url("/api/views/contacts", ["show": show]))
    }
    func contactEntry(_ contactId: String, _ transactionId: String) async throws -> ContactEntryView {
        if let page = try await local({ $0.contacts.entry(contactId, transactionId) }) { return page }
        return try await call(url("/api/views/contacts/\(contactId)/entries/\(transactionId)"))
    }
    func addContact(_ body: ContactWrite) async throws {
        let id = newId()
        var actions = [Action.contacts(.add(id: id, contact: NewContact(name: body.name, email: body.email, phone: body.phone, notes: body.notes)))]
        if let opening = body.opening { actions.append(await openingAction(id, opening)) }
        if try await make(actions) { return }
        try await write("/api/contacts/", body)
    }
    private func openingAction(_ contactId: String, _ opening: OpeningBalance) async -> Action {
        .contacts(.open(id: newId(), contactId: contactId, openingId: await openingBalances(), opening: opening))
    }
    /// Only what the person changed: the last to change something of it is right.
    func updateContact(_ id: String, _ change: ContactChange) async throws {
        if change == ContactChange() { return }
        if try await make([.contacts(.change(id: id, change: change))]) { return }
        try await write("/api/contacts/\(id)", change, method: "PATCH")
    }
    /// `archive` or `restore`.
    func contactAction(_ id: String, _ action: String) async throws {
        if try await make([.contacts(action == "archive" ? .archive(id: id) : .restore(id: id))]) { return }
        try await write("/api/contacts/\(id)/\(action)", NoBody())
    }
    /// Removes someone never dealt with; anyone else is archived. The answer says which: deleted or archived.
    func removeContact(_ id: String) async throws -> String {
        if let known = try await local(now: true, { $0.dealings.dealtWith(id) }),
           try await make([.contacts(.remove(id: id))]) { return known ? "archived" : "deleted" }
        let answer: ContactDeleted = try await call(url("/api/contacts/\(id)"), method: "DELETE")
        return answer.outcome
    }
    func openingForm(_ contactId: String, transactionId: String? = nil) async throws -> OpeningFormView {
        if let form = try await local({ $0.dealings.opening(contactId, transactionId) }) { return form }
        return try await call(url("/api/views/opening-form", ["contact_id": contactId, "transaction_id": transactionId]))
    }
    func addOpening(_ contactId: String, _ body: OpeningBalance) async throws {
        if try await make([await openingAction(contactId, body)]) { return }
        try await write("/api/contacts/\(contactId)/opening-balance", body)
    }
    func updateOpening(_ transactionId: String, _ change: OpeningChange, seen: String? = nil) async throws {
        if change == OpeningChange() { return }
        if try await make([.contacts(.changeOpening(id: transactionId, basedOn: 0, change: change))], seen: seen) { return }
        try await write("/api/transfers/\(transactionId)", change, method: "PATCH")
    }
    func forgiveForm(_ contactId: String, outside: Bool = false) async throws -> ForgiveFormView {
        if let form = try await local({ $0.dealings.forgive(contactId, outside: outside) }) { return form }
        return try await call(url("/api/views/contacts/\(contactId)/forgive", ["outside": outside ? "true" : nil]))
    }
    func forgive(_ contactId: String, _ body: Forgive) async throws {
        if try await make([.contacts(.forgive(id: newId(), contactId: contactId, forgive: body))]) { return }
        try await write("/api/contacts/\(contactId)/forgive", body)
    }
    /// Undoes an entry with a contact: it goes, and what it moved goes back. The server answers with no body.
    func reverseEntry(_ contactId: String, _ transactionId: String, seen: String? = nil) async throws {
        if try await make([.delete(id: transactionId, basedOn: 0)], seen: seen) { return }
        let _: Empty = try await call(url("/api/contacts/\(contactId)/entries/\(transactionId)/reverse"), method: "POST",
                                      body: try Api.encoder.encode(NoBody()))
    }
    func contact(_ id: String) async throws -> ContactView {
        if let page = try await local({ $0.contacts.contact(id) }) { return page }
        return try await call(url("/api/views/contacts/\(id)"))
    }
    func todo() async throws -> TodoView {
        if let page = try await local({ $0.entries.todo() }) { return page }
        return try await call(url("/api/views/todo"))
    }
    func comingUp() async throws -> ComingUpView {
        if let page = try await local({ $0.entries.comingUp() }) { return page }
        return try await call(url("/api/views/coming-up"))
    }
    func entry(_ id: String) async throws -> TransactionDetails {
        if let page = try await local({ $0.entries.entry(id) }) { return page }
        return try await call(url("/api/views/transactions/\(id)"))
    }

    /// An entry with what `seen` says of it, both of the same moment: what is done from its page is done to just that.
    func entrySeen(_ id: String) async throws -> (seen: String?, details: TransactionDetails) {
        let read = try await entry(id) // brings the books up to date first
        guard let now = await books.look(at: id), let details = now.pages.entries.entry(id) else { return (nil, read) }
        return (now.seen, details)
    }

    /// Deletes an entry for good (finode keeps no history); the server answers with no body.
    func deleteEntry(_ id: String, seen: String? = nil) async throws {
        if try await make([.delete(id: id, basedOn: 0)], seen: seen) { return }
        let _: Empty = try await call(url("/api/transactions/\(id)"), method: "DELETE")
    }

    /// Where the Add screen starts: an entry to edit, or a new one started from somewhere (`ask`: pay, amount…).
    func entryForm(transactionId: String? = nil, ask: [String: String] = [:]) async throws -> EntryFormView {
        if let form = try await local({ $0.forms.entry(transactionId, ask: ask) }) { return form }
        var query: [String: String?] = ask.mapValues { Optional($0) }
        query["transaction_id"] = transactionId
        return try await call(url("/api/views/entry-form", query))
    }

    /// Changes an entry into what the form now says, all of it or nothing.
    func update(_ id: String, _ form: EntryForm, seen: String? = nil) async throws {
        if try await make([.change(id: id, basedOn: 0, form: form)], seen: seen) { return }
        let _: EntrySaved = try await call(url("/api/entries/\(id)"), method: "PUT", body: try Api.encoder.encode(form))
    }

    /// Records a new entry, on the phone when it can.
    func save(_ form: EntryForm) async throws {
        if try await make([.record(id: newId(), form: form)]) { return }
        let _: EntrySaved = try await call(url("/api/entries"), method: "POST", body: try Api.encoder.encode(form))
    }

    /// What sharing a bill or an income with contacts would do, with nothing saved; refused with the reason while it can't be
    /// saved.
    func sharePreview(_ ask: SharePreviewAsk) async throws -> SharePreview {
        do {
            if let books = await books.pages() { return try books.dealings.share(ask) }
        } catch let refusal as Refused {
            throw ApiError(message: refusal.message, status: 400)
        }
        return try await call(url("/api/views/entry-share-preview"), method: "POST", body: try Api.encoder.encode(ask))
    }

    // MARK: The accounts and categories themselves

    /// Says that finode crashed, not who says so. On its own, apart from the books: it neither waits for what is still to be sent nor
    /// has the pages read again.
    func crashed(_ report: CrashReport) async throws {
        let (data, status) = try await send(request(url("/api/crashes"), method: "POST", body: try Api.encoder.encode(report)))
        guard (200..<300).contains(status) else { throw refusal(data, status) }
    }

    private func write<B: Encodable>(_ path: String, _ body: B, method: String = "POST") async throws {
        let _: Empty = try await call(url(path), method: method, body: try Api.encoder.encode(body))
    }

    func accountForm(accountId: String? = nil) async throws -> AccountFormView {
        if let form = try await local({ $0.books.account(accountId) }) { return form }
        return try await call(url("/api/views/account-form", ["account_id": accountId]))
    }
    /// Only what the person changed: the last to change something of it is right.
    func updateAccount(_ id: String, _ change: AccountUpdate) async throws {
        if change == AccountUpdate() { return }
        let action = BooksAction.changeAccount(id: id, date: await today(), entryId: newId(), openingId: await openingBalances(), change: change)
        if try await make([.books(action)]) { return }
        try await write("/api/accounts/\(id)", change, method: "PATCH")
    }
    /// `close` or `reopen`.
    func accountAction(_ id: String, _ action: String) async throws {
        if try await make([.books(action == "close" ? .closeAccount(id: id, date: await today()) : .reopenAccount(id: id))]) { return }
        try await write("/api/accounts/\(id)/\(action)", NoBody())
    }
    func deleteAccount(_ id: String) async throws {
        if try await make([.books(.deleteAccount(id: id))]) { return }
        let _: Empty = try await call(url("/api/accounts/\(id)"), method: "DELETE")
    }
    func categoryForm(_ categoryId: String?, root: String = "expense") async throws -> CategoryFormView {
        if let form = try await local({ $0.books.category(categoryId, kind: root) }) { return form }
        return try await call(url("/api/views/category-form", ["category_id": categoryId, "root": root]))
    }
    /// Only what the person changed: the last to change something of it is right.
    func updateCategory(_ id: String, _ change: CategoryUpdate) async throws {
        if change == CategoryUpdate() { return }
        if try await make([.books(.changeCategory(id: id, change: change))]) { return }
        try await write("/api/categories/\(id)", change, method: "PATCH")
    }
    /// Removes an unused category for good, or closes one with history: the answer says which.
    func deleteCategory(_ id: String) async throws -> CategoryDeleted {
        if let used = try await local(now: true, { $0.books.categoryUsed(id) }),
           try await make([.books(.removeCategory(id: id, date: await today()))]) { return CategoryDeleted(outcome: used ? "closed" : "deleted") }
        return try await call(url("/api/categories/\(id)/delete"), method: "POST", body: try Api.encoder.encode(NoBody()))
    }
    func reopenCategory(_ id: String) async throws {
        if try await make([.books(.reopenCategory(id: id))]) { return }
        try await write("/api/categories/\(id)/reopen", NoBody())
    }
    func newAccount(_ body: NewAccount) async throws {
        let action = BooksAction.addAccount(id: newId(), date: await today(), entryId: newId(), openingId: await openingBalances(), account: body)
        if try await make([.books(action)]) { return }
        try await write("/api/accounts/", body)
    }
    func newCategory(_ body: NewCategory) async throws {
        if try await make([.books(.addCategory(id: newId(), category: body))]) { return }
        try await write("/api/categories/", body)
    }

    /// The chips under the payee: names that match what is typed, or after an "@" contacts (`contactsOnly`: just them).
    func payeeSuggestions(_ payee: String, contactsOnly: Bool) async throws -> PayeeSuggestions {
        if let chips = try await local(now: true, { $0.forms.suggestions(payee, contactsOnly: contactsOnly) }) { return chips }
        return try await call(url("/api/transactions/payee-suggestions", ["payee": payee, "only": contactsOnly ? "contacts" : nil]))
    }

    // MARK: Settings

    /// A page of finode on the web (the same address as the API), for what the app leaves to the web.
    nonisolated func web(_ path: String, row: String? = nil) -> URL {
        let page = base.appendingPathComponent(path)
        guard let row, var parts = URLComponents(url: page, resolvingAgainstBaseURL: false) else { return page }
        parts.fragment = row
        return parts.url ?? page
    }

    func updateProfile(_ change: ProfileUpdate) async throws -> ProfileRead {
        if try await make([.books(.settings(change))]) { return try await profile() }
        return try await call(url("/api/profile/"), method: "PATCH", body: try Api.encoder.encode(change))
    }

    /// The currencies to choose from, the same as the server's (shared/currencies.json).
    nonisolated func currencies() throws -> [CurrencyRead] {
        guard let file = Bundle.main.url(forResource: "currencies", withExtension: "json") else { return [] }
        return try Api.decoder.decode([CurrencyRead].self, from: Data(contentsOf: file))
    }

    /// A file to download (export, backup), as the server sends it.
    func download(_ path: String, _ query: [String: String?] = [:]) async throws -> Data { try await fetch(url(path, query)) }

    /// Sends a file to import or restore as a form upload: `dryRun` only says what it would do.
    private func upload<T: Decodable>(_ path: String, name: String, file: Data, dryRun: Bool) async throws -> T {
        let form = UploadForm(file: file, name: name)
        return try await call(url(path, ["dry_run": dryRun ? "true" : "false"]), method: "POST", body: form.body, contentType: form.type)
    }

    func importFile(name: String, file: Data, dryRun: Bool) async throws -> ImportSummary {
        try await upload("/api/import", name: name, file: file, dryRun: dryRun)
    }

    /// Opens a backup's books here, in place of ones with nothing in them yet; `dryRun` only says what is in it. Read on the
    /// phone when the books are only here, and by the server when it has them too.
    func restoreFile(name: String, file: Data, dryRun: Bool) async throws -> RestoreSummary {
        guard hasSession else {
            do {
                var found = try await books.inBackup(file)
                var empty = await books.size == nil
                if empty { empty = await books.own }
                if empty, !dryRun { empty = try await books.restore(file) }
                if !empty { found.errors = ["There is something in your books already. A backup opens only in empty ones."] }
                return found
            } catch let refusal as Refused {
                return RestoreSummary(errors: [refusal.message])
            }
        }
        return try await upload("/api/restore", name: name, file: file, dryRun: dryRun)
    }

    // MARK: Tags

    func tags() async throws -> [TagRead] {
        if let page = try await local({ $0.entries.tags() }) { return page }
        return try await call(url("/api/tags/"))
    }
    /// The tags the Add page's row offers: the payee's usual ones first, then the most recent.
    func tagSuggestions(payee: String) async throws -> [String] {
        if let tags = try await local(now: true, { $0.books.tags(payee) }) { return tags }
        return try await call(url("/api/tags/suggestions", ["payee": payee]))
    }

    /// Renames a tag; naming another of your tags merges the two. Answers the tag as finode spells it.
    func renameTag(_ name: String, to: String) async throws -> String {
        if try await make([.books(.renameTag(tag: name, name: to))]) { return TagRules.clean(to) }
        let renamed: TagRead = try await call(url("/api/tags/\(name)"), method: "PATCH", body: try Api.encoder.encode(TagRename(name: to)))
        return renamed.tag
    }

    func deleteTag(_ name: String) async throws {
        if try await make([.books(.deleteTag(tag: name))]) { return }
        let _: Empty = try await call(url("/api/tags/\(name)"), method: "DELETE")
    }

    /// Settles up with a contact, oldest amounts first: `received` when they pay you back, `sent` when you pay them.
    func settle(_ contactId: String, theyPay: Bool, amount: String, accountId: String) async throws {
        let body = Settlement(direction: theyPay ? "received" : "sent", amount: amount, date: await today(), accountId: accountId)
        if try await make([.contacts(.settle(id: newId(), contactId: contactId, settlement: body))]) { return }
        try await write("/api/contacts/\(contactId)/settlements", body)
    }
}

/// A file, and what is said with it, as a form upload.
private struct UploadForm {
    let body: Data
    let type: String

    init(file: Data, name: String, fields: [String: String] = [:]) {
        let boundary = "finode-\(UUID().uuidString)"
        var body = Data()
        func say(_ text: String) { body.append(Data(text.utf8)) }
        for (key, value) in fields {
            say("--\(boundary)\r\nContent-Disposition: form-data; name=\"\(key)\"\r\n\r\n\(value)\r\n")
        }
        say("--\(boundary)\r\nContent-Disposition: form-data; name=\"file\"; filename=\"\(name)\"\r\n")
        say("Content-Type: application/octet-stream\r\n\r\n")
        body.append(file)
        say("\r\n--\(boundary)--\r\n")
        self.body = body
        type = "multipart/form-data; boundary=\(boundary)"
    }
}

/// Pages open on the copy the phone kept of them, then read the server behind it (2026-12-13): `Loaded` shows
/// `savedCopy { load }` at once, and the server's answer replaces it when it comes.
enum SavedFirst {
    /// While set, a read (GET) answers from the copy kept on the phone without asking the server, and throws when
    /// there is none.
    @TaskLocal static var only = false
}

/// The copy of a read kept on the phone, or nil when there is none: `load` is the same call a page makes.
@MainActor
func savedCopy<T>(_ load: () async throws -> T) async -> T? {
    try? await SavedFirst.$only.withValue(true) { try await load() }
}

/// The answer of a call that answers with nothing (204).
struct Empty: Decodable {}
