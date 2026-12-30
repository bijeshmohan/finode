import XCTest
@testable import Finode

private let tea = "11111111-1111-4111-8111-111111111111"

/// The way to the server: may fail before a change arrives, or after it was made.
private final class Wire: @unchecked Sendable {
    let server: Server
    var cut = false
    var loseAnswer = false
    var unread = false
    /// The server takes only newer versions of the app.
    var tooOld = false
    var sent: [SyncSend] = []
    init(_ server: Server) { self.server = server }

    func read(_ epoch: String?, _ after: Int) throws -> SyncPage {
        if tooOld { throw ApiError(message: "Update finode to go on syncing.", status: 426, code: "app-too-old") }
        if cut || unread { throw ApiError(message: "no network", offline: true) }
        return try server.answer(epoch, after)
    }

    func send(_ change: SyncSend) throws -> SyncSent {
        if tooOld { throw ApiError(message: "Update finode to go on syncing.", status: 426, code: "app-too-old") }
        if cut { throw ApiError(message: "no network", offline: true) }
        // As it goes over the wire.
        let answer = try server.take(try Api.decoder.decode(SyncSend.self, from: Api.encoder.encode(change)))
        sent.append(change)
        if loseAnswer { throw ApiError(message: "no answer", offline: true) }
        return answer
    }
}

private final class Phone {
    let shelf = MemoryShelf()
    let wire: Wire
    var copy: Copy
    var superseded = 0
    let watch: Watch

    /// What time it is on the phone.
    final class Watch: @unchecked Sendable {
        var now = Date(timeIntervalSince1970: 1_788_000_000)
        /// Up to this many seconds are added at random.
        var wanders = 0
        var dice = Dice(state: 1)
        func read() -> Date { wanders == 0 ? now : now.addingTimeInterval(Double(dice.upTo(wanders))) }
    }

    init(_ server: Server, wanders: Int = 0) {
        let watch = Watch()
        watch.wanders = wanders
        self.watch = watch
        wire = Wire(server)
        copy = Phone.open(shelf, wire, watch)
    }

    private static func open(_ shelf: MemoryShelf, _ wire: Wire, _ watch: Watch) -> Copy {
        Copy(shelf: shelf, phoneDay: { CalendarDay("2026-09-10")! }, clock: { watch.read() },
             fetch: { try wire.read($0, $1) }, send: { try wire.send($0) })
    }

    /// The app is closed and opened again.
    func restart() async {
        copy = Phone.open(shelf, wire, watch)
        _ = await copy.pages()
    }

    func make(_ actions: Action..., seen: String? = nil) async throws {
        let made = try await copy.make(actions, seen: seen)
        XCTAssertTrue(made)
    }

    func title(_ id: String) async -> String? { await copy.pages()?.entries.entry(id)?.row.title }
    func waiting() async -> [Waiting] { await copy.waiting }
    func stuck() async -> [Waiting] { await copy.waiting.stuck }

    @discardableResult
    func sync() async -> Bool { (try? await copy.sync()) != nil }

    func told() async throws -> String {
        let pages = await copy.pages()
        var text = ""
        dump(try XCTUnwrap(pages).accounts.accounts(), to: &text)
        dump(try XCTUnwrap(pages).lists.transactions(), to: &text)
        return text
    }
}

/// The same numbers every time.
private struct Dice: RandomNumberGenerator {
    var state: UInt64
    mutating func next() -> UInt64 {
        state &+= 0x9E37_79B9_7F4A_7C15
        var z = state
        z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
        z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
        return z ^ (z >> 31)
    }
    mutating func upTo(_ n: Int) -> Int { Int.random(in: 0..<n, using: &self) }
}

/// What is done on a phone: there at once, sent once, and never lost or laid over someone else's change.
final class CopyWaitingTests: XCTestCase {
    private var server: Server!
    private var rows: Rows!

    override func setUpWithError() throws {
        server = try Server()
        rows = server.books()
    }

    private func phone() async -> Phone {
        let phone = Phone(server)
        await phone.sync()
        return phone
    }

    private func account(_ name: String) -> String { rows.accounts.first { $0.name == name && $0.contactId == nil && $0.systemKey == nil }!.id }
    private func envelope(_ name: String) -> String { rows.envelopes.first { $0.name == name }!.id }
    private func payee(_ id: String) -> String? { server.books().entries.first { $0.id == id }?.payee }

    private func spent(_ amount: String, _ payee: String = "Tea", from: String = "HDFC") -> EntryForm {
        EntryForm(kind: "expense", date: "2026-09-10", payee: payee, comment: nil,
                  rows: [EntryRow(choice: account("Food"), side: "debit", amount: amount), EntryRow(choice: account(from), side: "credit", amount: amount)])
    }

