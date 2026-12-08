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

    func testAnInviteLinkGivesItsToken() {
        XCTAssertEqual(inviteToken("https://finode.example/invite/abc123"), "abc123")
        XCTAssertEqual(inviteToken("  https://finode.example/invite/abc123/ "), "abc123")
        XCTAssertEqual(inviteToken("abc123"), "abc123")
        XCTAssertNil(inviteToken(""))
        XCTAssertNil(inviteToken("https://finode.example/people"))
    }
}
