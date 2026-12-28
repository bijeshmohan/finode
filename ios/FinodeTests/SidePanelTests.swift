import SwiftUI
import UIKit
import XCTest
@testable import Finode

/// The side panel (2026-12-27): what the bar holds, where the panel leads, and the page sliding aside for it.
@MainActor
final class SidePanelTests: XCTestCase {
    private var window: UIWindow?

    override func tearDown() {
        window?.isHidden = true
        window = nil
        super.tearDown()
    }

    // MARK: - Where a choice leads

    func testContactsAndTagsOpenOverTheTabAndLeaveWithIt() {
        var at = Whereabouts(tab: .accounts)
        XCTAssertEqual(at.place, .tab(.accounts))
        at.go(.contacts)
        XCTAssertEqual(at.place, .contacts)
        XCTAssertEqual(at.tab, .accounts)
        XCTAssertTrue(at.onMainPage)
        at.go(.tags)
        XCTAssertEqual(at.place, .tags)
        at.go(.tab(.categories))
        XCTAssertEqual(at.place, .tab(.categories))
        at.go(.tab(.accounts))
        XCTAssertEqual(at.place, .tab(.accounts), "Accounts still shows Tags")
    }

    func testChoosingTheTabUnderContactsShowsItAgain() {
        var at = Whereabouts(tab: .budgets)
        at.go(.contacts)
        at.go(.tab(.budgets))
        XCTAssertEqual(at.place, .tab(.budgets))
    }

    func testAnotherTabKeepsThePagesOpenOnIt() {
        var at = Whereabouts(tab: .accounts, paths: [.accounts: [.account("a")]])
        XCTAssertFalse(at.onMainPage)
        at.go(.tab(.categories))
        at.go(.tab(.accounts))
        XCTAssertEqual(at.paths[.accounts], [.account("a")])
        at.paths[.accounts] = [.mainContacts, .contact("p")]
        XCTAssertFalse(at.onMainPage, "A contact's page has Back, not the menu")
        XCTAssertEqual(at.place, .contacts)
    }

    // MARK: - On screen

    func testTheBarHasTheFourTabsAndAdd() async throws {
        let bar = try await tabBar(menu: false)
        let items = try XCTUnwrap(bar.items)
        XCTAssertEqual(items.map(name), ["Envelopes", "Accounts", "Transactions", "Categories", "Add"], "VoiceOver has no name for a tab")
        XCTAssertEqual(items.prefix(4).map { $0.title ?? "" }, ["", "", "", ""], "A name shows in the bar")
        for (i, item) in items.enumerated() { print("TMP item \(i) title=\(item.title ?? "nil") label=\(item.accessibilityLabel ?? "nil") image=\(String(describing: item.image?.size))") }
        if let lib = dlopen("/usr/lib/libAccessibility.dylib", RTLD_NOW), let f = dlsym(lib, "_AXSSetAutomationEnabled") {
            unsafeBitCast(f, to: (@convention(c) (Int32) -> Void).self)(1)
            try await Task.sleep(for: .milliseconds(1500))
        } else { print("TMP no ax") }
        for item in items { print("TMP ax item \(item.accessibilityLabel ?? "nil")") }
        dump(bar, 0)
        shoot("light")
        window?.overrideUserInterfaceStyle = .dark
        try await Task.sleep(for: .milliseconds(1000))
        shoot("dark")
        window?.overrideUserInterfaceStyle = .light
        XCTAssertEqual(try left(of: bar), 0, accuracy: 1)
    }

    func testThePageAndItsBarSlideAsideForThePanel() async throws {
        let bar = try await tabBar(menu: true)
        let width = try XCTUnwrap(window).bounds.width
        XCTAssertGreaterThan(try left(of: bar), width * 0.7)
        XCTAssertLessThan(try left(of: bar), width * 0.9, "Nothing of the page is left to tap")
    }

    func testTheTransactionsShortcutOpensItsTab() async throws {
        // Its own: the app that hosts the tests is open too, and takes what the shared one is asked.
        let quick = QuickActions()
        let bar = try await tabBar(menu: true, quick: quick)
        quick.pending = "transactions"
        try await Task.sleep(for: .milliseconds(1500))
        XCTAssertEqual(bar.selectedItem.map(name), "Transactions")
        // The page springs back a little past its place before it rests, for longer on a busy Mac.
        for _ in 0..<20 {
            if abs(try left(of: bar)) <= 1 { break }
            try await Task.sleep(for: .milliseconds(250))
        }
        XCTAssertEqual(try left(of: bar), 0, accuracy: 1, "The panel stayed open")
        XCTAssertNil(quick.pending)
    }

