import XCTest
@testable import Finode

final class TypedTests: XCTestCase {
    func testTagsArePartedByCommasTrimmedAndKeptOnce() {
        XCTAssertEqual(tagsOf(" goa-trip, reimbursable ,, Goa-Trip"), ["goa-trip", "reimbursable"])
    }

    func testAnEmptyBoxHasNoTags() {
        XCTAssertEqual(tagsOf("  , "), [])
    }

    func testAnInviteLinkGivesItsToken() {
        XCTAssertEqual(inviteToken("https://finode.example/invite/abc123"), "abc123")
        XCTAssertEqual(inviteToken("  https://finode.example/invite/abc123/ "), "abc123")
        XCTAssertEqual(inviteToken("abc123"), "abc123")
        XCTAssertNil(inviteToken(""))
        XCTAssertNil(inviteToken("https://finode.example/people"))
    }
}
