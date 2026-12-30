import XCTest

/// The whole app, used as a person does: what is on screen is tapped and typed in, and what was done is read off the screen
/// and out of the books. The books are the phone's own, in a file both finode and the test open; the server is not there
/// unless a test says so (`site`).
@MainActor
class Journey: XCTestCase {
    let app = XCUIApplication()
    private(set) var site: Site!
    private var folder: URL!

    override func setUp() async throws {
        continueAfterFailure = false
        folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        site = try await Site()
    }

    override func tearDown() async throws {
        app.terminate()
        site.close()
        try? FileManager.default.removeItem(at: folder)
    }

    // MARK: The books

    private var file: URL { folder.appendingPathComponent("books.db") }

    /// The books as they are in the file now.
    var books: Api { Api(base: URL(string: site.address)!, changes: Changes(), booksFile: file) { _ in } }

    /// Empty books, then what is to be in them before finode opens.
    func begin(_ currency: String = "INR", _ fill: (Api) async throws -> Void = { _ in }) async throws {
        let api = books
        let opened = await api.open(currency: currency)
        XCTAssertTrue(opened)
        try await fill(api)
    }

    /// Books with a little of everything: accounts of each type, categories, two envelopes and two contacts.
    func household(_ also: (Api) async throws -> Void = { _ in }) async throws {
        try await begin { api in
            try await api.newAccount(NewAccount(name: "HDFC", type: "assets.cash", balance: "50000", statementDay: nil, dueDay: nil))
            try await api.newAccount(NewAccount(name: "Wallet", type: "assets.cash", balance: "2000", statementDay: nil, dueDay: nil))
            try await api.newAccount(NewAccount(name: "Visa", type: "liabilities.cards", balance: "0", statementDay: 5, dueDay: 20))
            try await api.newAccount(NewAccount(name: "Fund", type: "assets.investment", balance: "1000", statementDay: nil, dueDay: nil))
            for (name, kind, icon) in [("Dining", "expense", "utensils"), ("Fuel", "expense", "fuel"), ("Salary", "income", "briefcase")] {
                try await api.newCategory(NewCategory(name: name, kind: kind, icon: icon))
            }
            for name in ["Food", "Car"] { try await api.newEnvelope(NewEnvelope(name: name)) }
            try await api.moveEnvelopeMoney(EnvelopeMoveBody(fromEnvelopeId: nil, toEnvelopeId: try await api.envelope(named: "Food"), amount: "1000"))
            for name in ["Asha", "Ravi"] { try await api.addContact(ContactWrite(name: name, phone: "", email: "", notes: "")) }
            try await also(api)
        }
    }

    /// The first day of this one's month and the like: a date `days` before today.
    func ago(_ days: Int = 0, months: Int = 0) -> String {
        Day(local: Calendar.current.date(byAdding: DateComponents(month: -months, day: -days), to: Date())!).iso
    }

    // MARK: The app

    /// Opens finode; `again`: as it was left, not as if for the first time.
    func start(again: Bool = false) {
        app.launchEnvironment = ["FINODE_TEST_BOOKS": file.path, "FINODE_TEST_SERVER": site.address]
        if again { app.launchEnvironment["FINODE_TEST_AGAIN"] = "1" }
        app.launchArguments = ["-AppleLanguages", "(en-IN)", "-AppleLocale", "en_IN"]
        app.launch()
    }

    private func called(_ words: String, _ part: Bool) -> NSPredicate {
        NSPredicate(format: part ? "label CONTAINS %@ OR value CONTAINS %@ OR placeholderValue CONTAINS %@"
                        : "label == %@ OR value == %@ OR placeholderValue == %@", words, words, words)
    }

    /// `seen`: what was on screen when it was not found, before scrolling for it.
    private func fail(_ says: String, _ seen: String? = nil, _ file: StaticString, _ line: UInt) {
        XCTFail("\(says) On screen:\n\(seen ?? screen())", file: file, line: line)
    }

    /// What is written on the screen, for when what was looked for is not there.
    func screen() -> String {
        guard let whole = try? app.snapshot() else { return "nothing" }
        var lines: [String] = []
        func walk(_ one: XCUIElementSnapshot, _ deep: Int) {
            let value = (one.value as? String).map { " = \($0)" } ?? ""
            let said = !one.label.isEmpty || !value.isEmpty
            if said { lines.append(String(repeating: " ", count: min(deep, 12)) + "\(one.elementType.rawValue) [\(one.label)]\(value)") }
            for child in one.children { walk(child, deep + (said ? 1 : 0)) }
        }
        walk(whole, 0)
        return lines.joined(separator: "\n")
    }

