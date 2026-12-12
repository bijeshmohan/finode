import XCTest
@testable import Finode

final class MonthPickerTests: XCTestCase {
    func testTheMonthAloneNamesItsYearOnlyWhenNotThisYears() {
        XCTAssertEqual(monthLabel("2026-12", thisMonth: "2026-12"), "December")
        XCTAssertEqual(monthLabel("2025-03", thisMonth: "2026-12"), "March 2025")
    }

    func testACardsCyclesDecodeForTheMenuAndAnOlderServerSendsNone() throws {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        let base = """
        "start": "2026-11-02", "end": "2026-12-01", "current": true, "latest_statement": false, "spent": "1250.00",
        "paid": "0.00", "statement_balance": null, "due_date": null, "previous": "2026-11-01", "next": null
        """
        let withCycles = try decoder.decode(CardCycle.self, from: Data("""
        {\(base), "cycles": [
          {"start": "2026-11-02", "end": "2026-12-01", "current": true, "spent": "1250.00", "statement_balance": null},
          {"start": "2026-10-02", "end": "2026-11-01", "current": false, "spent": "900.00", "statement_balance": "700.00"}
        ]}
        """.utf8))
        XCTAssertEqual(withCycles.cycles?.map(\.end), ["2026-12-01", "2026-11-01"])
        XCTAssertEqual(withCycles.cycles?.last?.statementBalance, "700.00")
        let older = try decoder.decode(CardCycle.self, from: Data("{\(base)}".utf8))
        XCTAssertNil(older.cycles)
    }
}
