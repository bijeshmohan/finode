import SwiftUI
import UIKit
import XCTest
@testable import Finode

/// The months as bars (2026-12-28): which six are seen, and where the year is said.
final class PeriodBarsTests: XCTestCase {
    private let bars = PeriodBar.months((["2025-11", "2025-12"] + (1...11).map { String(format: "2026-%02d", $0) }).map { MonthBar(month: $0, amount: "250.00") }, shown: "2026-11")

    func testTheYearIsSaidUnderTheFirstInViewAndWhereAnotherStarts() {
        let window = BarWindow(bars: bars)
        func under(_ start: Double) -> [String?] {
            let seen = window.seen(start)
            return seen.map { window.year(under: $0, seen: seen, thisYear: "2026") }
        }
        XCTAssertEqual(under(0), ["2025", nil, "2026", nil, nil, nil])
        XCTAssertEqual(under(1), ["2025", "2026", nil, nil, nil, nil])
        XCTAssertEqual(under(2), [nil, nil, nil, nil, nil, nil])
    }

    func testTheBarsMoveOnlyToShowTheMonthChosen() {
        let window = BarWindow(bars: bars)
        XCTAssertEqual(window.start("2026-11", from: nil), 7) // this month and the five before it
        XCTAssertEqual(window.start("2026-03", from: 2), 2) // in view already
        XCTAssertEqual(window.start("2025-11", from: 7), 0)
        XCTAssertEqual(window.start("2026-11", from: 0), 7)
        XCTAssertEqual(window.start("2026-02", from: 7), 1)
    }

    func testFewerThanSixStandAtTheRight() {
        let few = BarWindow(bars: Array(bars.suffix(2)))
        XCTAssertEqual(few.domain, -4...2)
        XCTAssertEqual(few.start("2026-11", from: nil), -4)
        XCTAssertEqual(few.seen(-4), 0..<2)
    }

    func testTheOnlyMonthHasNoBarsUnlessAnotherIsShown() {
        let one = [MonthBar(month: "2026-11", amount: "5.00")]
        XCTAssertEqual(PeriodBar.months(one, shown: "2026-11"), [])
        XCTAssertEqual(PeriodBar.months(one, shown: "2026-02").count, 1)
    }

    func testACardsBillsAreNamedByTheirStatementsMonth() {
        let open = CycleChoice(start: "2026-10-16", end: "2026-11-15", current: true, spent: "90.00", statementBalance: nil)
        let last = CycleChoice(start: "2026-09-16", end: "2026-10-15", current: false, spent: "70.00", statementBalance: "120.00")
        XCTAssertEqual(PeriodBar.bills([open, last]).map(\.name), ["Oct", "Now"])
        XCTAssertEqual(PeriodBar.bills([open, last]).map(\.amount), ["120.00", "90.00"])
        XCTAssertEqual(PeriodBar.bills([open]), [])
    }
}

/// The bars grow from their foot when a page is opened (2026-12-29), and stand at once when they did so before.
@MainActor
final class GrowingBarsTests: XCTestCase {
    private struct Page: View {
        @State var start: Double?
        var body: some View {
            PeriodBars(bars: PeriodBar.months((1...11).map { MonthBar(month: String(format: "2026-%02d", $0), amount: "\($0)50.00") }, shown: "2026-11"),
                       selected: "2026-11", books: Books(today: "2026-11-13", currency: "INR"), start: $start) { _ in }
                .padding()
                // Ten times slower, so that a slow Mac sees it on the way too.
                .transaction { $0.animation = $0.animation?.speed(0.1) }
        }
    }

    private var window: UIWindow?
    private var shots = 0

    override func tearDown() {
        window?.isHidden = true
        window = nil
        super.tearDown()
    }

    func testTheBarsGrowOnceWhenTheirPageIsOpened() async throws {
        try XCTSkipIf(UIAccessibility.isReduceMotionEnabled, "Nothing moves then")
        // First the bars that grew before: the first chart of all takes seconds to be drawn at all.
        let again = try await inks(start: 5, for: 6).filter { $0 > 0 }
        let full = try XCTUnwrap(again.last)
        XCTAssertGreaterThan(full, 1000)
        XCTAssertGreaterThan(try XCTUnwrap(again.min()), full * 9 / 10, "\(again)")

        let opened = try await inks(start: nil, for: 8)
        print("TRY again \(again) opened \(opened)") // Temporary
        XCTAssertTrue(opened.contains { $0 < full / 4 }, "\(opened)")
        XCTAssertTrue(opened.contains { $0 > full / 4 && $0 < full * 9 / 10 }, "\(opened)")
        XCTAssertEqual(Double(try XCTUnwrap(opened.last)), Double(full), accuracy: Double(full) / 10)
    }

    /// How many points are in ink (the bar of the month shown) every now and then, from when the bars come.
    private func inks(start: Double?, for seconds: TimeInterval) async throws -> [Int] {
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        self.window?.isHidden = true
        let window = UIWindow(windowScene: scene)
        window.overrideUserInterfaceStyle = .light
        self.window = window
        window.rootViewController = UIHostingController(rootView: Page(start: start))
        window.makeKeyAndVisible()
        var found: [Int] = []
        let began = Date()
        while Date().timeIntervalSince(began) < seconds {
            found.append(try ink(in: window))
            try await Task.sleep(for: .milliseconds(200))
        }
        return found
    }

    private func ink(in window: UIWindow) throws -> Int {
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        let picture = UIGraphicsImageRenderer(bounds: window.bounds, format: format).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: false) }
        shots += 1 // Temporary
        print("SHOT-BEGIN grow\(shots)\nSHOT:\(UIImage(cgImage: picture.cgImage!.cropping(to: CGRect(x: 0, y: window.bounds.midY - 90, width: window.bounds.width, height: 180))!).jpegData(compressionQuality: 0.5)!.base64EncodedString())\nSHOT-END")
        let image = try XCTUnwrap(picture.cgImage)
        var px = [UInt8](repeating: 255, count: image.width * image.height)
        let context = try XCTUnwrap(CGContext(data: &px, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: image.width,
                                              space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue))
        context.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        return px.count { $0 < 60 }
    }
}