    private func lent(_ to: String, _ amount: String) -> EntryForm {
        EntryForm(kind: "transfer", date: "2026-09-10", payee: nil, comment: nil,
                  rows: [EntryRow(choice: to, side: "debit", amount: amount), EntryRow(choice: account("HDFC"), side: "credit", amount: amount)])
    }

    /// A bill paid from HDFC and halved with someone.
    private func shared(_ with: String, _ amount: String) -> EntryForm {
        EntryForm(kind: "expense", date: "2026-09-10", payee: "Dinner", comment: nil,
                  rows: [EntryRow(choice: account("HDFC"), side: "credit", amount: amount)], total: amount,
                  share: Share(kind: "expense", method: "equal", contacts: [ShareContact(contactId: with)]))
    }

    private func into(_ name: String, _ amount: String) -> MoveForm { MoveForm(date: "2026-09-10", toEnvelopeId: envelope(name), amount: amount) }

    func testAnEntryMadeWithNoNetworkIsThereAtOnceAndSurvivesTheAppClosing() async throws {
        let phone = await phone()
        phone.wire.cut = true
        try await phone.make(.record(id: tea, form: spent("120")))
        try await phone.make(.envelopes(id: tea, basedOn: 0, parts: [EnvelopePartBody(envelopeId: envelope("Shop"), amount: "100")]))
        let failed = await phone.sync()
        XCTAssertFalse(failed)
        await phone.restart()
        let title = await phone.title(tea), count = await phone.waiting().count
        XCTAssertEqual(title, "Tea")
        XCTAssertEqual(count, 2)
        XCTAssertNil(payee(tea))

        phone.wire.cut = false
        await phone.sync()
        let left = await phone.waiting()
        XCTAssertEqual(left, [])
        XCTAssertEqual(phone.shelf.kept, [])
        let mine = try await phone.told(), fresh = try await self.phone().told()
        XCTAssertEqual(mine, fresh)
        XCTAssertEqual(payee(tea), "Tea")
    }

    /// Scrolling down an account, then a delete (2026-12-24): the page kept the part it had read before, so a deleted
    /// entry stayed listed and others were listed twice.
    func testAnAccountReadFurtherDownListsNothingDeletedAndNothingTwice() async throws {
        let phone = await phone()
        for i in 0..<60 {
            let form = EntryForm(kind: "expense", date: "2026-09-\(String(format: "%02d", 10 - i / 10))", payee: "Tea \(i)", comment: nil,
                                 rows: spent("10").rows)
            try await phone.make(.record(id: newId(), form: form))
        }
        let hdfc = account("HDFC")
        func read(_ offset: Int = 0, _ shown: Int = 0) async throws -> AccountView {
            let pages = await phone.copy.pages()
            return try XCTUnwrap(pages?.accounts.account(hdfc, offset: offset, shown: shown))
        }
        let first = try await read(), second = try await read(first.nextOffset)
        XCTAssertTrue(first.hasMore)
        let shown = first.nextOffset + AccountPages.page
        let both = try await read(0, shown)
        XCTAssertEqual(both.entries.map(\.id), (first.entries + second.entries).map(\.id))
        XCTAssertEqual(both.nextOffset, second.nextOffset)
        XCTAssertEqual(both.hasMore, second.hasMore)

        // One from the first part, which moves where that part ends, and one from the part after it.
        let gone = [first.entries[0].id, second.entries[0].id]
        for id in gone { try await phone.make(.delete(id: id, basedOn: 0)) }
        let left = try await read(0, shown).entries.map(\.id)
        XCTAssertTrue(Set(left).isDisjoint(with: gone))
        XCTAssertEqual(Set(left).count, left.count)
        XCTAssertTrue(Set(left).isSuperset(of: Set(both.entries.map(\.id)).subtracting(gone)))

        // The month's list reads as far down the same way.
        let pages = await phone.copy.pages()
        let month = try XCTUnwrap(pages).lists.transactions(month: "2026-09", limit: shown)
        let ids = month.rows.map(\.id)
        XCTAssertGreaterThanOrEqual(ids.count, shown)
        XCTAssertLessThanOrEqual(ids.count, month.total)
        XCTAssertTrue(Set(ids).isDisjoint(with: gone))
        XCTAssertEqual(Set(ids).count, ids.count)
    }

    func testAChangeWhoseAnswerWasLostIsMadeOnce() async throws {
        let phone = await phone()
        phone.wire.loseAnswer = true
        try await phone.make(.move(id: tea, move: into("Home", "10")))
        await phone.sync()
        phone.wire.loseAnswer = false
        await phone.sync()
        XCTAssertEqual(phone.wire.sent.count, 2)
        XCTAssertEqual(server.receipts.count, 1)
        XCTAssertEqual(server.books().moves.filter { $0.id == tea }.count, 1)
    }

