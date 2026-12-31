import SwiftUI
import XCTest
@testable import Finode

/// How many pixels of a page with only this part on it are in ink.
@MainActor
func ink(_ part: some View) async throws -> Int {
    let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
    let window = UIWindow(windowScene: scene)
    window.overrideUserInterfaceStyle = .light
    window.rootViewController = UIHostingController(rootView: part)
    window.makeKeyAndVisible()
    defer { window.isHidden = true }
    try await Task.sleep(for: .seconds(1))
    let picture = UIGraphicsImageRenderer(bounds: window.bounds).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: true) }
    let image = try XCTUnwrap(picture.cgImage)
    var grey = [UInt8](repeating: 255, count: image.width * image.height)
    let page = try XCTUnwrap(CGContext(data: &grey, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: image.width,
                                       space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue))
    page.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
    return grey.count { $0 < 160 }
}

/// Parts that show only when something went wrong or is gone, drawn on their own: each has words or a button to be seen.
@MainActor
final class DrawnTests: XCTestCase {
    func testWhatIsGoneSaysSo() async throws {
        let blank = try await ink(Color.white), said = try await ink(GoneError(what: "account"))
        XCTAssertGreaterThan(said, blank + 200)
    }

    func testAListsEndThatCouldNotBeReadOffersToTryAgain() async throws {
        let blank = try await ink(Color.white), said = try await ink(LoadsMore(failed: true, retry: {}, more: {}))
        XCTAssertGreaterThan(said, blank + 100)
    }

    func testAListsEndAsksForTheRestByItself() async throws {
        var asked = 0
        _ = try await ink(LoadsMore(failed: false, retry: {}, more: { asked += 1 }))
        XCTAssertEqual(asked, 1)
    }

    func testTheNextPartIsAskedForSomeWayBeforeTheEnd() {
        struct Line: Identifiable { let id: Int }
        XCTAssertEqual(LoadsMore.early((1...30).map(Line.init)), 20)
        XCTAssertNil(LoadsMore.early((1...10).map(Line.init)))
    }
}
