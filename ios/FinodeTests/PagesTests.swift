import SwiftUI
import XCTest
@testable import Finode

/// Whole pages in a state that few books are ever in, or that no tap leads to, drawn on their own.
@MainActor
final class PagesTests: XCTestCase {
    private var site: Site!
    private let books = Books(today: "2026-09-10", currency: "INR")

    override func setUp() async throws {
        TokenStore().clear()
        ViewCache().clear()
        site = try await Site()
    }

    override func tearDown() async throws {
        TokenStore().clear()
        ViewCache().clear()
        site.close()
    }

    /// Something in ink besides an empty page, or the grey shapes of one still on its way.
    private func draws(_ page: some View, line: UInt = #line) async throws {
        let blank = try await ink(Tokens.bg), said = try await ink(NavigationStack { page })
        XCTAssertGreaterThan(said, blank + 200, line: line)
    }

    private func new(_ file: URL = noBooks()) -> Api {
        Api(base: URL(string: site.address)!, changes: Changes(), booksFile: file, onSession: { _ in })
    }

    /// A phone that is signed in and has no copy of the books yet: every page is the server's.
    private func signedIn() throws -> Api {
        TokenStore().save(try Api.decoder.decode(TokenPair.self, from: Data(Site.pair().utf8)))
        return new()
    }

    /// The worked household's pages, as the server gives them.
    private func household() throws -> Api {
        let day = try XCTUnwrap((try workedExample("household")["days"] as? [[String: Any]])?.first)
        for page in try XCTUnwrap(day["pages"] as? [[String: Any]]) {
            let path = try XCTUnwrap(page["path"] as? String)
            site["GET \(path)"] = (200, try text(try XCTUnwrap(page["answer"])))
        }
        return try signedIn()
    }

    private func text(_ json: Any) throws -> String {
        String(decoding: try JSONSerialization.data(withJSONObject: json, options: .fragmentsAllowed), as: UTF8.self)
    }

    private func account(_ api: Api, _ id: String) -> some View { AccountScreen(api: api, books: books, id: id, changes: 0, changed: {}) }

    // MARK: finode's own accounts, which the app never leads to

    func testFinodesOwnAccountShowsAllThereIsAtOnceAndSaysSoWhenThatIsNothing() async throws {
        let api = try household(), loan = "0482cd18-9dfe-4dfc-a4b7-12a58deee2be"
        let opening = try await api.account("2ea761f8-8af2-4536-93ae-6993395fe95b")
        XCTAssertNil(opening.month)
        try await draws(account(api, opening.id))
        var none = try XCTUnwrap(JSONSerialization.jsonObject(with: Data(try XCTUnwrap(site["GET /api/views/accounts/\(loan)"]).1.utf8)) as? [String: Any])
        none["entries"] = [Any]()
        none["upcoming"] = [Any]()
        site["GET /api/views/accounts/\(loan)"] = (200, try text(none))
        try await draws(account(api, loan))
    }

    // MARK: Accounts with little in them

    private func own(_ fill: (Api, String) async throws -> Void) async throws -> (Api, Books) {
        let api = new()
        let opened = await api.open(currency: "INR")
        XCTAssertTrue(opened)
        let today = await api.today()
        try await fill(api, today)
        return (api, Books(today: today, currency: "INR"))
    }

    private func spend(_ api: Api, from: String, on day: String) async throws {
        let id = try await api.accounts().kinds.flatMap(\.cards).first { $0.name == from }!.id
        try await api.save(EntryForm(kind: "expense", date: day, payee: "Taj", comment: nil,
                                     rows: [EntryRow(choice: id, side: "credit", amount: "900"), EntryRow(choice: nil, side: "debit", amount: "900")]))
    }

    private func page(_ api: Api, _ books: Books, of name: String) async throws -> some View {
        let id = try await api.accounts().kinds.flatMap(\.cards).first { $0.name == name }!.id
        return AccountScreen(api: api, books: books, id: id, changes: 0, changed: {})
    }

    nonisolated private func moved(_ day: String, by days: Int) -> String {
        Day(local: Calendar.current.date(byAdding: .day, value: days, to: Day(day)!.localDate)!).iso
    }

