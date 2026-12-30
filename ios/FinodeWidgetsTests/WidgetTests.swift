import SwiftUI
import UIKit
import WidgetKit
import XCTest

/// The home screen and lock screen widgets, drawn in every size from what the app saved. A widget can't be read back as
/// text, so what it says is held by its picture: two snapshots that say something different never look the same.
@MainActor
final class WidgetTests: XCTestCase {
    private let sizes: [WidgetFamily: CGSize] = [
        .systemSmall: CGSize(width: 158, height: 158), .systemMedium: CGSize(width: 338, height: 158),
        .accessoryRectangular: CGSize(width: 172, height: 76), .accessoryInline: CGSize(width: 234, height: 26),
    ]

    override func setUp() async throws { forget() }
    override func tearDown() async throws { forget() }

    // MARK: What the app saved

    func testTheWidgetsReadWhatTheAppSaved() {
        XCTAssertNil(WidgetSnapshot.load())
        XCTAssertNil(SnapshotProvider.entry(preview: false).snapshot, "Nothing saved yet: it asks to open finode")
        XCTAssertEqual(SnapshotProvider.entry(preview: true).snapshot?.figure, "₹18,240", "The gallery shows an example")

        let mine = snapshot(figure: "₹500")
        XCTAssertTrue(mine.save())
        XCTAssertEqual(SnapshotProvider.entry(preview: false).snapshot, mine)
        XCTAssertEqual(SnapshotProvider.entry(preview: true).snapshot, mine, "Once there is something, the gallery shows it")
    }

    func testTheSameWordsAreNotSavedTwice() {
        XCTAssertTrue(snapshot(figure: "₹500").save())
        XCTAssertFalse(snapshot(figure: "₹500").save(), "Only its time is new, so nothing is redrawn")
        XCTAssertTrue(snapshot(figure: "₹400").save())
    }

    func testTheTimelineIsWhatWasSaved() {
        XCTAssertTrue(snapshot(figure: "₹500").save())
        let timeline = SnapshotProvider.timeline()
        XCTAssertEqual(timeline.entries.map(\.snapshot?.figure), ["₹500"])
    }

    // MARK: Left to spend

    func testLeftToSpendSaysEverythingInEverySize() throws {
        let plain = snapshot()
        for family in [WidgetFamily.systemSmall, .systemMedium, .accessoryRectangular, .accessoryInline] {
            let drawn = try left(plain, family)
            XCTAssertNotEqual(drawn, try left(nil, family), "\(family): nothing saved asks to open finode")
            XCTAssertNotEqual(drawn, try left(snapshot(figure: "₹500"), family), "\(family): the figure")
            XCTAssertNotEqual(drawn, try left(snapshot(label: "Over budget", over: true), family), "\(family): over the budget")
            XCTAssertNotEqual(drawn, try left(snapshot(percent: nil, pace: nil), family), "\(family): no budget, only what was spent")
            XCTAssertNotEqual(drawn, try left(nothing, family), "\(family): nothing filled or spent")
            guard family != .accessoryInline else { continue }
            XCTAssertNotEqual(drawn, try left(snapshot(percent: 80), family), "\(family): how far the bar runs")
            XCTAssertNotEqual(drawn, try left(snapshot(pace: nil), family), "\(family): where the month has got to")
        }
    }

    func testOnlyMoneyOverTheBudgetIsRed() throws {
        for family in [WidgetFamily.systemSmall, .systemMedium] {
            XCTAssertEqual(red(try left(snapshot(), family)), 0)
            XCTAssertGreaterThan(red(try left(snapshot(label: "Over budget", over: true), family)), 100)
        }
    }

    func testTheBarStaysInsideTheWidget() throws {
        XCTAssertEqual(try left(snapshot(percent: 100, pace: 100), .systemSmall), try left(snapshot(percent: 240, pace: 130), .systemSmall))
        XCTAssertEqual(try left(snapshot(percent: 0, pace: 0), .systemSmall), try left(snapshot(percent: -5, pace: -1), .systemSmall))
    }

    func testOnlyTheWideWidgetSaysWhatIsNext() throws {
        let one = snapshot(coming: [rent]), other = snapshot(coming: [netflix])
        XCTAssertNotEqual(try left(one, .systemMedium), try left(other, .systemMedium))
        XCTAssertEqual(try left(one, .systemSmall), try left(other, .systemSmall))
    }

