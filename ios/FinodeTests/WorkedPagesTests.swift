import XCTest
@testable import Finode

/// The repository's own copy of the worked examples, which the simulator can read.
func workedExample(_ name: String) throws -> [String: Any] {
    let file = URL(fileURLWithPath: #filePath)
        .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
        .appendingPathComponent("shared/examples/worked/\(name).json")
    return try JSONSerialization.jsonObject(with: Data(contentsOf: file)) as! [String: Any]
}

func workedRows(_ example: [String: Any]) -> [StoredRow] {
    (example["rows"] as! [String: [[String: Any]]]).flatMap { table, rows in rows.map { StoredRow(table: table, row: $0)! } }
}

/// shared/examples/worked: books, and what the server answers for every page on them. The phone's own pages, worked out
/// from the same rows, must say exactly the same.
final class WorkedPagesTests: XCTestCase {
    /// Compares one page with the server's answer to it, both as the app's own type.
    private func check<Page: Decodable>(_ path: String, _ answer: Any, _ mine: Page?, file: StaticString = #filePath, line: UInt = #line) throws {
        let theirs = try Api.decoder.decode(Page.self, from: JSONSerialization.data(withJSONObject: answer))
        let mine = try XCTUnwrap(mine, path)
        var (a, b) = ("", "")
        dump(theirs, to: &a)
        dump(mine, to: &b)
        // The server writes nothing as "0" in some places and "0.00" in others: the same money.
        a = a.replacingOccurrences(of: "\"0\"", with: "\"0.00\"")
        if a != b {
            let (x, y) = (a.split(separator: "\n"), b.split(separator: "\n"))
            let at = zip(x, y).enumerated().first { $0.element.0 != $0.element.1 }?.offset ?? min(x.count, y.count)
            XCTFail("\(path)\nthe server:\n\(x.dropFirst(max(0, at - 6)).prefix(9).joined(separator: "\n"))"
                + "\nthe phone:\n\(y.dropFirst(max(0, at - 6)).prefix(9).joined(separator: "\n"))", file: file, line: line)
        }
    }

    /// The categories a split can choose from, of all the server lists.
    private func choices(_ answer: Any) -> [[String: Any]] {
        (answer as! [[String: Any]]).filter { $0["system_key"] is NSNull }.map { one in one.merging(["label": one["name"]!]) { $1 } }
    }

    private func page(_ pages: BookPages, _ path: String, _ answer: Any) throws -> Bool {
        let parts = path.split(separator: "?", maxSplits: 1).map(String.init)
        var address = URLComponents()
        address.percentEncodedQuery = parts.count > 1 ? parts[1].replacingOccurrences(of: "+", with: "%20") : nil
        let asked = Dictionary((address.queryItems ?? []).map { ($0.name, $0.value ?? "") }) { $1 }
        let offset = Int(asked["offset"] ?? "") ?? 0
        switch parts[0] {
        case "/api/views/accounts":
            try check(path, answer, pages.accounts.accounts())
        case let one where one.hasPrefix("/api/views/accounts/"):
            try check(path, answer, pages.accounts.account(String(one.split(separator: "/").last!), offset: offset, cycle: asked["cycle"], month: asked["month"]))
        case "/api/views/transaction-filters":
            try check(path, answer, pages.lists.filters())
        case "/api/views/transactions":
            let filter = ListFilter(account: asked["account"], category: asked["category"], merchant: asked["merchant"], tag: asked["tag"])
            try check(path, answer, pages.lists.transactions(
                month: asked["month"], filter: filter, text: asked["q"] ?? "", kind: asked["kind"], offset: offset,
                limit: asked["limit"].flatMap { Int($0) } ?? ListPages.page))
        case "/api/views/envelopes": try check(path, answer, pages.sorting.envelopes())
        case "/api/views/to-sort": try check(path, answer, pages.sorting.toSort())
        case "/api/views/categories": try check(path, answer, pages.sorting.categories(asked["tab"]!))
        case "/api/views/contacts": try check(path, answer, pages.contacts.contacts(show: asked["show"]!))
        case "/api/views/coming-up": try check(path, answer, pages.entries.comingUp())
        case "/api/views/home": try check(path, answer, pages.envelopes.glance())
        case "/api/views/todo": try check(path, answer, pages.entries.todo())
        case "/api/tags/": try check(path, answer, pages.entries.tags())
        case "/api/views/entry-form":
            try check(path, answer, pages.forms.entry(asked["transaction_id"], ask: asked.filter { $0.key != "transaction_id" }))
        case "/api/views/account-form": try check(path, answer, pages.books.account(asked["account_id"]))
        case "/api/views/category-form": try check(path, answer, pages.books.category(asked["category_id"], kind: asked["root"] ?? ""))
        case "/api/tags/suggestions": try check(path, answer, pages.books.tags(asked["payee"] ?? ""))
        case "/api/categories/": try check(path, choices(answer), pages.forms.categories(asked["kind"]!))
        case "/api/transactions/payee-suggestions": try check(path, answer, pages.forms.suggestions(asked["payee"] ?? "", contactsOnly: false))
        case "/api/views/opening-form": try check(path, answer, pages.dealings.opening(asked["contact_id"]!, asked["transaction_id"]))
        default: return try one(pages, parts[0], asked, path, answer)
        }
        return true
    }

    /// A page about one thing: `/api/views/envelope/<id>` and the like.
    private func one(_ pages: BookPages, _ address: String, _ asked: [String: String], _ path: String, _ answer: Any) throws -> Bool {
        let parts = address.split(separator: "/").map(String.init).dropFirst()
        let last = parts.last!
        switch (parts.dropLast().joined(separator: "/"), last) {
        case ("views/envelope", _): try check(path, answer, pages.envelopes.envelope(last, month: asked["month"]))
        case ("envelopes/entries", _): try check(path, answer, pages.envelopes.split(last))
        case ("envelopes", _): try check(path, answer, pages.books.envelope(last))
        case ("views/categories", _): try check(path, answer, pages.sorting.category(last, month: asked["month"]))
        case (let of, "forgive") where of.hasPrefix("views/contacts/"):
            try check(path, answer, pages.dealings.forgive(String(of.split(separator: "/").last!), outside: asked["outside"] == "true"))
        case ("views/contacts", _): try check(path, answer, pages.contacts.contact(last))
        case ("views/transactions", _): try check(path, answer, pages.entries.entry(last))
        case (let of, "categories") where of.hasPrefix("transactions/"):
            try check(path, answer, pages.sorting.split(String(of.dropFirst("transactions/".count))))
        case (let of, _) where of.hasPrefix("views/contacts/") && of.hasSuffix("/entries"):
            try check(path, answer, pages.contacts.entry(String(of.split(separator: "/")[2]), last))
        default:
            XCTFail("\(path) is not compared")
            return false
        }
        return true
    }

    private func compare(_ name: String) throws {
        let example = try workedExample(name)
        let ledger = Ledger(try Tables().with(workedRows(example), without: []).rows)
        let exports = (example["exports"] as! [String: [String]]).mapValues { $0.joined(separator: "\n") }
        let first = exports["ledger"]!.split(separator: "\n")[0], day = CalendarDay(String(first.split(separator: " ").last!))!
        let made = Export(ledger: ledger, today: day)
        XCTAssertEqual(made.csv(), "\u{FEFF}" + exports["csv"]!, "\(name).csv")
        XCTAssertEqual(made.journal(), exports["ledger"], "\(name).ledger")
        var compared = 0
        for day in example["days"] as! [[String: Any]] {
            let pages = BookPages(ledger: ledger, today: CalendarDay(day["today"] as! String)!)
            for one in day["pages"] as! [[String: Any]] where try page(pages, one["path"] as! String, one["answer"]!) { compared += 1 }
        }
        XCTAssertGreaterThanOrEqual(compared, 10)
    }

    func testNewContact() throws { try compare("new-contact") }
    func testCards() throws { try compare("cards") }
    func testHousehold() throws { try compare("household") }
    func testMany() throws { try compare("many") }
}
