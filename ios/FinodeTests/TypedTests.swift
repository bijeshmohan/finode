import XCTest
@testable import Finode

final class TypedTests: XCTestCase {
    func testTheNumberPadTypesDigitsOnePointAndAtMostTwoPlaces() {
        XCTAssertEqual(typedInto("174", "1,740", places: 2), "1740")
        XCTAssertEqual(typedInto("17.45", "17.456", places: 2), "17.45")
        XCTAssertEqual(typedInto("0", "05", places: 2), "5")
        XCTAssertEqual(typedInto("1", "₹", places: 2), "")
        XCTAssertEqual(typedInto("17", "17,", places: 2), "17.")
        XCTAssertEqual(typedInto("1234567890123", "12345678901234", places: 2), "1234567890123")
    }

    func testAnAmountHasTheDecimalsOfItsCurrency() {
        XCTAssertEqual(typedInto("150", "150.", places: 0), "150")
        XCTAssertEqual(typedInto("1.23", "1.234", places: 3), "1.234")
        XCTAssertEqual(typedAmount("150.00000000", places: 0), "150")
        XCTAssertEqual(typedAmount("1.25000000", places: 3), "1.250")
        XCTAssertEqual(typedAmount("12.00000000", places: 3), "12")
        XCTAssertEqual(typedAmount(nil, places: 2), "")
        XCTAssertEqual(startAmount("-1.5", places: 3), "1.5")
        XCTAssertEqual(startAmount("0.4", places: 0), "")
        XCTAssertEqual([0, 2, 3].map(amountPad), [.numberPad, .decimalPad, .decimalPad])
        XCTAssertEqual(["JPY", "INR", "KWD", nil].map { Books(today: "2026-12-31", currency: $0).places }, [0, 2, 3, 2])
    }

    func testAnAmountIsGroupedAsItIsTyped() {
        XCTAssertEqual(typedFigure("", .indian), "")
        XCTAssertEqual(typedFigure("124500.5", .indian), "1,24,500.5")
        XCTAssertEqual(typedFigure("1740.", .indian), "1,740.")
    }
}