    /// Looks at once and then every moment: XCTest's own wait looks only after a second.
    private func there(_ one: XCUIElement, within time: TimeInterval) -> Bool {
        let end = Date(timeIntervalSinceNow: time)
        repeat {
            if one.exists { return true }
            Thread.sleep(forTimeInterval: 0.15)
        } while Date() < end
        return false
    }

    /// How far down the list in front is, "0%" to "100%"; nil: nothing scrolls. Swiped past its end, a sheet goes away.
    private var far: String? {
        let bars = app.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH 'Vertical scroll bar'"))
        let count = bars.count
        return count == 0 ? nil : bars.element(boundBy: count - 1).value as? String
    }

    /// Down the list in front to its end, then up to its top, until `found`.
    private func scroll<Found>(_ found: () -> Found?) -> Found? {
        for down in [true, false] {
            for _ in 0..<6 {
                let before = far
                if before == nil || before == (down ? "100%" : "0%") { break }
                if down { app.swipeUp() } else { app.swipeDown() }
                if let one = found() { return one }
                if far == before { break }
            }
        }
        return nil
    }

    /// Waits for it to be there, scrolling to it where the list is longer than the screen.
    @discardableResult
    func shows(_ words: String, part: Bool = false, file: StaticString = #filePath, line: UInt = #line) -> XCUIElement {
        let one = app.descendants(matching: .any).matching(called(words, part)).firstMatch
        if there(one, within: 5) { return one }
        let seen = screen()
        if scroll({ there(one, within: 0.5) ? one : nil }) == nil { fail("“\(words)” is not there.", seen, file, line) }
        return one
    }

    func gone(_ words: String, part: Bool = false, file: StaticString = #filePath, line: UInt = #line) {
        let one = app.descendants(matching: .any).matching(called(words, part)).firstMatch
        if !one.waitForNonExistence(timeout: 8) { fail("“\(words)” is still there.", nil, file, line) }
    }

    private static let taps: [XCUIElement.ElementType] = [.button, .menuItem, .switch, .cell, .link, .segmentedControl, .textField, .secureTextField, .textView, .searchField, .staticText, .other]

    /// What kinds of element are called that, read in one go: asking for each kind takes a while.
    private func kinds(_ words: String, _ part: Bool) -> Set<XCUIElement.ElementType> {
        guard let whole = try? app.snapshot() else { return [] }
        var found: Set<XCUIElement.ElementType> = []
        func walk(_ one: XCUIElementSnapshot) {
            let said = [one.label, one.value as? String, one.placeholderValue].compactMap { $0 }
            if said.contains(where: { part ? $0.contains(words) : $0 == words }) { found.insert(one.elementType) }
            one.children.forEach(walk)
        }
        walk(whole)
        return found
    }

    /// The one to tap: the last that a finger can reach, since a sheet or a menu comes after the page under it.
    private func reach(_ words: String, _ part: Bool, _ types: [XCUIElement.ElementType]) -> XCUIElement? {
        let there = kinds(words, part)
        for type in types where there.contains(type) {
            let all = app.descendants(matching: type).matching(called(words, part))
            for i in stride(from: min(all.count, 6) - 1, through: 0, by: -1) {
                let one = all.element(boundBy: i)
                if one.exists, one.isHittable, one.isEnabled { return one }
            }
        }
        return nil
    }

    private func find(_ words: String, _ part: Bool, _ types: [XCUIElement.ElementType], _ file: StaticString, _ line: UInt) -> XCUIElement? {
        let any = app.descendants(matching: .any).matching(called(words, part)).firstMatch
        let end = Date(timeIntervalSinceNow: 5)
        repeat {
            if there(any, within: end.timeIntervalSinceNow), let one = reach(words, part, types) { return one }
        } while Date() < end
        let seen = screen()
        if let one = scroll({ any.exists ? reach(words, part, types) : nil }) { return one }
        fail("“\(words)” can't be tapped.", seen, file, line)
        return nil
    }

    func tap(_ words: String, part: Bool = false, file: StaticString = #filePath, line: UInt = #line) {
        find(words, part, Self.taps, file, line)?.tap()
    }

    /// Several, one after another.
    func tap(_ first: String, _ then: String, _ more: String..., file: StaticString = #filePath, line: UInt = #line) {
        for one in [first, then] + more { tap(one, file: file, line: line) }
    }