    // MARK: Coming up

    func testComingUpListsWhatFits() throws {
        let two = snapshot(coming: [rent, netflix]), three = snapshot(coming: [rent, netflix, gym])
        XCTAssertNotEqual(try coming(two, .systemMedium), try coming(three, .systemMedium))
        XCTAssertEqual(
            try coming(snapshot(coming: [rent, netflix, gym], count: 3), .systemSmall),
            try coming(snapshot(coming: [rent, netflix], count: 3), .systemSmall), "The small one has room for two")
        XCTAssertNotEqual(try coming(two, .systemSmall), try coming(snapshot(coming: [rent, netflix], count: 9), .systemSmall), "how many in all")
    }

    func testComingUpSaysSoWhenNothingIsDue() throws {
        let december = try coming(snapshot(), .systemSmall)
        XCTAssertNotEqual(december, try coming(snapshot(month: "January"), .systemSmall))
        XCTAssertNotEqual(december, try coming(nil, .systemSmall))
    }

    // MARK: What the phone offers

    func testBothWidgetsAreOffered() {
        func said(_ one: Any) -> String {
            var text = ""
            dump(one, to: &text)
            return text
        }
        let both = said(FinodeWidgets().body)
        XCTAssertTrue(both.contains("LeftToSpendWidget") && both.contains("ComingUpWidget"), both)
        let (left, coming) = (said(LeftToSpendWidget().body), said(ComingUpWidget().body))
        XCTAssertTrue(left.contains("LeftToSpend"), left)
        XCTAssertTrue(coming.contains("ComingUp"), coming)
    }

    // MARK: Parts

    private let rent = WidgetSnapshot.Coming(day: "Tomorrow", title: "Rent", amount: "₹22,000")
    private let netflix = WidgetSnapshot.Coming(day: "Fri 18", title: "Netflix", amount: "₹649")
    private let gym = WidgetSnapshot.Coming(day: "Sat 19", title: "Gym", amount: "₹1,200")

    private var nothing: WidgetSnapshot {
        snapshot(figure: "No budget yet", percent: nil, pace: nil, hint: "Fill an envelope to see what is left.")
    }

    private func snapshot(
        label: String = "Left to spend", figure: String = "₹18,240", over: Bool = false, percent: Int? = 42, pace: Int? = 60,
        month: String = "December", coming: [WidgetSnapshot.Coming] = [], count: Int? = nil, hint: String? = nil
    ) -> WidgetSnapshot {
        WidgetSnapshot(
            label: label, figure: figure, over: over, percent: percent, pace: pace, month: month, coming: coming,
            comingCount: count ?? coming.count, updated: .now, hint: hint)
    }

    private func left(_ snapshot: WidgetSnapshot?, _ family: WidgetFamily) throws -> Data {
        try picture(LeftToSpendView(snapshot: snapshot, family: family), family)
    }

    private func coming(_ snapshot: WidgetSnapshot?, _ family: WidgetFamily) throws -> Data {
        try picture(ComingUpView(snapshot: snapshot, family: family), family)
    }

    /// The view's pixels, four bytes each, on white.
    private func picture(_ view: some View, _ family: WidgetFamily) throws -> Data {
        let size = try XCTUnwrap(sizes[family])
        let renderer = ImageRenderer(content: view.frame(width: size.width, height: size.height).background(.white).environment(\.colorScheme, .light))
        let image = try XCTUnwrap(renderer.cgImage)
        var pixels = Data(count: image.width * image.height * 4)
        try pixels.withUnsafeMutableBytes { bytes in
            let context = try XCTUnwrap(CGContext(
                data: bytes.baseAddress, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: image.width * 4,
                space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
            context.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        }
        return pixels
    }

    private func red(_ pixels: Data) -> Int {
        let bytes = [UInt8](pixels)
        return stride(from: 0, to: bytes.count, by: 4).count { Int(bytes[$0]) > Int(bytes[$0 + 1]) + 60 && Int(bytes[$0]) > Int(bytes[$0 + 2]) + 60 }
    }

    private func forget() {
        guard let group = Bundle.main.object(forInfoDictionaryKey: "FinodeAppGroup") as? String else { return XCTFail("The app names no group") }
        UserDefaults(suiteName: group)?.removeObject(forKey: "widgetSnapshot")
    }
}