    func testWhatTheRulesRefuseChangesNothing() async throws {
        let phone = await phone()
        do {
            try await phone.make(.move(id: tea, move: into("Home", "10")), .move(id: newId(), move: into("Spare", "10")))
            XCTFail("the envelope is closed")
        } catch let refusal as Refused { XCTAssertTrue(refusal.message.contains("closed")) }
        let left = await phone.waiting()
        XCTAssertEqual(left, [])
    }

    func testTheLaterOfTwoChangesStandsWhicheverArrivesLastAndNobodyIsAsked() async throws {
        for mine in [true, false] {
            let id = mine ? tea : newId()
            let one = await phone(), two = await phone()
            try await one.make(.record(id: id, form: spent("120")))
            await one.sync()
            await two.sync()
            two.wire.cut = true
            two.watch.now += mine ? 60 : 10
            try await two.make(.change(id: id, basedOn: 0, form: spent("130", "Mine")))
            try await two.make(.categories(id: id, basedOn: 0, parts: [CategoryPartBody(categoryId: account("Food"), amount: "50")]))
            one.watch.now += 30
            try await one.make(.change(id: id, basedOn: 0, form: spent("140", "Theirs")))
            await one.sync()
            two.wire.cut = false
            await two.sync()
            let left = await two.waiting(), title = await two.title(id)
            XCTAssertEqual(left, [])
            XCTAssertEqual(title, mine ? "Mine" : "Theirs")
            XCTAssertEqual(payee(id), mine ? "Mine" : "Theirs")
        }
    }

    func testWhatAnOlderAppAskedAboutIsSentForTheServerToSettle() async throws {
        let phone = await phone()
        phone.wire.cut = true
        try await phone.make(.record(id: tea, form: spent("120")))
        phone.shelf.kept[0].stuck = Stuck()
        await phone.restart()
        phone.wire.cut = false
        await phone.sync()
        XCTAssertEqual(payee(tea), "Tea")
    }

    func testWhatIsChangedAfterSeeingTheLastChangeStandsWhateverTheClockSays() async throws {
        let one = await phone(), two = await phone()
        try await two.make(.record(id: tea, form: spent("120")))
        try await two.make(.change(id: tea, basedOn: 0, form: spent("121")))
        let own = await two.copy.seen(tea)
        await two.sync()
        await two.sync()
        try await two.make(.change(id: tea, basedOn: 0, form: spent("122", "Mine")), seen: own)
        await two.sync()
        let left = await two.waiting()
        XCTAssertEqual(left, [], "one's own change is no clash")

        let open = await two.copy.seen(tea)
        await one.sync()
        one.watch.now += 60
        try await one.make(.change(id: tea, basedOn: 0, form: spent("140", "Theirs")))
        await one.sync()
        await two.sync()
        try await two.make(.change(id: tea, basedOn: 0, form: spent("130", "Mine")), seen: open)
        await two.sync()
        XCTAssertEqual(payee(tea), "Theirs")
        // Changed again, now looking at theirs.
        try await two.make(.change(id: tea, basedOn: 0, form: spent("150", "Both")))
        await two.sync()
        XCTAssertEqual(payee(tea), "Both")
    }

    func testAnEntryDeletedElsewhereIsBackWhenItWasChangedAfterThat() async throws {
        for later in [true, false] {
            let id = later ? tea : newId()
            let one = await phone(), two = await phone()
            try await one.make(.record(id: id, form: spent("120")))
            await one.sync()
            await two.sync()
            one.watch.now += 30
            try await one.make(.delete(id: id, basedOn: 0))
            await one.sync()
            two.watch.now += later ? 60 : 10
            try await two.make(.change(id: id, basedOn: 0, form: spent("130", "Mine")))
            await two.sync()
            let left = await two.waiting(), title = await two.title(id)
            XCTAssertEqual(left, [])
            XCTAssertEqual(title, later ? "Mine" : nil)
            XCTAssertEqual(payee(id), later ? "Mine" : nil)
        }
    }

    func testErasedBooksKeepWhatWasRecordedHere() async throws {
        let phone = await phone()
        let old = rows.entries.first { $0.payee == "DMart" }!.id
        phone.wire.cut = true
        try await phone.make(.record(id: tea, form: spent("120")), .change(id: tea, basedOn: 0, form: spent("121")))
        try await phone.make(.change(id: old, basedOn: 0, form: spent("5000", from: "Visa")))
        phone.wire.cut = false
        server.epoch = "two"
        await phone.sync()
        await phone.sync()
        let left = await phone.waiting()
        XCTAssertEqual(left, [])
        XCTAssertEqual(server.books().lines.first { $0.transactionId == tea }?.amount, "121.00")
        XCTAssertEqual(server.books().lines.first { $0.transactionId == old }?.amount, "5000.00")
    }

