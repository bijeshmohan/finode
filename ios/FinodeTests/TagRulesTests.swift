import XCTest
@testable import Finode

final class TagRulesTests: XCTestCase {
    func testCleansWhatWasTyped() {
        XCTAssertEqual(TagRules.clean(" #Goa Trip "), "goa-trip")
    }

    func testTheOwnersRules() {
        for good in ["goa-trip", "diwali-2025", "a", "x1"] { XCTAssertTrue(TagRules.isTag(good), good) }
        XCTAssertEqual(TagRules.problem("2026-goa"), "A tag starts with a letter")
        XCTAssertEqual(TagRules.problem("-goa"), "A tag starts with a letter")
        XCTAssertEqual(TagRules.problem("goa_trip"), "Only letters, digits and hyphens")
        XCTAssertEqual(TagRules.problem("goa--trip"), "No two hyphens together")
        XCTAssertEqual(TagRules.problem("goa-"), "A tag can't end with a hyphen")
        XCTAssertEqual(TagRules.problem(String(repeating: "a", count: 31)), "Up to 30 letters")
        XCTAssertNil(TagRules.problem(""))
        XCTAssertFalse(TagRules.isTag(""))
    }
}
