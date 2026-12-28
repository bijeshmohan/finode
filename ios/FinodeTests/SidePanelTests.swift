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
        XCTAssertEqual(bar.items?.compactMap(\.title), ["Envelopes", "Accounts", "Transactions", "Categories", "Add"])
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
        XCTAssertEqual(bar.selectedItem?.title, "Transactions")
        XCTAssertEqual(try left(of: bar), 0, accuracy: 1, "The panel stayed open")
        XCTAssertNil(quick.pending)
    }

    /// Picked from the panel, Contacts is a main page: no Back, and the ≡ in its place.
    func testContactsFromThePanelHasTheMenuNotBack() async throws {
        let bar = try await tabBar(at: Whereabouts(tab: .accounts, paths: [.accounts: [.mainContacts]]))
        XCTAssertEqual(bar.selectedItem?.title, "Accounts")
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
        func told() -> [CGRect] { frames(of: "1 change couldn’t be saved", in: window) }
        XCTAssertEqual(told(), [])
        made.show([Waiting(key: "k", action: .delete(id: "e", basedOn: 1), made: Date(), today: "2026-12-27", saved: nil, stuck: Stuck(reason: "No"))])
        try await Task.sleep(for: .milliseconds(1500))
        let shot = UIGraphicsImageRenderer(bounds: window.bounds, format: { let f = UIGraphicsImageRendererFormat(); f.scale = 1.5; return f }()).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: true) }
        let text = shot.jpegData(compressionQuality: 0.6)!.base64EncodedString()
        var from = text.startIndex
        while from < text.endIndex { let to = text.index(from, offsetBy: 900, limitedBy: text.endIndex) ?? text.endIndex; print("SHOT:" + text[from..<to]); from = to }
        let place = try XCTUnwrap(told().first, "Nothing says so")
        XCTAssertGreaterThan(place.midY, window.bounds.midY)
        XCTAssertLessThanOrEqual(place.midY, bar.convert(bar.bounds, to: window).midY)
        made.show([])
        try await Task.sleep(for: .milliseconds(1500))
        XCTAssertEqual(told(), [])
    }

    // MARK: - Parts

    private let made = Changes()

    /// Where something is that VoiceOver would read as `label`.
    private func frames(of label: String, in root: NSObject) -> [CGRect] {
        let own = root.isAccessibilityElement && root.accessibilityLabel == label ? [root.accessibilityFrame] : []
        let inside = (root.accessibilityElements as? [NSObject]) ?? (root as? UIView)?.subviews ?? []
        return own + inside.flatMap { frames(of: label, in: $0) }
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

    private func left(of bar: UITabBar) throws -> CGFloat {
        bar.convert(bar.bounds, to: try XCTUnwrap(window)).minX
    }

    private func views<V: UIView>(_ type: V.Type, in view: UIView) -> [V] {
        ((view as? V).map { [$0] } ?? []) + view.subviews.flatMap { views(type, in: $0) }
    }
}