    private let axis = "22222222-2222-4222-8222-222222222222"
    private func bank(_ name: String, _ holds: String = "100", id: String? = nil) -> Action {
        .books(.addAccount(id: id ?? axis, date: "2026-09-10", entryId: newId(), openingId: "unused",
                           account: NewAccount(name: name, type: "assets.cash", balance: holds, statementDay: nil, dueDay: nil)))
    }
    private func holds(_ phone: Phone) async -> String? { await phone.copy.pages()?.books.account(axis)?.balance }

    func testAnAccountACategoryAndAnEnvelopeAddedWithNoNetworkCanBeUsedAtOnce() async throws {
        let phone = await phone()
        let gym = newId(), health = newId()
        phone.wire.cut = true
        try await phone.make(bank("Axis"))
        try await phone.make(.books(.addCategory(id: gym, category: NewCategory(name: "Gym", kind: "expense", icon: "dumbbell"))))
        try await phone.make(.books(.addEnvelope(id: health, envelope: NewEnvelope(name: "Health"))))
        try await phone.make(.move(id: newId(), move: MoveForm(date: "2026-09-10", toEnvelopeId: health, amount: "50")))
        let form = EntryForm(kind: "expense", date: "2026-09-10", payee: "Tea", comment: nil,
                             rows: [EntryRow(choice: gym, side: "debit", amount: "40"), EntryRow(choice: axis, side: "credit", amount: "40")],
                             envelopes: [EnvelopePartBody(envelopeId: health, amount: "40")])
        try await phone.make(.record(id: tea, form: form))
        let failed = await phone.sync()
        XCTAssertFalse(failed)
        await phone.restart()
        let held = await holds(phone), merge = await phone.copy.pages()?.books.merge(health, into: envelope("Home"))
        XCTAssertEqual(held, "60.00")
        XCTAssertEqual(merge?.balanceMoved, "10.00")

        phone.wire.cut = false
        await phone.sync()
        let left = await phone.waiting(), fresh = await holds(await self.phone())
        XCTAssertEqual(left, [])
        XCTAssertEqual(fresh, "60.00")
    }

    /// Someone new, money lent, a bill shared and what is owed settled in part, all before the server has heard of any.
    func testEverythingDoneWithAContactWorksWithNoNetwork() async throws {
        let phone = await phone()
        let (gita, loan, bill) = (newId(), newId(), newId())
        phone.wire.cut = true
        try await phone.make(.contacts(.add(id: gita, contact: NewContact(name: "Gita", phone: "98"))),
                             .contacts(.open(id: newId(), contactId: gita, openingId: "unused",
                                           opening: OpeningBalance(direction: "payable", amount: "30", date: "2026-09-01"))))
        try await phone.make(.record(id: loan, form: lent(gita, "100")))
        try await phone.make(.record(id: bill, form: shared(gita, "50.01")))
        let paid = Settlement(direction: "received", amount: "20", date: "2026-09-10", accountId: account("HDFC"))
        try await phone.make(.contacts(.settle(id: newId(), contactId: gita, settlement: paid)))
        try await phone.make(.contacts(.change(id: gita, change: ContactChange(name: "Gita K", phone: ""))))
        let failed = await phone.sync()
        XCTAssertFalse(failed)
        await phone.restart()
        // 100 lent and 25 of the bill, less the 30 owed to her (evened out) and the 20 she paid back.
        let pages = await phone.copy.pages(), contact = try XCTUnwrap(pages?.contacts.contact(gita))
        XCTAssertEqual(contact.net, "75.00")
        XCTAssertEqual(contact.name, "Gita K")
        XCTAssertNil(contact.phone)
        XCTAssertEqual(pages?.dealings.forgive(gita, outside: false)?.owed, "75.00")
        do {
            try await phone.make(.delete(id: loan, basedOn: 0))
            XCTFail("part of it was paid back")
        } catch is Refused {}
        try await phone.make(.delete(id: bill, basedOn: 0))
        let less = await phone.copy.pages()?.contacts.contact(gita)?.net
        XCTAssertEqual(less, "50.00")

        phone.wire.cut = false
        await phone.sync()
        let left = await phone.waiting(), fresh = await self.phone().copy.pages()?.contacts.contact(gita)?.net
        XCTAssertEqual(left, [])
        XCTAssertEqual(fresh, "50.00")
    }