    func testAnAccountNeverUsedSaysWhatItIsForAndOneWithOnlyWhatIsToComeListsThat() async throws {
        let (api, books) = try await own { api, today in
            try await api.newAccount(NewAccount(name: "Fresh", type: "assets.cash", details: "For the trip", balance: "0", statementDay: nil, dueDay: nil))
            try await api.newAccount(NewAccount(name: "Later", type: "assets.cash", balance: "0", statementDay: nil, dueDay: nil))
            try await spend(api, from: "Later", on: moved(today, by: 3))
        }
        try await draws(try await page(api, books, of: "Fresh"))
        try await draws(try await page(api, books, of: "Later"))
    }

    func testACardWithoutBillDaysOffersToAddThemAndWhatIsOwedStandsWithTheAccounts() async throws {
        let (api, books) = try await own { api, today in
            try await api.newAccount(NewAccount(name: "Visa", type: "liabilities.cards", balance: "0", statementDay: nil, dueDay: nil))
            try await spend(api, from: "Visa", on: today)
        }
        let id = try await api.accounts().kinds.flatMap(\.cards).first!.id, card = try await api.account(id)
        XCTAssertTrue(card.canSetDays)
        try await draws(try await page(api, books, of: "Visa"))
        try await draws(AccountsScreen(api: api, books: books, changes: 0, changed: {}))
    }

    func testTheNextBillIsSaidWhileNoneIsDue() async throws {
        let (api, books) = try await own { api, today in
            func dayOfMonth(_ by: Int) -> Int { min(28, Int(moved(today, by: by).suffix(2))!) }
            try await api.newAccount(NewAccount(name: "Visa", type: "liabilities.cards", balance: "0", statementDay: dayOfMonth(-2), dueDay: dayOfMonth(20)))
            try await spend(api, from: "Visa", on: moved(today, by: -28))
        }
        let next = try await api.todo().nextBill
        XCTAssertEqual(next?.name, "Visa")
        try await draws(TodoScreen(api: api, books: books, changes: 0))
    }

    // MARK: Contacts

    func testSomeoneNeverDealtWithHasTheirNoteUnderTheTitle() async throws {
        let (api, books) = try await own { api, _ in
            try await api.addContact(ContactWrite(name: "Asha", phone: "98450", email: "", notes: "From college"))
        }
        let asha = try await api.contacts().rows[0].id
        try await draws(ContactScreen(api: api, books: books, id: asha, changes: 0, changed: {}))
    }

    func testAnOpeningBalancePartlyPaidBackSaysSoAndNothingOwedIsNothingToForgive() async throws {
        let api = try household()
        let carol = "26b6c565-9713-4613-b9bd-038060789418", opening = "bee3a4ba-7327-453d-8ecc-166fef63413e"
        let paid = try await api.openingForm(carol, transactionId: opening).paid
        XCTAssertEqual(paid, "250.00")
        try await draws(OpeningSheet(api: api, books: books, contactId: carol, transactionId: opening, done: {}))
        let direction = try await api.forgiveForm(carol, outside: true).direction
        XCTAssertNil(direction)
        try await draws(ForgiveSheet(api: api, books: books, contactId: carol, outside: true, done: {}))
    }

    // MARK: An entry

    func testAnEntryWithEverythingOnItIsOnOneCard() async throws {
        let day = DetailRow(id: "e", title: "Big Bazaar", amount: "1000.00", kind: "expense", date: "2026-09-09", icon: "")
        let shared = SharedWith(yourShare: "600.00", stillOwed: "400.00", contacts: [
            SharedContact(contactId: "asha", name: "Asha", share: "400.00", direction: "receivable", outstanding: "400.00"),
        ])
        let food = CategorySplit(kind: "expense", total: "600.00", split: "600.00", left: "0.00",
                                 parts: [CategoryPart(categoryId: "f", name: "Food", icon: "utensils", amount: "600.00")], editable: false,
                                 reason: "This is part of what you did with a contact: change it from their page.")
        func card(_ comment: String?, _ tags: [String]) -> some View {
            SlipCard(details: TransactionDetails(row: day, fromLabel: "From", fromLines: [DetailLine(name: "HDFC", amount: "1000.00", accountId: "hdfc")],
                                                 toLabel: "To", toLines: [DetailLine(name: "Food", amount: "600.00")], comment: comment, tags: tags,
                                                 categories: food, sharedWith: shared), books: books) { _ in }
        }
        let bare = try await ink(NavigationStack { card(nil, []) })
        let noted = try await ink(NavigationStack { card("For the whole week", []) })
        let tagged = try await ink(NavigationStack { card("For the whole week", (1...10).map { "weekly-shop-\($0)" }) })
        XCTAssertGreaterThan(noted, bare)
        XCTAssertGreaterThan(tagged, noted)
    }

