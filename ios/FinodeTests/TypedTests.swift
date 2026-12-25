import XCTest
@testable import Finode

final class TypedTests: XCTestCase {
    func testTagsArePartedByCommasTrimmedAndKeptOnce() {
        XCTAssertEqual(tagsOf(" goa-trip, reimbursable ,, Goa-Trip"), ["goa-trip", "reimbursable"])
    }

    func testAnEmptyBoxHasNoTags() {
        XCTAssertEqual(tagsOf("  , "), [])
    }

    func testTheNumberPadTypesDigitsOnePointAndAtMostTwoPlaces() {
        XCTAssertEqual(typedInto("174", "1,740"), "1740")
        XCTAssertEqual(typedInto("17.45", "17.456"), "17.45")
        XCTAssertEqual(typedInto("0", "05"), "5")
        XCTAssertEqual(typedInto("1", "₹"), "")
        XCTAssertEqual(typedInto("17", "17,"), "17.")
        XCTAssertEqual(typedInto("1234567890123", "12345678901234"), "1234567890123")
    }

    func testAnAmountIsGroupedAsItIsTyped() {
        XCTAssertEqual(typedFigure("", .indian), "")
        XCTAssertEqual(typedFigure("124500.5", .indian), "1,24,500.5")
        XCTAssertEqual(typedFigure("1740.", .indian), "1,740.")
    }
}