    /// A phone that never syncs: books of its own, whole after every start, that ask nothing of the server.
    func testBooksThatOnlyThePhoneHasNeedNoServer() async throws {
        let phone = Phone(server)
        phone.wire.cut = true
        let none = await phone.copy.own, begun = try await phone.copy.begin(currency: "USD"), again = try await phone.copy.begin(currency: "INR")
        XCTAssertEqual([none, begun, again], [false, true, false])
        // As the server makes them for someone new.
        func told(_ rows: Rows) -> Set<[String?]> {
            let names = Dictionary(uniqueKeysWithValues: rows.accounts.map { ($0.id, $0.name) })
            return Set(rows.accounts.map { [$0.name, $0.details, $0.parentId.flatMap { names[$0] }, $0.systemKey, $0.type] }
                + rows.envelopes.map { [$0.name, $0.details, $0.systemKey] })
        }
        func kept() throws -> Rows { try Tables().with(XCTUnwrap(phone.shelf.stored).rows, without: []).rows }
        let new = try Tables().with(workedRows(workedExample("new-contact")), without: []).rows
        XCTAssertEqual(told(new), told(try kept()))

        let (gita, food, bill) = (newId(), newId(), newId())
        try await phone.make(bank("Axis"))
        try await phone.make(.books(.addCategory(id: food, category: NewCategory(name: "Food", kind: "expense", icon: "utensils"))),
                             .contacts(.add(id: gita, contact: NewContact(name: "Gita"))))
        func paid(_ amount: String, _ payee: String) -> EntryForm {
            EntryForm(kind: "expense", date: "2026-09-10", payee: payee, comment: nil,
                      rows: [EntryRow(choice: food, side: "debit", amount: amount), EntryRow(choice: axis, side: "credit", amount: amount)])
        }
        var dinner = paid("30", "Dinner")
        dinner.total = "30"
        dinner.share = Share(kind: "expense", method: "equal", contacts: [ShareContact(contactId: gita)])
        try await phone.make(.record(id: bill, form: dinner))
        try await phone.make(.delete(id: bill, basedOn: 0))
        try await phone.make(.record(id: tea, form: paid("40.50", "Tea")))
        for change in [ProfileUpdate(firstName: " Asha ", lastName: "Rao", defaultCurrency: "EUR"),
                       ProfileUpdate(lastName: " ", accountTypeOrder: AccountTypes.all.reversed())] {
            try await phone.make(.books(.settings(change)))
        }
        do {
            try await phone.make(.books(.settings(ProfileUpdate(firstName: String(repeating: "a", count: 41)))))
            XCTFail("the name is too long")
        } catch is Refused {}
        let before = try await phone.told()
        await phone.restart()
        let synced = await phone.sync(), own = await phone.copy.own, after = try await phone.told()
        XCTAssertEqual([synced, own], [true, true])
        XCTAssertEqual(before, after)
        let held = await holds(phone), owed = await phone.copy.pages()?.contacts.contact(gita)?.net, left = await phone.waiting()
        XCTAssertEqual(held, "59.50")
        XCTAssertEqual(owed, "0.00")
        let pages = await phone.copy.pages(), settings = try XCTUnwrap(pages).profile
        XCTAssertEqual([settings.defaultCurrency, settings.firstName, settings.lastName], ["EUR", "Asha", nil])
        XCTAssertEqual(settings.accountTypeOrder, AccountTypes.all.reversed())
        XCTAssertEqual(left, [])
        XCTAssertTrue(phone.wire.sent.isEmpty)
        let gone: Set = ["splits", "shares", "obligations", "dealings"]
        XCTAssertFalse(phone.shelf.stored!.rows.contains { gone.contains($0.table) }, "nothing of what was deleted stays")
        do {
            try await phone.make(.contacts(.add(id: newId(), contact: NewContact(name: "gita"))))
            XCTFail("the name is taken")
        } catch is Refused {}

        // Its backup file opens on another phone, but only over books with nothing in them.
        let kept = try await phone.copy.backup(), file = try XCTUnwrap(kept)
        let overOwn = try await phone.copy.restore(file), overTheirs = try await self.phone().copy.restore(file)
        XCTAssertEqual([overOwn, overTheirs], [false, false])
        let other = Phone(server)
        other.wire.cut = true
        let empty = try await other.copy.begin(currency: "USD"), restored = try await other.copy.restore(file)
        XCTAssertEqual([empty, restored], [true, true])
        await other.restart()
        let there = try await other.told(), here = try await phone.told()
        XCTAssertEqual(there, here)
        let one = await other.copy.likeness, two = await phone.copy.likeness
        XCTAssertEqual(one, two)
        try await other.make(.delete(id: tea, basedOn: 0))
        let less = await other.copy.likeness
        XCTAssertNotEqual(less, two)
    }

    /// The name and the order of the types are changed at once, and sent like anything else.
    func testSettingsChangedWithNoNetworkAreSentLater() async throws {
        let phone = await phone()
        phone.wire.cut = true
        try await phone.make(.books(.settings(ProfileUpdate(firstName: "Asha"))))
        let here = await phone.copy.pages()?.profile.firstName
        XCTAssertEqual(here, "Asha")
        phone.wire.cut = false
        let synced = await phone.sync(), left = await phone.waiting()
        XCTAssertTrue(synced)
        XCTAssertEqual(left, [])
        XCTAssertEqual(server.books().profile.firstName, "Asha")
    }