    /// Picked from the panel, Contacts is a main page: no Back, and the ≡ in its place.
    func testContactsFromThePanelHasTheMenuNotBack() async throws {
        let bar = try await tabBar(at: Whereabouts(tab: .accounts, paths: [.accounts: [.mainContacts]]))
        XCTAssertEqual(bar.selectedItem.map(name), "Accounts")
        let tops = views(UINavigationBar.self, in: try XCTUnwrap(window)).compactMap(\.topItem)
        let contacts = try XCTUnwrap(tops.first { $0.title == "Contacts" }, "\(tops.map(\.title))")
        XCTAssertTrue(contacts.hidesBackButton)
        XCTAssertFalse(contacts.leadingItemGroups.isEmpty, "The menu button is missing")
    }

    /// A change that couldn't be saved is told above the tab bar, never over the buttons at the top (2026-12-28), and only
    /// while there is one.
    func testAStuckChangeIsToldAboveTheTabBar() async throws {
        let bar = try await tabBar()
        let window = try XCTUnwrap(window)
        XCTAssertNil(try redRows(in: window), "Told with nothing stuck")
        made.show([Waiting(key: "k", action: .delete(id: "e", basedOn: 1), made: Date(), today: "2026-12-27", saved: nil, stuck: Stuck(reason: "No"))])
        try await Task.sleep(for: .milliseconds(1500))
        let rows = try XCTUnwrap(try redRows(in: window), "Nothing says so")
        XCTAssertGreaterThan(rows.lowerBound, window.bounds.midY)
        XCTAssertLessThanOrEqual(rows.upperBound, bar.convert(bar.bounds, to: window).midY)
        made.show([])
        try await Task.sleep(for: .milliseconds(1500))
        XCTAssertNil(try redRows(in: window), "Still told once settled")
    }

    // MARK: - Parts

    private let made = Changes()

    /// The rows of the screen with anything drawn in the red of what went wrong, from the first to the last. SwiftUI tells a
    /// unit test nothing of its texts (it fills in what VoiceOver reads only while that is on), so this looks at the picture.
    private func redRows(in window: UIWindow) throws -> ClosedRange<CGFloat>? {
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        let picture = UIGraphicsImageRenderer(bounds: window.bounds, format: format).image { _ in
            window.drawHierarchy(in: window.bounds, afterScreenUpdates: true)
        }
        let image = try XCTUnwrap(picture.cgImage)
        let (width, height) = (image.width, image.height)
        var pixels = [UInt8](repeating: 0, count: width * height * 4)
        try pixels.withUnsafeMutableBytes { bytes in
            let context = try XCTUnwrap(CGContext(data: bytes.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                                                  space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
            context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
        }
        let red = (0..<height).filter { y in
            (0..<width).contains { x in
                let at = (y * width + x) * 4
                return Int(pixels[at]) > Int(pixels[at + 1]) + 60 && Int(pixels[at]) > Int(pixels[at + 2]) + 60
            }
        }
        guard let first = red.first, let last = red.last else { return nil }
        return CGFloat(first)...CGFloat(last)
    }

    private func tabBar(at: Whereabouts = Whereabouts(), menu: Bool = false, quick: QuickActions? = nil) async throws -> UITabBar {
        let api = Api(base: URL(string: "http://127.0.0.1:9")!, changes: made, booksFile: noBooks(), onSession: { _ in })
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        let window = UIWindow(windowScene: scene)
        window.overrideUserInterfaceStyle = .light
        self.window = window
        window.rootViewController = UIHostingController(rootView:
            Tabs(api: api, books: Books(today: "2026-12-27", currency: "INR"), who: Who(email: nil), at: at, menu: menu, quick: quick ?? QuickActions())
                .environmentObject(made).tint(Tokens.text))
        window.makeKeyAndVisible()
        try await Task.sleep(for: .milliseconds(2000))
        return try XCTUnwrap(views(UITabBar.self, in: window).first)
    }

    private func dump(_ view: UIView, _ depth: Int) {
        guard let window else { return }
        print("TMP " + String(repeating: " ", count: depth) + "\(type(of: view)) \(view.convert(view.bounds, to: window)) label=\(view.accessibilityLabel ?? "nil")")
        for v in view.subviews { dump(v, depth + 1) }
    }

    private func shoot(_ name: String) {
        guard let window else { return }
        let format = UIGraphicsImageRendererFormat()
        format.scale = 2
        let data = UIGraphicsImageRenderer(bounds: window.bounds, format: format).jpegData(withCompressionQuality: 0.8) { _ in
            window.drawHierarchy(in: window.bounds, afterScreenUpdates: true)
        }
        let text = Array(data.base64EncodedString())
        for i in stride(from: 0, to: text.count, by: 800) { print("PIC \(name) " + String(text[i..<min(i + 800, text.count)])) }
    }

    /// What VoiceOver calls a tab.
    private func name(_ item: UITabBarItem) -> String { item.accessibilityLabel ?? item.title ?? "" }

    private func left(of bar: UITabBar) throws -> CGFloat {
        bar.convert(bar.bounds, to: try XCTUnwrap(window)).minX
    }

    private func views<V: UIView>(_ type: V.Type, in view: UIView) -> [V] {
        ((view as? V).map { [$0] } ?? []) + view.subviews.flatMap { views(type, in: $0) }
    }
}
