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

    func testPeopleAndTagsOpenOverTheTabAndLeaveWithIt() {
        var at = Whereabouts(tab: .accounts)
        XCTAssertEqual(at.place, .tab(.accounts))
        at.go(.people)
        XCTAssertEqual(at.place, .people)
        XCTAssertEqual(at.tab, .accounts)
        XCTAssertTrue(at.onMainPage)
        at.go(.tags)
        XCTAssertEqual(at.place, .tags)
        at.go(.tab(.categories))
        XCTAssertEqual(at.place, .tab(.categories))
        at.go(.tab(.accounts))
        XCTAssertEqual(at.place, .tab(.accounts), "Accounts still shows Tags")
    }

    func testChoosingTheTabUnderPeopleShowsItAgain() {
        var at = Whereabouts(tab: .budgets)
        at.go(.people)
        at.go(.tab(.budgets))
        XCTAssertEqual(at.place, .tab(.budgets))
    }

    func testAnotherTabKeepsThePagesOpenOnIt() {
        var at = Whereabouts(tab: .accounts, paths: [.accounts: [.account("a")]])
        XCTAssertFalse(at.onMainPage)
        at.go(.tab(.categories))
        at.go(.tab(.accounts))
        XCTAssertEqual(at.paths[.accounts], [.account("a")])
        at.paths[.accounts] = [.mainPeople, .person("p")]
        XCTAssertFalse(at.onMainPage, "A person's page has Back, not the menu")
        XCTAssertEqual(at.place, .people)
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
        let bar = try await tabBar(menu: true)
        QuickActions.shared.pending = "transactions"
        try await Task.sleep(for: .milliseconds(1500))
        XCTAssertEqual(bar.selectedItem?.title, "Transactions")
        XCTAssertEqual(try left(of: bar), 0, accuracy: 1, "The panel stayed open")
        XCTAssertNil(QuickActions.shared.pending)
    }

    // MARK: - Parts

    private func tabBar(menu: Bool, dark: Bool = false) async throws -> UITabBar {
        let made = Changes()
        let api = Api(base: URL(string: "http://127.0.0.1:9")!, changes: made, booksFile: noBooks(), onSession: { _ in })
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        let window = UIWindow(windowScene: scene)
        window.overrideUserInterfaceStyle = dark ? .dark : .light
        self.window = window
        window.rootViewController = UIHostingController(rootView:
            Tabs(api: api, books: Books(today: "2026-12-27", currency: "INR"), who: Who(email: nil), menu: menu)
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

    // TEMPORARY: pictures for review, taken out before merging.
    func testPictures() async throws {
        for (name, menu, dark) in [("closed", false, false), ("open", true, false), ("dark", true, true)] {
            _ = try await tabBar(menu: menu, dark: dark)
            let window = try XCTUnwrap(window)
            let format = UIGraphicsImageRendererFormat()
            format.scale = 1
            let picture = UIGraphicsImageRenderer(bounds: window.bounds, format: format).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: true) }
            let text = try XCTUnwrap(picture.jpegData(compressionQuality: 0.7)).base64EncodedString(options: .lineLength76Characters)
            for line in text.split(whereSeparator: \.isNewline) { print("PIC-\(name) \(line)") }
        }
    }
}