    func testAnOpeningBalanceIsNotChangedOnTheForm() async throws {
        let api = try household(), opening = "05ef8f13-2655-4f25-b6be-b606c2f7f4a2"
        let form = try await api.entryForm(transactionId: opening)
        guard case .elsewhere("contact") = editStart(form) else { return XCTFail("It opens on the form") }
        try await draws(AddScreen(api: api, books: books, editId: opening) {})
    }

    // MARK: A server in trouble

    func testWhatIsGoneAndWhatCanNotBeReadIsSaidOnThePage() async throws {
        let api = try signedIn()
        try await draws(account(api, "gone"))
        site["GET /api/views/entry-form"] = (500, "{}")
        try await draws(AddScreen(api: api, books: books) {})
        XCTAssertTrue(site.asked.contains("GET /api/views/entry-form"))
        site["GET /api/auth/session"] = (500, "{}")
        try await draws(OpenBooks(api: api).environmentObject(Changes()))
        XCTAssertTrue(site.asked.contains("GET /api/auth/session"))
    }

    func testBooksThatDoNotOpenAreSaid() async throws {
        let folder = noBooks()
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let api = new(folder)
        let opened = await api.open(currency: "INR")
        XCTAssertFalse(opened)
        try await draws(OpenBooks(api: api).environmentObject(Changes()))
    }

    func testAShareThatCanNotBeWorkedOutIsSaid() async throws {
        let api = try household(), trip = "3bff3bf6-bda0-49df-937d-6178652121b1", preview = "POST /api/views/entry-share-preview"
        site[preview] = (400, #"{"detail": "Bob can't share this."}"#)
        try await draws(AddScreen(api: api, books: books, editId: trip) {})
        XCTAssertTrue(site.asked.contains(preview), "what is mine of it is asked as the form opens")
        let asked = site.asked.count
        try await draws(WhoSharesSheet(api: api, books: books, contacts: [PickOption(id: "bob", label: "Bob", balance: nil)], bill: true, total: "100",
                                       date: books.today, split: BillSplit(contacts: ["bob"]), added: {}) { _ in })
        XCTAssertGreaterThan(site.asked.count, asked)
    }

    func testWhatAnEntryCanBeSplitIntoIsSaidToBeOutOfReach() async throws {
        let api = try household(), details = try await api.entry("7d17bafb-4b06-49e2-8eda-ec3fd3670b2a")
        let kinds = "GET /api/categories/?kind=expense", envelopes = "GET /api/views/envelopes"
        for (what, page) in [(SplitWhat.categories, kinds), (.envelopes, envelopes)] {
            site[page] = (500, "{}")
            try await draws(SplitSheet(api: api, books: books, what: what, details: details, seen: nil, done: {}))
            XCTAssertTrue(site.asked.contains(page))
        }
    }

    // MARK: Parts

    func testAListWithNothingToChooseSaysSo() async throws {
        try await draws(PickerPage(groups: [], books: books) { _ in })
    }

    func testAnEmptyPageScrollsAtTheLargestTextSizes() async throws {
        func page(_ size: DynamicTypeSize) -> some View {
            List {}.whenEmpty(true) { EmptyPage(symbol: "tag", title: "No tags yet", text: "Add them as you record.") }.environment(\.dynamicTypeSize, size)
        }
        let usual = try await ink(page(.large)), large = try await ink(page(.accessibility3))
        XCTAssertGreaterThan(large, usual)
    }
}
