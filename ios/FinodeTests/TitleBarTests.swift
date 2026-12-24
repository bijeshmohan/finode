import SwiftUI
import UIKit
import XCTest
@testable import Finode

/// The big title moves to the top bar as its page scrolls, and sits at the left there, on every tab's page alike (the
/// owner's choice, 2026-12-23). Each page is drawn in a real window from the phone's saved copy and scrolled.
@MainActor
final class TitleBarTests: XCTestCase {
    private let base = "http://127.0.0.1:9"
    private let books = Books(today: "2026-12-23", currency: "INR")
    private var window: UIWindow?

    override func tearDown() {
        window?.isHidden = true
        window = nil
        ViewCache().clear()
        super.tearDown()
    }

    func testCategoriesTitleMovesToTheLeftOfTheBar() async throws {
        let rows = (1...40).map { #"{"id": "c\#($0)", "name": "Category \#($0)", "icon": "tag", "built_in": false}"# }
        ViewCache().write("\(base)/api/views/categories?tab=income",
                          Data(#"{"tab": "income", "rows": [\#(rows.joined(separator: ","))]}"#.utf8))
        try await assertTitleCollapses("Categories", CategoriesScreen(api: api(), changes: 0, changed: {}))
    }

    /// The Income/Expense switch stays under the bar while the list scrolls, and the other kind's list starts at its top
    /// (the owner's choice, 2026-12-24).
    func testCategoriesSwitchStaysAtTheTop() async throws {
        for tab in ["income", "expense"] {
            let rows = (1...40).map { #"{"id": "\#(tab)\#($0)", "name": "\#(tab) \#($0)", "icon": "tag", "built_in": false}"# }
            ViewCache().write("\(base)/api/views/categories?tab=\(tab)",
                              Data(#"{"tab": "\#(tab)", "rows": [\#(rows.joined(separator: ","))]}"#.utf8))
        }
        try await assertTitleCollapses("Categories", CategoriesScreen(api: api(), changes: 0, changed: {}))
        let window = try XCTUnwrap(window)
        let control = try XCTUnwrap(switches(in: window).first, "The switch is gone after scrolling")
        let frame = control.convert(control.bounds, to: window)
        XCTAssertGreaterThan(frame.minY, window.safeAreaInsets.top, "The switch is under the bar: \(frame)")
        XCTAssertLessThan(frame.maxY, 220, "The switch is not at the top: \(frame)")

        control.selectedSegmentIndex = 1
        control.sendActions(for: .valueChanged)
        try await Task.sleep(for: .milliseconds(1500))
        let moved = try XCTUnwrap(switches(in: window).first, "The switch is gone after a change of kind")
        XCTAssertLessThan(moved.convert(moved.bounds, to: window).maxY, 280, "The switch left the top")
        let list = try XCTUnwrap(views(UICollectionView.self, in: window).first { $0.contentSize.height > window.bounds.height })
        XCTAssertLessThan(list.contentOffset.y + list.adjustedContentInset.top, 60, "The expense list does not start at its top")
    }

    /// The switch comes down with the big title when the page is pulled past its top (the title slid under it), and takes
    /// no height from the page: with a height of its own the big title blinked as it shrank (the owner's reports,
    /// 2026-12-24).
    func testCategoriesSwitchKeepsWithTheTitle() async throws {
        let rows = (1...40).map { #"{"id": "c\#($0)", "name": "Category \#($0)", "icon": "tag", "built_in": false}"# }
        ViewCache().write("\(base)/api/views/categories?tab=income",
                          Data(#"{"tab": "income", "rows": [\#(rows.joined(separator: ","))]}"#.utf8))
        try await assertTitleCollapses("Categories", CategoriesScreen(api: api(), changes: 0, changed: {}))
        let window = try XCTUnwrap(window)
        let list = try XCTUnwrap(views(UICollectionView.self, in: window).first { $0.contentSize.height > window.bounds.height })
        let control = try XCTUnwrap(switches(in: window).first)
        let bar = try XCTUnwrap(views(UINavigationBar.self, in: window).first)
        func frame(_ view: UIView) -> CGRect { view.convert(view.bounds, to: window) }
        XCTAssertEqual(list.adjustedContentInset.top, frame(bar).maxY, accuracy: 1, "The switch takes height from the page")
        let middle = CGPoint(x: frame(control).midX, y: frame(control).midY)
        let touched = try XCTUnwrap(window.hitTest(middle, with: nil))
        XCTAssertTrue(touched.isDescendant(of: control) || control.isDescendant(of: touched), "A tap misses the switch: \(touched)")

        list.setContentOffset(CGPoint(x: 0, y: -400), animated: false)
        try await Task.sleep(for: .milliseconds(300))
        let start = -list.adjustedContentInset.top
        list.contentOffset.y = start
        try await Task.sleep(for: .milliseconds(600))
        XCTAssertEqual(list.adjustedContentInset.top, frame(bar).maxY, accuracy: 1, "The switch takes height from the page")
        let title = try XCTUnwrap(titles("Categories", in: window).first).minY
        let rest = frame(control).minY
        XCTAssertGreaterThan(rest, title + 30, "The switch is not under the big title")
        for pull in [10, 40, 80] as [CGFloat] {
            list.contentOffset.y = start - pull
            try await Task.sleep(for: .milliseconds(120))
            XCTAssertEqual(try XCTUnwrap(titles("Categories", in: window).first).minY - title, pull, accuracy: 1, "The title is not with the page")
            XCTAssertEqual(frame(control).minY - rest, pull, accuracy: 1, "The switch is not with the title at \(pull)")
        }
    }

    func testAccountsTitleMovesToTheLeftOfTheBar() async throws {
        let cards = (1...40).map { #"{"id": "a\#($0)", "name": "Account \#($0)", "balance": "10.00", "owed": false, "closed": false}"# }
        ViewCache().write("\(base)/api/views/accounts", Data("""
        {"net_worth": "400.00", "net_worth_lines": [], "in_accounts": "400.00", "owed_on_cards": "0.00", "pinned": [],
         "has_closed": false, "kinds": [{"type": "assets.cash", "name": "Cash", "icon": "banknote", "total": "400.00",
         "owed": false, "all_closed": false, "cards": [\(cards.joined(separator: ","))]}]}
        """.utf8))
        try await assertTitleCollapses("Accounts", AccountsScreen(api: api(), books: books, changes: 0, changed: {}))
    }

    func testEnvelopesTitleMovesToTheLeftOfTheBar() async throws {
        let rows = (1...40).map { #"{"envelope_id": "e\#($0)", "name": "Envelope \#($0)", "balance": "10.00", "short": false}"# }
        ViewCache().write("\(base)/api/views/envelopes", Data("""
        {"unallocated": "0.00", "cash": "400.00", "in_envelopes": "400.00", "short_total": "0.00", "show_intro": false,
         "has_budget_accounts": true, "short": [], "rows": [\(rows.joined(separator: ","))]}
        """.utf8))
        try await assertTitleCollapses("Envelopes", EnvelopesScreen(api: api(), books: books, changes: 0))
    }

    func testTagsTitleMovesToTheLeftOfTheBar() async throws {
        let tags = (1...40).map { #"{"tag": "tag-\#($0)", "uses": 1, "last_used": "2026-12-01"}"# }
        ViewCache().write("\(base)/api/tags/", Data("[\(tags.joined(separator: ","))]".utf8))
        try await assertTitleCollapses("Tags", TagsScreen(api: api(), books: books, changes: 0, changed: {}))
    }

    // MARK: - Parts

    private func api() -> Api {
        Api(base: URL(string: base)!,
            outbox: Outbox(file: FileManager.default.temporaryDirectory.appendingPathComponent("outbox-\(UUID().uuidString).json")),
            changes: Changes(), onSignedOut: {})
    }

    /// Shows the page as a tab does (its stack, the avatar in the toolbar), scrolls it and reads where its title is.
    private func assertTitleCollapses(_ title: String, _ page: some View, file: StaticString = #filePath, line: UInt = #line) async throws {
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        let window = UIWindow(windowScene: scene)
        try XCTSkipIf(window.bounds.width > 440, "Only an ordinary upright iPhone has its title and buttons in one bar at the top")
        self.window = window
        window.rootViewController = UIHostingController(rootView: NavigationStack {
            page.toolbar { ToolbarItem(placement: .topBarTrailing) { Button {} label: { Avatar(initial: "A") } } }
        })
        window.makeKeyAndVisible()

        var list: UIScrollView?
        for _ in 0..<50 where list == nil {
            try await Task.sleep(for: .milliseconds(100))
            list = views(UICollectionView.self, in: window).first { $0.contentSize.height > window.bounds.height }
        }
        let scroll = try XCTUnwrap(list, "\(title) never showed its list", file: file, line: line)
        try await Task.sleep(for: .milliseconds(600))
        scroll.setContentOffset(CGPoint(x: 0, y: 400), animated: true)
        try await Task.sleep(for: .milliseconds(1500))

        let shown = titles(title, in: window)
        XCTAssertEqual(shown.count, 1, "\(title) shows once in the bar, found \(shown)", file: file, line: line)
        let frame = try XCTUnwrap(shown.first, file: file, line: line)
        XCTAssertLessThan(frame.height, 30, "\(title) is still the big title: \(frame)", file: file, line: line)
        XCTAssertLessThan(frame.minX, 40, "\(title) is not at the left: \(frame)", file: file, line: line)
    }

    /// Where the title is drawn, big or small, leaving out what is faded or hidden.
    private func titles(_ title: String, in window: UIWindow) -> [CGRect] {
        views(UILabel.self, in: window).filter { label in
            label.text == title && sequence(first: label as UIView, next: \.superview).allSatisfy { !$0.isHidden && $0.alpha > 0.01 }
        }.map { $0.convert($0.bounds, to: window) }.filter { window.bounds.intersects($0) }
    }

    /// The switch as it shows, not the unseen copy that shapes the page's soft edge.
    private func switches(in window: UIWindow) -> [UISegmentedControl] {
        views(UISegmentedControl.self, in: window).filter { control in
            sequence(first: control as UIView, next: \.superview).allSatisfy { !$0.isHidden && $0.alpha > 0.01 }
        }
    }

    private func views<V: UIView>(_ type: V.Type, in view: UIView) -> [V] {
        ((view as? V).map { [$0] } ?? []) + view.subviews.flatMap { views(type, in: $0) }
    }
}
