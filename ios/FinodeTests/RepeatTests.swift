import XCTest
@testable import Finode

final class RepeatTests: XCTestCase {
    func testTagsArePartedByCommasTrimmedAndKeptOnce() {
        XCTAssertEqual(tagsOf(" goa-trip, reimbursable ,, Goa-Trip"), ["goa-trip", "reimbursable"])
    }

    func testAnEmptyBoxHasNoTags() {
        XCTAssertEqual(tagsOf("  , "), [])
    }

    func testNeverRepeatingHasNoFrequency() {
        XCTAssertNil(RepeatChoice.never.frequency)
        XCTAssertEqual(RepeatChoice.monthly.frequency, "monthly")
    }
}