    /// Turns a switch over: SwiftUI's is a row, and a tap in its middle does nothing.
    func turn(_ words: String, file: StaticString = #filePath, line: UInt = #line) {
        find(words, false, [.switch], file, line)?.coordinate(withNormalizedOffset: CGVector(dx: 0.93, dy: 0.5)).tap()
    }

    /// Types into the field called that, in place of what is there.
    func type(_ field: String, _ text: String, file: StaticString = #filePath, line: UInt = #line) {
        guard let one = find(field, false, [.textField, .secureTextField, .textView, .searchField], file, line) else { return }
        one.tap()
        if !there(app.keyboards.firstMatch, within: 3) { one.tap() }
        let there = one.value as? String ?? ""
        if !there.isEmpty, there != one.placeholderValue { one.typeText(String(repeating: XCUIKeyboardKey.delete.rawValue, count: there.count)) }
        if !text.isEmpty { one.typeText(text) }
    }

    func back() { app.navigationBars.buttons.element(boundBy: 0).tap() }

    /// Away from the number pad, which has no key for it.
    func rest() {
        guard app.keyboards.firstMatch.exists else { return }
        app.swipeDown(velocity: .slow)
    }

    /// From any main page to a place in the side panel.
    func go(_ place: String) {
        tap("Menu")
        tap(place)
    }

    /// Opens the form of a kind from the +.
    func add(_ kind: String) {
        tap("Add")
        tap(kind)
        shows("Kind: \(kind)")
    }

    func same<Value: Equatable>(_ expected: Value, _ found: Value?, file: StaticString = #filePath, line: UInt = #line) {
        XCTAssertEqual(expected, found, file: file, line: line)
    }

    /// Waits for the books to say so: finode saves on its own time.
    func soon(_ what: String, file: StaticString = #filePath, line: UInt = #line, _ holds: () async throws -> Bool) async throws {
        for _ in 0..<40 {
            if try await holds() { return }
            try await Task.sleep(for: .milliseconds(200))
        }
        fail("\(what): not so.", nil, file, line)
    }
}

// What the books call by an id, by its name.
extension Api {
    struct NotThere: Error { let name: String }
    private func only<One>(_ one: One?, _ name: String) throws -> One {
        guard let one else { throw NotThere(name: name) }
        return one
    }
    func card(named name: String) async throws -> String { try only(try await accounts().kinds.flatMap(\.cards).first { $0.name == name }?.id, name) }
    func envelopeRow(named name: String) async throws -> EnvelopeRowRead {
        let all = try await envelopes()
        return try only((all.short + all.rows).first { $0.name == name }, name)
    }
    func envelope(named name: String) async throws -> String { try await envelopeRow(named: name).envelopeId }
    func holds(_ name: String) async throws -> String { whole(try await envelopeRow(named: name).balance) }
    func category(named name: String, _ kind: String = "expense") async throws -> String {
        try only(try await categoryChoices(kind).first { $0.label == name }?.id, name)
    }
    func person(named name: String) async throws -> String { try only(try await contacts().rows.first { $0.name == name }?.id, name) }
    /// The entry last recorded.
    func newest() async throws -> TransactionDetails {
        try await entry(try only(try await transactions().rows.first { $0.title != "Opening balance" }?.id, "an entry"))
    }

    /// An expense, a line on each side; `on` nil: with no category.
    func spend(_ payee: String, _ amount: String, from: String = "HDFC", on: String? = "Dining", envelope: String? = nil, date: String? = nil, tags: [String] = []) async throws {
        let on = try await category(orNil: on), today = await today()
        let parts = envelope == nil ? nil : [EnvelopePartBody(envelopeId: try await self.envelope(named: envelope!), amount: amount)]
        try await save(EntryForm(kind: "expense", date: date ?? today, payee: payee, comment: nil,
                                 rows: [EntryRow(choice: try await card(named: from), side: "credit", amount: amount), EntryRow(choice: on, side: "debit", amount: amount)],
                                 tags: tags, envelopes: parts))
    }
    private func category(orNil name: String?) async throws -> String? {
        guard let name else { return nil }
        return try await category(named: name)
    }
}

/// What a day's month is called among the bars: "December 2026".
func bar(_ day: String) -> String { "\(monthName(day)) \(day.prefix(4))" }

/// An amount without its decimals.
func whole(_ amount: String) -> String { String(amount.prefix { $0 != "." }) }
