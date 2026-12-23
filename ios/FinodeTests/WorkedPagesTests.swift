import XCTest
@testable import Finode

/// The repository's own copy of the worked examples, which the simulator can read.
func workedExample(_ name: String) throws -> [String: Any] {
    let file = URL(fileURLWithPath: #filePath)
        .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
        .appendingPathComponent("backend/tests/worked/\(name).json")
    return try JSONSerialization.jsonObject(with: Data(contentsOf: file)) as! [String: Any]
}

func workedRows(_ example: [String: Any]) -> [StoredRow] {
    (example["rows"] as! [String: [[String: Any]]]).flatMap { table, rows in rows.map { StoredRow(table: table, row: $0)! } }
}

/// backend/tests/worked: books, and what the server answers for every page on them. The phone's own pages, worked out
/// from the same rows, must say exactly the same.
final class WorkedPagesTests: XCTestCase {
    /// Compares one page with the server's answer to it, both as the app's own type.
    private func check<Page: Decodable>(_ path: String, _ answer: Any, _ mine: Page?, file: StaticString = #filePath, line: UInt = #line) throws {
        let theirs = try Api.decoder.decode(Page.self, from: JSONSerialization.data(withJSONObject: answer))
        let mine = try XCTUnwrap(mine, path)
        var (a, b) = ("", "")
        dump(theirs, to: &a)
        dump(mine, to: &b)
        if a != b {
            let (x, y) = (a.split(separator: "\n"), b.split(separator: "\n"))
            let at = zip(x, y).enumerated().first { $0.element.0 != $0.element.1 }?.offset ?? min(x.count, y.count)
            XCTFail("\(path)\nthe server:\n\(x.dropFirst(max(0, at - 6)).prefix(9).joined(separator: "\n"))"
                + "\nthe phone:\n\(y.dropFirst(max(0, at - 6)).prefix(9).joined(separator: "\n"))", file: file, line: line)
        }
    }

    /// False for a page the phone does not work out itself yet.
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
        default: return false
        }
        return true
    }

    private func compare(_ name: String) throws {
        let example = try workedExample(name)
        let ledger = Ledger(try Tables().with(workedRows(example), without: []).rows)
        var compared = 0
        for day in example["days"] as! [[String: Any]] {
            let pages = BookPages(ledger: ledger, today: CalendarDay(day["today"] as! String)!)
            for one in day["pages"] as! [[String: Any]] where try page(pages, one["path"] as! String, one["answer"]!) { compared += 1 }
        }
        XCTAssertGreaterThanOrEqual(compared, 10)
    }

    func testNewPerson() throws { try compare("new-person") }
    func testCards() throws { try compare("cards") }
    func testHousehold() throws { try compare("household") }
    func testMany() throws { try compare("many") }
}
