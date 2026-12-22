import XCTest
@testable import Finode

final class TypedTests: XCTestCase {
    func testTagsArePartedByCommasTrimmedAndKeptOnce() {
        XCTAssertEqual(tagsOf(" goa-trip, reimbursable ,, Goa-Trip"), ["goa-trip", "reimbursable"])
    }

    func testAnEmptyBoxHasNoTags() {
        XCTAssertEqual(tagsOf("  , "), [])
    }
}
