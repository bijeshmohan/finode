import XCTest
@testable import Finode

final class KindsTests: XCTestCase {
    func testEachSideOffersWhatTheKindTakes() {
        let titles = ["Cash", "Credit", "Reserve", "Loan", "Equity", "Contacts", "Income", "Expenses"]
        let groups = titles.map { PickGroup(title: $0, options: [PickOption(id: $0, label: $0, balance: nil)]) }
        XCTAssertEqual(offered(side(.expense, .from), groups).map(\.title), ["Cash", "Credit", "Reserve", "Loan"])
        XCTAssertEqual(offered(side(.expense, .to), groups).map(\.title), ["Expenses"])
        XCTAssertEqual(offered(side(.income, .from), groups).map(\.title), ["Income"])
        XCTAssertEqual(offered(side(.transfer, .to), groups).map(\.title), ["Cash", "Credit", "Reserve", "Loan", "Contacts"])
        XCTAssertEqual(categoryPart(.income), .from)
        XCTAssertNil(categoryPart(.transfer))
    }

    func testTheRowsAreSentInTheServersWords() throws {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        encoder.outputFormatting = .sortedKeys
        let json = String(data: try encoder.encode(EntryRow(choice: nil, side: "debit", amount: "5", categoryId: "x")),
                          encoding: .utf8)
        XCTAssertEqual(json, #"{"amount":"5","category_id":"x","side":"debit"}"#)
    }
}