    /// Turning sync off leaves the books here, with what was not sent yet; the account's stay as they were.
    func testSyncIsTurnedOff() async throws {
        let phone = await phone()
        try await phone.make(.record(id: tea, form: spent("40")))
        await phone.sync()
        phone.wire.cut = true
        try await phone.make(.delete(id: tea, basedOn: 0))
        let parted = try await phone.copy.part()
        phone.wire.cut = false
        await phone.restart()
        let own = await phone.copy.own, owner = await phone.copy.owner, title = await phone.title(tea), synced = await phone.sync()
        XCTAssertEqual([parted, own, synced], [true, true, true])
        XCTAssertNil(owner)
        XCTAssertNil(title)
        XCTAssertEqual(payee(tea), "Tea")
        XCTAssertEqual(phone.wire.sent.count, 1)
    }

    /// What the Add page says of a bill or an income as it is shared: each part, or why it can't be saved yet.
    func testSharingSaysEachPartBeforeAnythingIsSaved() async throws {
        let phone = await phone()
        let (gita, bala) = (newId(), newId())
        try await phone.make(.contacts(.add(id: gita, contact: NewContact(name: "Gita"))), .contacts(.add(id: bala, contact: NewContact(name: "Bala"))))
        let books = await phone.copy.pages(), dealings = try XCTUnwrap(books).dealings
        func ask(_ total: String, _ share: Share) throws -> SharePreview {
            try dealings.share(SharePreviewAsk(total: total, date: "2026-09-10", payee: "", share: share))
        }
        let both = [ShareContact(contactId: gita), ShareContact(contactId: bala)]
        let bill = try XCTUnwrap(ask("100", Share(kind: "expense", method: "equal", contacts: both)).expense)
        XCTAssertEqual(bill.shares.map { "\($0.name) \($0.shareAmount)" }, ["You 33.34", "Gita 33.33", "Bala 33.33"])
        XCTAssertEqual(bill.othersOwe, "66.66")
        let parts = [ShareContact(contactId: gita, theirs: "200"), ShareContact(contactId: bala, received: "300")]
        let income = try XCTUnwrap(ask("900", Share(kind: "income", accountId: account("HDFC"), contacts: parts)).income)
        XCTAssertEqual(income.yourIncome, "700.00")
        XCTAssertEqual(income.theirs.map { "\($0.name) \($0.amount)" }, ["Gita 200.00"])
        XCTAssertEqual(income.receivedBy.map { "\($0.name) \($0.amount)" }, ["Bala 300.00"])
        func why(_ total: String, _ share: Share) -> String? {
            do { _ = try ask(total, share) } catch { return (error as? Refused)?.message }
            return nil
        }
        XCTAssertEqual(why("100", Share(kind: "expense", method: "equal", contacts: [])), "choose who shares it!")
        let typed = Share(kind: "expense", method: "percentage", selfValue: "40", contacts: [ShareContact(contactId: gita, value: "50")])
        XCTAssertEqual(why("100", typed), "the percentages add up to 90, not 100!")
    }

    /// Its name was taken on the web meanwhile: what was spent from it is not sent on its own, to be refused for want of
    /// the account, but waits for the person's choice too.
    func testWhatWasDoneWithAnAccountThatCouldNotBeAddedWaitsWithIt() async throws {
        let phone = await phone()
        let form = EntryForm(kind: "expense", date: "2026-09-10", payee: "Tea", comment: nil,
                             rows: [EntryRow(choice: account("Food"), side: "debit", amount: "40"), EntryRow(choice: axis, side: "credit", amount: "40")])
        phone.wire.cut = true
        try await phone.make(bank("Axis"))
        try await phone.make(.record(id: tea, form: form))
        try await phone.make(.categories(id: tea, basedOn: 0, parts: [CategoryPartBody(categoryId: account("Food"), amount: "10")]))
        try await phone.make(.record(id: newId(), form: spent("5", "Apart")))
        let other = newId()
        try server.make(bank("axis", "0", id: other))
        phone.wire.cut = false
        await phone.sync()
        let stuck = await phone.stuck(), count = await phone.waiting().count, title = await phone.title(tea)
        XCTAssertEqual(stuck.map(\.action.id), [axis])
        XCTAssertEqual(count, 3)
        XCTAssertNil(title)
        XCTAssertEqual(server.books().entries.filter { $0.payee == "Apart" }.count, 1)

        // The other one goes by another name: trying again brings everything along.
        try server.make(.books(.changeAccount(id: other, date: "2026-09-10", entryId: newId(), openingId: "unused", change: AccountUpdate(name: "Old Axis"))))
        try await phone.copy.again(stuck[0].key)
        await phone.sync()
        let left = await phone.waiting(), held = await holds(phone)
        XCTAssertEqual(left, [])
        XCTAssertEqual(held, "60.00")
    }

