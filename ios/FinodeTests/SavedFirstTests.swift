import XCTest
@testable import Finode

/// A place for books that has none yet. The app the tests run in has opened its own, and every page would show those.
func noBooks() -> URL {
    FileManager.default.temporaryDirectory.appendingPathComponent("\(UUID().uuidString)/books.db")
}

/// Pages open on the phone's copy at once (2026-12-13): `savedCopy` answers from the copy without the server.
@MainActor
final class SavedFirstTests: XCTestCase {
    // An address nothing answers at: a read that reached for the network would fail.
    private let base = URL(string: "http://127.0.0.1:9")!

    private func api() -> Api {
        Api(base: base, changes: Changes(), booksFile: noBooks(), onSession: { _ in })
    }

    override func tearDown() {
        ViewCache().clear()
        super.tearDown()
    }

    func testAPageThePhoneKeptOpensFromItsCopy() async {
        let json = #"{"default_currency": "INR", "first_name": "Asha", "last_name": null, "account_type_order": []}"#
        ViewCache().write("http://127.0.0.1:9/api/profile/", Data(json.utf8))
        let api = api()
        let copy = await savedCopy { try await api.profile() }
        XCTAssertEqual(copy?.firstName, "Asha")
        XCTAssertEqual(copy?.defaultCurrency, "INR")
    }

    func testOnlyOldCopiesAreClearedAway() {
        let cache = ViewCache()
        cache.write("one", Data("1".utf8))
        cache.forget(before: Date(timeIntervalSinceNow: -60))
        XCTAssertNotNil(cache.read("one"))
        cache.forget(before: Date(timeIntervalSinceNow: 60))
        XCTAssertNil(cache.read("one"))
    }

    func testAPageNeverOpenedHasNoCopy() async {
        let api = api()
        let copy = await savedCopy { try await api.accounts() }
        XCTAssertNil(copy)
    }
}
