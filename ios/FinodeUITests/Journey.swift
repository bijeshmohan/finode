import SQLite3
import XCTest

/// The whole app, used as a person does: what is on screen is tapped and typed in, and what was done is read off the screen
/// and out of the books. The books are the phone's own, in a file both finode and the test open; the server is not there
/// unless a test says so (`site`).
@MainActor
class Journey: XCTestCase {
    let app = XCUIApplication()
    var diag: String?
    private(set) var site: Site!
    private var folder: URL!
    /// Something was not so: what comes after it is let go. (Stopping at once, `continueAfterFailure = false`, leaves an
    /// async test hanging until its time is up.)
    nonisolated(unsafe) private(set) var broken = false

    nonisolated override func record(_ issue: XCTIssue) {
        super.record(issue)
        // A warning is not one: iOS gives some about itself ("Invalid frame dimension", of its own bar above the keyboard).
        if issue.severity == .error { broken = true }
    }

    override func setUp() async throws {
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

    /// Has the books' file refuse what is written to `table` from now on, as a phone with no room left does: "mark" with
    /// every change to the phone's own books, "waiting" with what is to be sent.
    func noRoom(_ table: String = "mark") { inFile("CREATE TRIGGER full BEFORE INSERT ON \(table) BEGIN SELECT RAISE(ABORT, 'no room left'); END") }

    func roomAgain() { inFile("DROP TRIGGER full") }

    private func inFile(_ sql: String) {
        var db: OpaquePointer?
        XCTAssertEqual(sqlite3_open(file.path, &db), SQLITE_OK)
        sqlite3_busy_timeout(db, 2000)
        XCTAssertEqual(sqlite3_exec(db, sql, nil, nil, nil), SQLITE_OK)
        sqlite3_close(db)
    }

    /// Leaves the phone without its copy of the books.
    func loseBooks() {
        for end in ["", "-wal", "-shm"] { try? FileManager.default.removeItem(atPath: file.path + end) }
    }

    /// The first day of this one's month and the like: a date `days` before today.
    func ago(_ days: Int = 0, months: Int = 0) -> String {
        Day(local: Calendar.current.date(byAdding: DateComponents(month: -months, day: -days), to: Date())!).iso
    }

    // MARK: The app

    /// A file in this test's folder, for finode to be given (`start(file:)`).
    func written(_ name: String, _ data: Data) throws -> URL {
        let file = folder.appendingPathComponent(name)
        try data.write(to: file)
        return file
    }

    /// Opens finode; `again`: as it was left, not as if for the first time; `file`: the one chosen when it asks for one.
    func start(again: Bool = false, file chosen: URL? = nil) {
        app.launchEnvironment = ["FINODE_TEST_BOOKS": file.path, "FINODE_TEST_SERVER": site.address]
        if let chosen { app.launchEnvironment["FINODE_TEST_FILE"] = chosen.path }
        if let diag { app.launchEnvironment["DIAG"] = diag }
        if again { app.launchEnvironment["FINODE_TEST_AGAIN"] = "1" }
        app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_IN"]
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
        var last: String?, panel = false
        look { one in
            // After it comes the closed side panel, whose own bar says nothing of the page.
            if one.label == "Close menu" { panel = true }
            if !panel, one.label.hasPrefix("Vertical scroll bar") { last = one.value as? String }
        }
        return last
    }

    /// Every element on screen, read in one go: asking for each takes a while.
    private func look(_ at: (XCUIElementSnapshot) -> Void) {
        guard let whole = try? app.snapshot() else { return }
        func walk(_ one: XCUIElementSnapshot) {
            at(one)
            one.children.forEach(walk)
        }
        walk(whole)
    }

    /// Down the list in front to its end, then up to its top, until `found`.
    private func scroll<Found>(_ found: () -> Found?) -> Found? {
        for down in [true, false] {
            var stood = 0
            for _ in 0..<8 {
                let before = far
                if before == nil || before == (down ? "100%" : "0%") { break }
                if down { app.swipeUp() } else { app.swipeDown() }
                if let one = found() { return one }
                // A half-open sheet opens fully first, and its list stays where it was.
                if far == before { stood += 1 }
                if stood == 2 { break }
            }
        }
        return nil
    }

    /// Waits for it to be there, scrolling to it where the list is longer than the screen.
    @discardableResult
    func shows(_ words: String, part: Bool = false, file: StaticString = #filePath, line: UInt = #line) -> XCUIElement {
        let one = app.descendants(matching: .any).matching(called(words, part)).firstMatch
        if broken || there(one, within: 5) { return one }
        noPassword()
        let seen = screen()
        if scroll({ there(one, within: 0.5) ? one : nil }) == nil { fail("“\(words)” is not there.", seen, file, line) }
        return one
    }

    func gone(_ words: String, part: Bool = false, file: StaticString = #filePath, line: UInt = #line) {
        let one = app.descendants(matching: .any).matching(called(words, part)).firstMatch
        if !broken, !one.waitForNonExistence(timeout: 8) { fail("“\(words)” is still there.", nil, file, line) }
    }

    private static let taps: [XCUIElement.ElementType] = [.button, .menuItem, .switch, .cell, .link, .segmentedControl, .textField, .secureTextField, .textView, .searchField, .staticText, .other]

    /// What kinds of element are called that.
    private func kinds(_ words: String, _ part: Bool) -> Set<XCUIElement.ElementType> {
        var found: Set<XCUIElement.ElementType> = []
        look { one in
            let said = [one.label, one.value as? String, one.placeholderValue].compactMap { $0 }
            if said.contains(where: { part ? $0.contains(words) : $0 == words }) { found.insert(one.elementType) }
        }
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
        guard !broken else { return nil }
        let any = app.descendants(matching: .any).matching(called(words, part)).firstMatch
        let end = Date(timeIntervalSinceNow: 5)
        repeat {
            if there(any, within: end.timeIntervalSinceNow), let one = reach(words, part, types) { return one }
            noPassword()
        } while Date() < end
        let seen = screen()
        if let one = scroll({ any.exists ? reach(words, part, types) : nil }) { return one }
        // What another app draws in this one (the share sheet) says it can't be reached, and can. Its buttons get their
        // names a while after they are drawn.
        let drawn = app.buttons.matching(called(words, part)).firstMatch
        if types.contains(.button), there(drawn, within: 8) { return drawn }
        fail("“\(words)” can't be tapped\(any.exists ? " at \(any.frame)" : "").", seen, file, line)
        return nil
    }

    /// iOS asks to keep a password once it was used, over all of finode, whenever it likes.
    func noPassword(within time: TimeInterval = 0) {
        let no = app.buttons["Not Now"]
        if !broken, there(no, within: time) { no.tap() }
    }

    /// One of the four main places, in the tab bar. The side panel under the page has them by the same names.
    func tab(_ name: String, file: StaticString = #filePath, line: UInt = #line) {
        guard !broken else { return }
        let one = app.tabBars.buttons[name].firstMatch
        if !there(one, within: 5) { return fail("The tab “\(name)” is not there.", nil, file, line) }
        noPassword()
        one.tap()
    }

    /// Only a button: a sheet's title may say the same.
    func press(_ words: String, file: StaticString = #filePath, line: UInt = #line) {
        find(words, false, [.button], file, line)?.tap()
    }

    func tap(_ words: String, part: Bool = false, file: StaticString = #filePath, line: UInt = #line) {
        guard let one = find(words, part, Self.taps, file, line) else { return }
        if one.isHittable { one.tap() } else { one.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap() }
    }

    /// A long press, for what is offered then.
    func hold(_ words: String, file: StaticString = #filePath, line: UInt = #line) {
        find(words, true, Self.taps, file, line)?.press(forDuration: 1.2)
    }

    /// Opens a page of the web, which Safari shows over finode, and closes it.
    func visits(_ page: String, file: StaticString = #filePath, line: UInt = #line) {
        tap(page, file: file, line: line)
        guard !broken else { return }
        let close = NSPredicate(format: "label IN {'Done', 'Close', 'close'}")
        let safari = XCUIApplication(bundleIdentifier: "com.apple.SafariViewService")
        let places = [app.buttons.matching(close).firstMatch, safari.buttons.matching(close).firstMatch]
        for _ in 0..<60 {
            if let one = places.first(where: { $0.exists }) { return one.tap() }
            Thread.sleep(forTimeInterval: 0.25)
        }
        fail("The page “\(page)” can't be closed.", "\(screen())\nSafari:\n\(safari.debugDescription.prefix(4000))", file, line)
    }

    /// Several, one after another.
    func tap(_ first: String, _ then: String, _ more: String..., file: StaticString = #filePath, line: UInt = #line) {
        for one in [first, then] + more { tap(one, file: file, line: line) }
    }

    /// Turns a switch over: SwiftUI's is a row, and a tap in its middle does nothing.
    func turn(_ words: String, file: StaticString = #filePath, line: UInt = #line) {
        guard let one = find(words, false, [.switch], file, line) else { return }
        let before = one.value as? String
        // A page still sliding in, or a keyboard on its way, can move it from under the tap.
        for _ in 0..<3 where one.value as? String == before {
            one.coordinate(withNormalizedOffset: CGVector(dx: 0.93, dy: 0.5)).tap()
            for _ in 0..<10 where one.value as? String == before { Thread.sleep(forTimeInterval: 0.2) }
        }
    }

    /// Whether what is typed goes to that field, one of those.
    private func focused(_ fields: XCUIElementQuery, _ one: XCUIElement, within time: TimeInterval) -> Bool {
        let typed = fields.matching(NSPredicate(format: "hasKeyboardFocus == 1")).firstMatch
        let end = Date(timeIntervalSinceNow: time)
        repeat {
            if typed.exists, abs(typed.frame.midY - one.frame.midY) < 2 { return true }
            Thread.sleep(forTimeInterval: 0.15)
        } while Date() < end
        return false
    }

    /// Types into the field called that, in place of what is there.
    func type(_ field: String, _ text: String, file: StaticString = #filePath, line: UInt = #line) {
        guard let named = find(field, false, [.textField, .secureTextField, .textView, .searchField], file, line) else { return }
        // By its place from here on: a filled field no longer says what it is for.
        let all = app.descendants(matching: named.elementType), at = named.frame
        guard let one = (0..<all.count).map({ all.element(boundBy: $0) }).first(where: { $0.frame == at }) else { return }
        let words = text.trimmingCharacters(in: .newlines)
        for go in 1...3 {
            // At its end, so that all of it is deleted.
            one.coordinate(withNormalizedOffset: CGVector(dx: 0.97, dy: 0.5)).tap()
            // A tap on a sheet still on its way up opens no keyboard, and what is typed then ends the test.
            guard focused(all, one, within: 5) || go == 3 else { continue }
            _ = there(app.keyboards.firstMatch, within: 3)
            let tip = app.keyboards.buttons["Continue"] // iOS tells of its keyboard over the keys, once
            if tip.exists { tip.tap() }
            let now = one.value as? String ?? ""
            if !now.isEmpty, now != field { one.typeText(String(repeating: XCUIKeyboardKey.delete.rawValue, count: now.count)) }
            if text.isEmpty { return }
            one.typeText(words)
            // Keys are lost while the keyboard is changing over from another field.
            if words != text || (one.value as? String)?.count ?? 0 >= words.count { break }
        }
        if words != text { one.typeText("\n") }
    }

    func back() { if !broken { app.navigationBars.buttons.element(boundBy: 0).tap() } }

    /// Away from the number pad, which has no key for it.
    func rest() {
        guard !broken, app.keyboards.firstMatch.exists else { return }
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
        chosen("Expense")
        if kind != "Expense" { tap(kind) }
        chosen(kind)
    }

    /// A switch stands on that one.
    func chosen(_ words: String, file: StaticString = #filePath, line: UInt = #line) {
        let one = app.segmentedControls.buttons[words].firstMatch
        let on = XCTNSPredicateExpectation(predicate: NSPredicate(format: "exists == true AND isSelected == true"), object: one)
        if !broken, XCTWaiter().wait(for: [on], timeout: 8) != .completed { fail("“\(words)” is not chosen.", screen(), file, line) }
    }

    func same<Value: Equatable>(_ expected: Value, _ found: Value?, file: StaticString = #filePath, line: UInt = #line) {
        XCTAssertEqual(expected, found, file: file, line: line)
    }

    /// Waits for the books to say so: finode saves on its own time.
    func soon(_ what: String, file: StaticString = #filePath, line: UInt = #line, _ holds: () async throws -> Bool) async throws {
        for _ in 0..<40 where !broken {
            // What is asked for may not be there yet at all.
            if (try? await holds()) == true { return }
            try await Task.sleep(for: .milliseconds(200))
        }
        if !broken { fail("\(what): not so.", nil, file, line) }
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
/// Asked for by the whole name: a page also says it in a sentence, with the year once that is not this one.
func bar(_ day: String) -> String { "\(monthName(day)) \(day.prefix(4))" }

/// An amount without its decimals.
func whole(_ amount: String) -> String { String(amount.prefix { $0 != "." }) }