    func testAChangeThatTouchesManyEntriesIsNoClashWithOnesOwnNextChange() async throws {
        let phone = await phone()
        var form = spent("120")
        form.tags = ["trip"]
        form.envelopes = [EnvelopePartBody(envelopeId: envelope("Shop"), amount: "100")]
        try await phone.make(.record(id: tea, form: form))
        await phone.sync()
        for sentBetween in [false, true] {
            phone.wire.cut = !sentBetween
            if sentBetween {
                try await phone.make(.books(.renameTag(tag: "goa", name: "trip")))
            } else {
                try await phone.make(.books(.mergeEnvelope(id: envelope("Shop"), into: envelope("Home"))), .books(.renameTag(tag: "trip", name: "goa")))
            }
            let open = await phone.copy.seen(tea)
            // Sent, but not read back when the change is made.
            phone.wire.unread = sentBetween
            await phone.sync()
            phone.wire.unread = false
            var changed = spent("130")
            changed.tags = ["goa"]
            try await phone.make(.change(id: tea, basedOn: 0, form: changed), seen: open)
            phone.wire.cut = false
            await phone.sync()
            let left = await phone.waiting()
            XCTAssertEqual(left, [], "\(sentBetween)")
        }
        XCTAssertEqual(server.books().lines.first { $0.transactionId == tea }?.amount, "130.00")
    }

    /// An app too old for the server goes on as with no network: pages open, and what is done waits, never stuck.
    func testAnAppTooOldToSyncLosesNothing() async throws {
        let phone = await phone()
        phone.wire.tooOld = true
        try await phone.make(.record(id: tea, form: spent("120")))
        try await phone.copy.freshen()
        let title = await phone.title(tea), waiting = await phone.waiting(), stuck = await phone.stuck()
        XCTAssertEqual(title, "Tea")
        XCTAssertEqual(waiting.count, 1)
        XCTAssertEqual(stuck, [])
        phone.wire.tooOld = false // updated
        await phone.sync()
        let left = await phone.waiting()
        XCTAssertEqual(left, [])
        XCTAssertEqual(payee(tea), "Tea")
    }

    func testWhatWasDeletedElsewhereHasNothingLeftToChange() async throws {
        let one = await phone(), two = await phone()
        let spare = envelope("Spare"), home = envelope("Home")
        try await one.make(.books(.addCategory(id: tea, category: NewCategory(name: "Gym", kind: "expense", icon: "dumbbell"))))
        await one.sync()
        await two.sync()
        two.wire.cut = true
        let merge = Action.books(.mergeEnvelope(id: home, into: envelope("Shop")))
        try await two.make(.books(.changeCategory(id: tea, change: CategoryUpdate(name: "Fitness"))), merge)
        try await one.make(.books(.removeCategory(id: tea, date: "2026-09-10")), merge)
        await one.sync()
        two.wire.cut = false
        await two.sync()
        let left = await two.waiting()
        XCTAssertEqual(left, [])
        XCTAssertEqual([home, spare].map { id in server.books().envelopes.contains { $0.id == id } }, [false, true])
    }

    func testAFileThatDoesNotOpenForAWhileLosesNothing() async throws {
        let phone = await phone()
        phone.wire.cut = true
        try await phone.make(.record(id: tea, form: spent("120")))
        phone.wire.cut = false
        phone.shelf.shut = true
        await phone.restart()
        await phone.sync()
        let none = await phone.copy.pages()
        XCTAssertNil(none)
        phone.shelf.shut = false
        let title = await phone.title(tea)
        XCTAssertEqual(title, "Tea")
        await phone.sync()
        XCTAssertEqual(payee(tea), "Tea")
    }

    func testACopyThrownAwayDoesNotTakeWhatWaitsWithIt() async throws {
        let phone = await phone()
        try await phone.make(.record(id: tea, form: spent("120")))
        var kept = phone.shelf.stored!.rows
        kept.remove(at: kept.firstIndex { $0.table == "postings" }!)
        phone.shelf.stored = Stored(mark: phone.shelf.stored!.mark, rows: kept)
        await phone.restart()
        await phone.sync()
        XCTAssertEqual(payee(tea), "Tea")
        let mine = try await phone.told(), fresh = try await self.phone().told()
        XCTAssertEqual(mine, fresh)
    }

