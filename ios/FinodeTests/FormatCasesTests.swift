import XCTest
@testable import Finode

/// shared/examples/format_cases.json: the same answers as the server, the web app and the Android app. The simulator
/// reads the repository's own copy.
final class FormatCasesTests: XCTestCase {
    private var cases: [String: [[String?]]] = [:]

    override func setUpWithError() throws {
        let file = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
            .appendingPathComponent("shared/examples/format_cases.json")
        let raw = try JSONSerialization.jsonObject(with: Data(contentsOf: file)) as! [String: [[Any]]]
        cases = raw.mapValues { list in list.map { row in row.map { $0 as? String } } }
    }

    private func each(_ name: String, _ check: ([String?]) -> Void) {
        let list = cases[name] ?? []
        XCTAssertFalse(list.isEmpty, name)
        list.forEach(check)
    }

    func testMoney() {
        each("money") { c in XCTAssertEqual(formatMoney(c[0]!, c[1] == "indian" ? .indian : .western), c[2]) }
    }

    func testAmount() {
        each("amount") { c in XCTAssertEqual(withCurrency(c[0]!, c[1]), c[2]) }
    }

    func testShortAmount() {
        each("short_amount") { c in XCTAssertEqual(shortAmount(c[0]!, c[1]), c[2]) }
    }

    func testFriendlyDate() {
        each("friendly_date") { c in XCTAssertEqual(friendlyDate(c[0]!, today: c[1]!), c[2]) }
    }

    func testShortDate() {
        each("short_date") { c in XCTAssertEqual(shortDate(c[0]!, today: c[1]!), c[2]) }
    }

    func testDateChip() {
        each("date_chip") { c in XCTAssertEqual(dateChip(c[0]!, today: c[1]!), c[2]) }
    }

    func testSignedMoney() {
        XCTAssertEqual(signedMoney("1200", .indian, "INR", .incoming), "+₹1,200")
        XCTAssertEqual(signedMoney("-1234567.5", .indian, "INR", .outgoing), "−₹12,34,567.50")
        XCTAssertEqual(signedMoney("500", .indian, "INR", .none), "₹500")
        XCTAssertEqual(signedMoney("5", .western, "USD", .incoming), "+5 USD")
        XCTAssertEqual(sign(ofKind: "transfer"), Sign.none)
    }

    func testTyping() {
        XCTAssertEqual(cleanAmount("12.345", places: 2), "12.34")
        XCTAssertEqual(cleanAmount(".5", places: 2), "0.5")
        XCTAssertEqual(cleanAmount("005", places: 2), "5")
        XCTAssertEqual(cleanAmount("12.5", places: 0), "12")
        XCTAssertEqual(cleanAmount("₹1,200", places: 2), "1200")
    }
}
