import XCTest
@testable import Finode

/// A phone that has no books of its own yet: the server answers its pages, with the worked examples' own answers, and
/// does what the person asks for.
@MainActor
final class ServerPagesTests: XCTestCase {
    private var site: Site!
    private var api: Api!
    private var signedIn = true
    private var pages: [String: String] = [:]

    override func setUp() async throws {
        site = try await Site()
        TokenStore().save(try Api.decoder.decode(TokenPair.self, from: Data(Site.pair().utf8)))
        ViewCache().clear()
        api = Api(base: URL(string: site.address)!, changes: Changes(), booksFile: noBooks(), onSession: { on in Task { @MainActor in self.signedIn = on } })
        site["GET /api/sync"] = (404, "{}") // the books themselves don't come
        let day = (try workedExample("household")["days"] as! [[String: Any]])[0]
        for page in day["pages"] as! [[String: Any]] {
            let path = Self.sorted(page["path"] as! String)
            pages[path] = String(decoding: try JSONSerialization.data(withJSONObject: page["answer"]!, options: .fragmentsAllowed), as: UTF8.self)
            site["GET " + path] = (200, pages[path]!)
        }
    }

    override func tearDown() async throws {
        TokenStore().clear()
        ViewCache().clear()
        site.close()
    }

    private static func profile(_ currency: String) -> String { #"{"default_currency": "\#(currency)", "account_type_order": []}"# }

    private static func sorted(_ path: String) -> String {
        let parts = path.split(separator: "?", maxSplits: 1)
        return parts.count == 1 ? path : parts[0] + "?" + parts[1].split(separator: "&").sorted().joined(separator: "&")
    }

    private func id(_ list: String) -> String {
        String(pages.keys.first { $0.hasPrefix(list) && $0.count >= list.count + 36 }!.dropFirst(list.count).prefix(36))
    }

    /// What the server was asked by `work`, and what came with it.
    private func asks(_ what: String, _ body: String = "", line: UInt = #line, _ work: () async throws -> Void) async throws {
        try await work()
        let last = site.asked.last ?? ""
        XCTAssertEqual(last, what, line: line)
        let sent = site.sent(String(last.split(separator: "?")[0]))
        XCTAssertTrue(body.isEmpty || sent.contains(body), "\(body) in \(sent)", line: line)
    }

    private func refused(line: UInt = #line, _ work: () async throws -> Void) async -> ApiError {
        do {
            try await work()
        } catch let error as ApiError {
            return error
        } catch {
            XCTFail("\(error)", line: line)
        }
        XCTFail("nothing was refused", line: line)
        return ApiError(message: "")
    }

    func testEveryPageIsTheServers() async throws {
        let account = id("/api/views/accounts/"), envelope = id("/api/views/envelope/"), category = id("/api/views/categories/")
        let contact = id("/api/views/contacts/"), entry = id("/api/views/transactions/")
        let known = String(pages.keys.first { $0.hasPrefix("/api/envelopes/") && $0.count == 51 }!.suffix(36))
        try await asks("GET /api/views/home") { _ = try await api.home() }
        try await asks("GET /api/views/envelopes") { _ = try await api.envelopes() }
        try await asks("GET /api/views/envelope/\(envelope)") { _ = try await api.envelope(envelope) }
        try await asks("GET /api/views/envelope/\(envelope)?month=2026-08") { _ = try await api.envelope(envelope, month: "2026-08") }
        try await asks("GET /api/envelopes/\(known)") { _ = try await api.envelopeInfo(known) }
        try await asks("GET /api/views/to-sort") { _ = try await api.toSort() }
        try await asks("GET /api/categories/?kind=expense") {
            let choices = try await api.categoryChoices("expense")
            XCTAssertFalse(choices.contains { $0.label == "Uncategorised" }, "the root is left out")
        }
        try await asks("GET /api/views/accounts") { _ = try await api.accounts() }
        try await asks("GET /api/views/accounts/\(account)") { _ = try await api.account(account) }
        try await asks("GET /api/views/categories?tab=income") { _ = try await api.categories(tab: "income") }
        try await asks("GET /api/views/categories/\(category)?month=2026-08") { _ = try await api.category(category, month: "2026-08") }
        try await asks("GET /api/views/contacts?show=owed") { _ = try await api.contacts(show: "owed") }
        try await asks("GET /api/views/contacts/\(contact)") { _ = try await api.contact(contact) }
        let done = pages.keys.first { $0.contains("/contacts/") && $0.contains("/entries/") }!.split(separator: "/").map(String.init)
        try await asks("GET /api/views/contacts/\(done[3])/entries/\(done[5])") { _ = try await api.contactEntry(done[3], done[5]) }
        site["GET /api/views/opening-form"] = (200, pages.first { $0.key.hasPrefix("/api/views/opening-form") }!.value)
        try await asks("GET /api/views/opening-form?contact_id=\(contact)") { _ = try await api.openingForm(contact) }
        site["GET /api/views/contacts/\(contact)/forgive"] = (200, pages.first { $0.key.contains("/forgive") }!.value)
        try await asks("GET /api/views/contacts/\(contact)/forgive") { _ = try await api.forgiveForm(contact) }
        try await asks("GET /api/views/contacts/\(contact)/forgive?outside=true") { _ = try await api.forgiveForm(contact, outside: true) }
        try await asks("GET /api/views/todo") { _ = try await api.todo() }
        try await asks("GET /api/views/coming-up") { _ = try await api.comingUp() }
        try await asks("GET /api/views/transactions/\(entry)") {
            let read = try await api.entrySeen(entry)
            XCTAssertNil(read.seen, "nothing on the phone to compare it with")
        }
        try await asks("GET /api/views/transaction-filters") { _ = try await api.transactionFilters() }
        try await asks("GET /api/views/entry-form") { _ = try await api.entryForm() }
        try await asks("GET /api/views/account-form?account_id=\(account)") { _ = try await api.accountForm(accountId: account) }
        try await asks("GET /api/views/category-form?root=income") { _ = try await api.categoryForm(nil, root: "income") }
        try await asks("GET /api/tags/") { _ = try await api.tags() }
        try await asks("GET /api/tags/suggestions?payee=DMart") { _ = try await api.tagSuggestions(payee: "DMart") }
        try await asks("GET /api/transactions/payee-suggestions?payee=a") { _ = try await api.payeeSuggestions("a", contactsOnly: false) }
        site["GET /api/profile/"] = (200, Self.profile("INR"))
        try await asks("GET /api/profile/") {
            let profile = try await api.profile()
            XCTAssertEqual(profile.defaultCurrency, "INR")
        }
    }

    func testALongListIsReadOnUntilThereIsEnoughOfIt() async throws {
        let parts = [0, 20].map { pages["/api/views/transactions?limit=20&month=2026-09&offset=\($0)"]! }
        let size = try Api.decoder.decode(TransactionsView.self, from: Data(parts[0].utf8)).rows.count
        site["GET /api/views/transactions?limit=\(ListPages.page)&month=2026-09&offset=0"] = (200, parts[0])
        site["GET /api/views/transactions"] = (200, parts[1])
        let month = try await api.transactions(month: "2026-09")
        XCTAssertEqual(month.rows.count, month.total)
        XCTAssertGreaterThan(month.rows.count, size)
        // A server that says there is more and gives none is not asked for ever.
        var none = try JSONSerialization.jsonObject(with: Data(parts[1].utf8)) as! [String: Any]
        none["rows"] = [Any]()
        site["GET /api/views/transactions"] = (200, String(decoding: try JSONSerialization.data(withJSONObject: none), as: UTF8.self))
        let short = try await api.transactions(month: "2026-09")
        XCTAssertGreaterThanOrEqual(short.rows.count, size)

        let account = pages.first { key, value in
            key.hasPrefix("/api/views/accounts/") && !key.contains("?") && ((try? Api.decoder.decode(AccountView.self, from: Data(value.utf8)))?.entries.isEmpty == false)
        }!
        func part(more: Bool, next: Int) throws -> String {
            var page = try JSONSerialization.jsonObject(with: Data(account.value.utf8)) as! [String: Any]
            page["has_more"] = more
            page["next_offset"] = next
            return String(decoding: try JSONSerialization.data(withJSONObject: page), as: UTF8.self)
        }
        site["GET " + account.key] = (200, try part(more: true, next: 20))
        site["GET " + account.key + "?offset=20"] = (200, try part(more: false, next: 40))
        let once = try Api.decoder.decode(AccountView.self, from: Data(account.value.utf8)).entries.count
        let page = try await api.account(String(account.key.suffix(36)), shown: 40)
        XCTAssertEqual(page.entries.count, once * 2)
        XCTAssertFalse(page.hasMore)
    }

    func testWhatThePersonDoesWithEnvelopesAndEntriesIsDoneByTheServer() async throws {
        for path in ["moves", ""] { site["POST /api/envelopes/" + path] = (200, "{}") }
        site["POST /api/envelopes/fill"] = (200, "[{}]")
        try await asks("POST /api/envelopes/moves", #""amount":"5""#) { try await api.moveEnvelopeMoney(EnvelopeMoveBody(fromEnvelopeId: nil, toEnvelopeId: "e", amount: "5")) }
        try await asks("POST /api/envelopes/fill", #""e":"5""#) { try await api.fillEnvelopes(["e": "5"]) }
        try await asks("POST /api/envelopes/", "Food") { try await api.newEnvelope(NewEnvelope(name: "Food")) }
        site["PATCH /api/envelopes/e"] = (200, "{}")
        try await asks("PATCH /api/envelopes/e", "Meals") { try await api.updateEnvelope("e", CategoryUpdate(name: "Meals")) }
        site["POST /api/envelopes/e/merge"] = (200, """
        {"source": "A", "into": "B", "balance_moved": "1", "into_balance": "2", "balance_after": "3", "entries_moved": 1, "fills_moved": 0}
        """)
        try await asks("POST /api/envelopes/e/merge?dry_run=true", #""into":"f""#) {
            let merge = try await api.envelopeMerge("e", into: "f")
            XCTAssertEqual(merge.balanceAfter, "3")
        }
        try await asks("POST /api/envelopes/e/merge") { try await api.mergeEnvelope("e", into: "f") }
        site["DELETE /api/envelopes/e"] = (200, #"{"outcome": "closed"}"#)
        try await asks("DELETE /api/envelopes/e") {
            let gone = try await api.deleteEnvelope("e")
            XCTAssertEqual(gone.outcome, "closed")
        }

        site["PUT /api/transactions/t/categories"] = (200, "{}")
        try await asks("PUT /api/transactions/t/categories", #""category_id":"c""#) { try await api.setEntryCategories("t", [SplitPart(id: "c", amount: "5")]) }
        site["PUT /api/envelopes/entries/t"] = (200, "{}")
        try await asks("PUT /api/envelopes/entries/t", #""envelope_id":"e""#) { try await api.setEntryEnvelopes("t", [SplitPart(id: "e", amount: "5")]) }
        site["DELETE /api/transactions/t"] = (204, "")
        try await asks("DELETE /api/transactions/t") { try await api.deleteEntry("t") }
        let form = EntryForm(kind: "expense", date: "2026-09-10", payee: "Taj", comment: nil, rows: [EntryRow(choice: "a", side: "credit", amount: "5")])
        site["POST /api/entries"] = (200, #"{"transaction_id": "t", "recorded": "Recorded"}"#)
        site["PUT /api/entries/t"] = site["POST /api/entries"]
        try await asks("POST /api/entries", "Taj") { try await api.save(form) }
        try await asks("PUT /api/entries/t", "Taj") { try await api.update("t", form) }
        site["POST /api/views/entry-share-preview"] = (200, #"{"kind": "expense"}"#)
        try await asks("POST /api/views/entry-share-preview", "Taj") {
            _ = try await api.sharePreview(SharePreviewAsk(total: "5", date: "2026-09-10", payee: "Taj", share: Share(kind: "expense", contacts: [])))
        }
    }

    func testWhatThePersonDoesWithContactsIsDoneByTheServer() async throws {
        for path in ["", "p/archive", "p/opening-balance", "p/forgive", "p/settlements", "p/entries/t/reverse"] { site["POST /api/contacts/" + path] = (200, "{}") }
        let opening = OpeningBalance(direction: "receivable", amount: "5", date: "2026-09-10")
        try await asks("POST /api/contacts/", "Asha") { try await api.addContact(ContactWrite(name: "Asha", phone: "", email: "", notes: "", opening: opening)) }
        site["PATCH /api/contacts/p"] = (200, "{}")
        try await asks("PATCH /api/contacts/p", "Ash") { try await api.updateContact("p", ContactChange(name: "Ash")) }
        try await asks("POST /api/contacts/p/archive") { try await api.contactAction("p", "archive") }
        site["DELETE /api/contacts/p"] = (200, #"{"outcome": "archived"}"#)
        try await asks("DELETE /api/contacts/p") {
            let outcome = try await api.removeContact("p")
            XCTAssertEqual(outcome, "archived")
        }
        try await asks("POST /api/contacts/p/opening-balance", "receivable") { try await api.addOpening("p", opening) }
        site["PATCH /api/transfers/t"] = (200, "{}")
        try await asks("PATCH /api/transfers/t", #""amount":"6""#) { try await api.updateOpening("t", OpeningChange(amount: "6")) }
        try await asks("POST /api/contacts/p/forgive", "receivable") {
            try await api.forgive("p", Forgive(direction: "receivable", amount: "5", categoryId: nil, date: "2026-09-10"))
        }
        try await asks("POST /api/contacts/p/settlements", "received") { try await api.settle("p", theyPay: true, amount: "5", accountId: "a") }
        try await asks("POST /api/contacts/p/settlements", "sent") { try await api.settle("p", theyPay: false, amount: "5", accountId: "a") }
        try await asks("POST /api/contacts/p/entries/t/reverse") { try await api.reverseEntry("p", "t") }
    }

    func testWhatThePersonDoesWithTheRestIsDoneByTheServer() async throws {
        for path in ["accounts/", "accounts/a/close", "accounts/a/reopen", "categories/", "categories/c/reopen"] { site["POST /api/" + path] = (200, "{}") }
        try await asks("POST /api/accounts/", "assets.cash") { try await api.newAccount(NewAccount(name: "HDFC", type: "assets.cash", balance: "", statementDay: nil, dueDay: nil)) }
        site["PATCH /api/accounts/a"] = (200, "{}")
        try await asks("PATCH /api/accounts/a", "Axis") { try await api.updateAccount("a", AccountUpdate(name: "Axis")) }
        try await asks("POST /api/accounts/a/close") { try await api.accountAction("a", "close") }
        try await asks("POST /api/accounts/a/reopen") { try await api.accountAction("a", "reopen") }
        site["DELETE /api/accounts/a"] = (204, "")
        try await asks("DELETE /api/accounts/a") { try await api.deleteAccount("a") }

        try await asks("POST /api/categories/", "utensils") { try await api.newCategory(NewCategory(name: "Food", kind: "expense", icon: "utensils")) }
        site["PATCH /api/categories/c"] = (200, "{}")
        try await asks("PATCH /api/categories/c", #""tint":null"#) { try await api.updateCategory("c", CategoryUpdate(name: "Meals", sendsTint: true)) }
        try await asks("PATCH /api/categories/c", #""tint":"red""#) { try await api.updateCategory("c", CategoryUpdate(tint: "red", sendsTint: true)) }
        site["POST /api/categories/c/delete"] = (200, #"{"outcome": "deleted"}"#)
        try await asks("POST /api/categories/c/delete") {
            let gone = try await api.deleteCategory("c")
            XCTAssertEqual(gone.outcome, "deleted")
        }
        try await asks("POST /api/categories/c/reopen") { try await api.reopenCategory("c") }

        site["PATCH /api/tags/fod"] = (200, #"{"tag": "food", "uses": 1, "last_used": "2026-09-10"}"#)
        try await asks("PATCH /api/tags/fod", "Food") {
            let name = try await api.renameTag("fod", to: "Food")
            XCTAssertEqual(name, "food")
        }
        site["DELETE /api/tags/food"] = (204, "")
        try await asks("DELETE /api/tags/food") { try await api.deleteTag("food") }
        site["PATCH /api/profile/"] = (200, Self.profile("KWD"))
        try await asks("PATCH /api/profile/", "KWD") {
            let profile = try await api.updateProfile(ProfileUpdate(defaultCurrency: "KWD"))
            XCTAssertEqual(profile.defaultCurrency, "KWD")
        }
    }

    func testNothingChangedAsksForNothing() async throws {
        try await api.updateEnvelope("e", CategoryUpdate())
        try await api.updateCategory("c", CategoryUpdate())
        try await api.updateContact("p", ContactChange())
        try await api.updateOpening("t", OpeningChange())
        try await api.updateAccount("a", AccountUpdate())
        XCTAssertEqual(site.asked, [])
    }

    func testFilesComeFromTheServerAndGoToIt() async throws {
        site["GET /api/export"] = (200, "date,payee")
        let (name, file) = try await api.export("csv")
        XCTAssertTrue(name.hasSuffix(".csv"))
        XCTAssertEqual(file, Data("date,payee".utf8))
        site["GET /api/backup"] = (409, #"{"detail": "Not now."}"#)
        let notNow = await refused { _ = try await api.backup() }
        XCTAssertEqual(notNow.message, "Not now.")
        site["POST /api/import"] = (200, #"{"errors": [], "warnings": [], "new_accounts": [], "new_categories": [], "transactions": 2}"#)
        try await asks("POST /api/import?dry_run=true", "a.csv") {
            let found = try await api.importFile(name: "a.csv", file: Data("date".utf8), dryRun: true)
            XCTAssertEqual(found.transactions, 2)
        }
        site["POST /api/restore"] = (200, """
        {"errors": [], "accounts": 3, "categories": 0, "contacts": 0, "transactions": 0, "recurring_left_out": 0, "tags": 0}
        """)
        try await asks("POST /api/restore?dry_run=false") {
            let done = try await api.restoreFile(name: "a.json", file: Data("{}".utf8), dryRun: false)
            XCTAssertEqual(done.accounts, 3)
        }
        site.gone = true
        let away = await refused { try await api.deleteTag("food") }
        XCTAssertTrue(away.offline)
        let kept = await refused { _ = try await api.toSort() }
        XCTAssertEqual(kept.message, "You're offline, and this page hasn't been opened on this phone yet.")
    }

    func testWhatTheServerRefusesIsSaidInItsWords() async {
        func said(_ status: Int, _ body: String) async -> ApiError {
            site["GET /api/views/todo"] = (status, body)
            return await refused { _ = try await api.todo() }
        }
        var error = await said(429, #"{"detail": "Too many."}"#)
        XCTAssertEqual(error.localizedDescription, "Too many.")
        error = await said(400, #"{"detail": {"message": "No.", "code": "mixed"}}"#)
        XCTAssertEqual(error.code, "mixed")
        error = await said(400, #"{"detail": {}}"#)
        XCTAssertEqual(error.message, "Something went wrong.")
        error = await said(422, #"{"detail": [{"msg": "Enter a date."}]}"#)
        XCTAssertEqual(error.message, "Enter a date.")
        error = await said(500, "<html>")
        XCTAssertEqual(error.message, "finode is having trouble. Please try again.")
        error = await said(400, "{}")
        XCTAssertEqual(error.message, "Something went wrong.")
        error = await said(200, "[]")
        XCTAssertEqual(error.message, "finode answered in a way this app doesn't understand. Please update the app.")
        site["GET /api/auth/session"] = (200, "[]")
        error = await refused { _ = try await api.session() }
        XCTAssertEqual(error.message, "finode answered in a way this app doesn't understand. Please update the app.")
        site["GET /api/auth/two-step"] = (200, "[]")
        error = await refused { _ = try await api.twoStep() }
        XCTAssertEqual(error.message, "finode answered in a way this app doesn't understand. Please update the app.")
        site["GET /api/sync"] = (200, "[]")
        error = await refused { try await api.refreshBooks() }
        XCTAssertEqual(error.message, "finode answered in a way this app doesn't understand. Please update the app.")
    }

    func testAPageReadBeforeOpensWithoutANetworkAndOldCopiesGo() async throws {
        let none = await savedCopy { try await api.todo() }
        XCTAssertNil(none, "not saved yet")
        _ = try await api.todo()
        site.gone = true
        _ = try await api.todo()
        let kept = await savedCopy { try await api.todo() }
        XCTAssertNotNil(kept)
        let cache = ViewCache(), key = site.address + "/api/views/todo"
        cache.forget(before: Date(timeIntervalSinceNow: -60))
        XCTAssertNotNil(cache.read(key))
        cache.forget(before: Date(timeIntervalSinceNow: 60))
        XCTAssertNil(cache.read(key))
        await api.forgetOldCopies() // no books yet: every copy is still needed
        await Prefetch.run(api) // nothing to reach: left alone
        XCTAssertTrue(signedIn)
    }

    func testASignInIsRenewedWhenItRanOutOnce() async throws {
        site.refuse = "a."
        site["POST /api/auth/token/refresh"] = (200, Site.pair(access: "b"))
        _ = try await api.todo()
        XCTAssertTrue(TokenStore().load()!.accessToken.hasPrefix("b."))
        XCTAssertEqual(site.asked, ["GET /api/views/todo", "POST /api/auth/token/refresh", "GET /api/views/todo"])

        // A server in trouble is not a refusal: the person stays signed in.
        site.refuse = "b."
        site["POST /api/auth/token/refresh"] = (503, "{}")
        _ = await refused { _ = try await api.toSort() }
        XCTAssertNotNil(TokenStore().load())

        site["POST /api/auth/token/refresh"] = (401, "{}")
        let ended = await refused { _ = try await api.toSort() }
        XCTAssertEqual(ended.message, "Your session has ended. Please sign in again.")
        XCTAssertNil(TokenStore().load())
        let out = await refused { _ = try await api.toSort() }
        XCTAssertEqual(out.message, "Please sign in again.")
    }

    func testAfterTheAccountIsDeletedNothingStaysAndOtherwiseEverythingDoes() async throws {
        _ = try await api.todo()
        site["POST /api/auth/token/refresh"] = (200, Site.pair(access: "b"))
        await api.leaveIfDeleted()
        XCTAssertTrue(TokenStore().load()!.accessToken.hasPrefix("b."))
        site.gone = true
        await api.leaveIfDeleted()
        XCTAssertNotNil(TokenStore().load())
        site.gone = false
        site["POST /api/auth/token/refresh"] = (401, "{}")
        await api.leaveIfDeleted()
        XCTAssertNil(TokenStore().load())
        XCTAssertNil(ViewCache().read(site.address + "/api/views/todo"))
        let before = site.asked.count
        await api.leaveIfDeleted() // nobody is signed in: nothing to ask
        XCTAssertEqual(site.asked.count, before)
    }

    func testASignInThatCannotBeUnderstoodOrFinishedIsSaid() async throws {
        TokenStore().clear()
        site["POST /api/auth/token"] = (200, "{}")
        let odd = await refused { _ = try await api.signIn(email: "asha@example.com", password: "secret") }
        XCTAssertEqual(odd.message, "Sign-in is currently unavailable. Please try again later.")
        let form = SignUpBody(email: "asha@example.com", password: "secret", confirmPassword: "secret", inviteCode: "", accept: false)
        site["POST /api/auth/token/sign-up"] = (201, "{}")
        let up = await refused { _ = try await api.signUp(form) }
        XCTAssertEqual(up.message, "Sign-up is currently unavailable. Please try again later.")
        site["POST /api/auth/token/sign-up"] = (403, #"{"detail": "Not now."}"#)
        let no = await refused { _ = try await api.signUp(form) }
        XCTAssertEqual(no.message, "Not now.")
        site["GET /api/auth/options"] = (500, "{}")
        let offered = await api.options()
        XCTAssertFalse(offered.signupEnabled)
        // Nothing waits to be picked between.
        let behind = await refused { _ = try await api.leftBehind(phones: true) }
        XCTAssertEqual(behind.message, "Something went wrong.")
        let keep = await refused { try await api.keep(phones: true) }
        XCTAssertEqual(keep.message, "Something went wrong.")
        await api.keepNeither()
        let stop = await refused { try await api.stopSync() }
        XCTAssertEqual(stop.message, "Your books aren't on this phone yet. Try again once they are.")
    }

    func testAnInvitedPersonIsSignedInAtOnce() async throws {
        site["GET /api/sync"] = nil
        TokenStore().clear()
        site["POST /api/auth/token/sign-up"] = (201, #"{"signed_in": true, "session": \#(Site.pair())}"#)
        let outcome = try await api.signUp(SignUpBody(email: "asha@example.com", password: "secret", confirmPassword: "secret", inviteCode: "FRIEND", accept: true))
        XCTAssertEqual(outcome, .signedIn)
        XCTAssertNotNil(TokenStore().load())
    }

    func testACrashIsToldWithoutWhoSaysSo() async throws {
        site["POST /api/crashes"] = (204, "")
        let crash = CrashReport(version: "1.0", system: "iOS 27", device: "iPhone", error: "SIGTRAP", places: ["App.swift:1"])
        try await asks("POST /api/crashes", "SIGTRAP") { try await api.crashed(crash) }
        XCTAssertNil(site.lastBy)
        site["POST /api/crashes"] = (429, #"{"detail": "Too many."}"#)
        let many = await refused { try await api.crashed(crash) }
        XCTAssertEqual(many.message, "Too many.")
    }

    func testAPageOnTheWebIsAtTheSameAddress() {
        XCTAssertEqual(api.web("/profile/data", row: "delete-account").absoluteString, site.address + "/profile/data#delete-account")
        XCTAssertEqual(api.web("/help").absoluteString, site.address + "/help")
    }
}