    /// Two phones and the web on the same books, with the network coming and going and the apps closed in between: in the
    /// end all three agree, and every change was made at most once, or something later stands in its place.
    func testWhateverHappensTheBooksAgree() async throws {
        for seed in 1...12 {
            var dice = Dice(state: UInt64(seed))
            let books = try Server()
            let phones = [Phone(books, wanders: 100), Phone(books, wanders: 100)]
            var entries: [String] = []
            var envelopes = [envelope("Shop")]
            var made = 0, dropped = 0
            let gita = newId()
            try books.make(.contacts(.add(id: gita, contact: NewContact(name: "Gita"))))
            func some() -> Action? {
                let id = entries.randomElement(using: &dice)
                let amount = "\(1 + dice.upTo(89)).\(10 + dice.upTo(89))"
                let from = Bool.random(using: &dice) ? "HDFC" : "Visa"
                let kind = dice.upTo(15)
                switch kind {
                case 0, 1:
                    entries.append(newId())
                    return .record(id: entries.last!, form: spent(amount, "New \(made)", from: from))
                case 2: return id.map { .change(id: $0, basedOn: 0, form: spent(amount, "Changed \(made)", from: from)) }
                case 3: return id.map { .delete(id: $0, basedOn: 0) }
                case 4: return id.map { .envelopes(id: $0, basedOn: 0, parts: [EnvelopePartBody(envelopeId: envelope("Shop"), amount: amount)]) }
                case 5: return id.map { .categories(id: $0, basedOn: 0, parts: [CategoryPartBody(categoryId: account("Food"), amount: "1")]) }
                case 6: return .move(id: newId(), move: into("Home", amount))
                case 7:
                    envelopes.append(newId())
                    return .books(.addEnvelope(id: envelopes.last!, envelope: NewEnvelope(name: "Envelope \(made)")))
                case 8: return .move(id: newId(), move: MoveForm(date: "2026-09-10", toEnvelopeId: envelopes.randomElement(using: &dice), amount: amount))
                case 9: return .books(.mergeEnvelope(id: envelopes.randomElement(using: &dice)!, into: envelopes.randomElement(using: &dice)!))
                case 10: return .books(.changeEnvelope(id: envelopes.randomElement(using: &dice)!, change: CategoryUpdate(name: "Renamed \(made)")))
                case 12, 13, 14:
                    entries.append(newId())
                    if kind == 12 { return .record(id: entries.last!, form: lent(gita, amount)) }
                    if kind == 13 { return .record(id: entries.last!, form: shared(gita, amount)) }
                    let paid = Settlement(direction: "received", amount: "1", date: "2026-09-10", accountId: account("HDFC"))
                    return .contacts(.settle(id: entries.last!, contactId: gita, settlement: paid))
                default: return .books(.removeEnvelope(id: envelopes.randomElement(using: &dice)!, date: "2026-09-10", moveId: newId()))
                }
            }
            func giveUp(_ phone: Phone, _ one: Waiting) async throws {
                let before = await phone.waiting().count
                try await phone.copy.giveUp(one.key)
                dropped += before - (await phone.waiting().count)
            }
            for _ in 0..<60 {
                let phone = phones[dice.upTo(2)]
                switch dice.upTo(8) {
                case 0, 1, 2:
                    guard let action = some() else { break }
                    let before = await phone.waiting().count
                    if (try? await phone.copy.make([action])) == true {
                        made += 1
                        phone.superseded += before + 1 - (await phone.waiting().count)
                    }
                case 3: if let action = some() { try? books.make(action) }
                case 4: phone.wire.cut = Bool.random(using: &dice)
                case 5: phone.wire.loseAnswer = dice.upTo(3) == 0
                case 6: await phone.restart()
                default: await phone.sync()
                }
                if let one = await phone.stuck().randomElement(using: &dice), dice.upTo(3) == 0 {
                    if Bool.random(using: &dice) { try await phone.copy.again(one.key) } else { try await giveUp(phone, one) }
                }
            }
            for phone in phones {
                (phone.wire.cut, phone.wire.loseAnswer) = (false, false)
                for _ in 0..<20 {
                    await phone.sync()
                    if let one = await phone.stuck().first { try await giveUp(phone, one) }
                }
                let left = await phone.waiting()
                XCTAssertEqual(left, [], "seed \(seed)")
            }
            for phone in phones { await phone.sync() }
            let fresh = Phone(books)
            await fresh.sync()
            let expected = try await fresh.told()
            var accounted = books.receipts.count + books.overtaken.count + dropped
            for phone in phones {
                let told = try await phone.told()
                XCTAssertEqual(told, expected, "seed \(seed)")
                XCTAssertEqual(Set(phone.shelf.stored!.rows.map(\.body)), Set(fresh.shelf.stored!.rows.map(\.body)), "seed \(seed)")
                accounted += phone.superseded
            }
            XCTAssertGreaterThanOrEqual(accounted, made, "seed \(seed): a change went without a word")
            XCTAssertLessThanOrEqual(books.receipts.count, made, "seed \(seed): something was made twice")
        }
    }
}
