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
        let control = try XCTUnwrap(views(UISegmentedControl.self, in: window).first, "The switch is gone after scrolling")
        let frame = control.convert(control.bounds, to: window)
        XCTAssertGreaterThan(frame.minY, window.safeAreaInsets.top, "The switch is under the bar: \(frame)")
        XCTAssertLessThan(frame.maxY, 220, "The switch is not at the top: \(frame)")

        control.selectedSegmentIndex = 1
        control.sendActions(for: .valueChanged)
        try await Task.sleep(for: .milliseconds(1500))
        let moved = try XCTUnwrap(views(UISegmentedControl.self, in: window).first, "The switch is gone after a change of kind")
        XCTAssertLessThan(moved.convert(moved.bounds, to: window).maxY, 280, "The switch left the top")
        let list = try XCTUnwrap(views(UICollectionView.self, in: window).first { $0.contentSize.height > window.bounds.height })
        XCTAssertLessThan(list.contentOffset.y + list.adjustedContentInset.top, 60, "The expense list does not start at its top")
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

    // MARK: - Temporary: what shakes as the switch sticks

    func testTemporaryMeasureTheSwitch() async throws {
        for tab in ["income", "expense"] {
            let rows = (1...40).map { #"{"id": "\#(tab)\#($0)", "name": "\#(tab) \#($0)", "icon": "tag", "built_in": false}"# }
            ViewCache().write("\(base)/api/views/categories?tab=\(tab)",
                              Data(#"{"tab": "\#(tab)", "rows": [\#(rows.joined(separator: ","))]}"#.utf8))
        }
        try await measure("real", CategoriesScreen(api: api(), changes: 0, changed: {}))
        for kind in TrialPage.Kind.allCases { try await measure(kind.rawValue, TrialPage(kind: kind)) }
    }

    private func measure(_ name: String, _ page: some View) async throws {
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        let window = UIWindow(windowScene: scene)
        self.window?.isHidden = true
        self.window = window
        window.rootViewController = UIHostingController(rootView: NavigationStack {
            page.toolbar { ToolbarItem(placement: .topBarTrailing) { Button {} label: { Avatar(initial: "A") } } }
        })
        window.makeKeyAndVisible()
        try await Task.sleep(for: .milliseconds(1500))
        guard let list = views(UICollectionView.self, in: window).first(where: { $0.contentSize.height > window.bounds.height }) else {
            return print("STATE|\(name)|no list")
        }
        let start = Double(list.contentOffset.y)
        func steps(_ from: Double, _ by: Double) -> [Double?] { stride(from: from, through: from == start ? start + 130 : start, by: by).map { Optional($0) } }
        for speed in [1.0, 5.0] as [Double] {
            let there = await Stepper.run(list: list, window: window, offsets: steps(start, speed))
            print("STATE|\(name)|down \(speed)|\(there)")
            let back = await Stepper.run(list: list, window: window, offsets: steps(start + 130, -speed))
            print("STATE|\(name)|up \(speed)|\(back)")
            list.contentOffset.y = start
            try await Task.sleep(for: .milliseconds(600))
        }
        // Pulled down past the top, as a finger does: the big title comes down with the page.
        let pulled = await Stepper.run(list: list, window: window, offsets: stride(from: start, through: start - 90, by: -3).map { Optional($0) })
        print("STATE|\(name)|pull|\(pulled)")
        if ["real", "follow", "bar"].contains(name) { shoot("\(name)-pulled", window) }
        list.contentOffset.y = start
        try await Task.sleep(for: .milliseconds(600))
        // UIKit's own scroll, as after a flick, with nothing of ours setting the offset frame by frame.
        list.setContentOffset(CGPoint(x: 0, y: start + 130), animated: true)
        let free = await Stepper.run(list: list, window: window, offsets: [Double?](repeating: nil, count: 50))
        print("STATE|\(name)|free|\(free)")
    }

    private func shoot(_ name: String, _ window: UIWindow) {
        let image = UIGraphicsImageRenderer(bounds: window.bounds).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: false) }
        let text = Array((image.jpegData(compressionQuality: 0.5) ?? Data()).base64EncodedString())
        for (n, from) in stride(from: 0, to: text.count, by: 900).enumerated() {
            print("SHOT|\(name)|\(n)|\(String(text[from..<min(from + 900, text.count)]))")
        }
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

    private func views<V: UIView>(_ type: V.Type, in view: UIView) -> [V] {
        ((view as? V).map { [$0] } ?? []) + view.subviews.flatMap { views(type, in: $0) }
    }
}

/// Temporary. Sets one offset a frame and notes what the frame before came to: asked, offset, inset, bar's bottom, switch's top.
@MainActor
private final class Stepper: NSObject {
    private let list: UICollectionView, window: UIWindow
    private var left: [Double?], asked: Double?, lines: [String] = [], done: CheckedContinuation<String, Never>?

    private init(_ list: UICollectionView, _ window: UIWindow, _ offsets: [Double?]) { (self.list, self.window, left) = (list, window, offsets) }

    static func run(list: UICollectionView, window: UIWindow, offsets: [Double?]) async -> String {
        let stepper = Stepper(list, window, offsets)
        return await withCheckedContinuation { stepper.done = $0; CADisplayLink(target: stepper, selector: #selector(tick)).add(to: .main, forMode: .common) }
    }

    private func find<V: UIView>(_ type: V.Type, _ view: UIView) -> V? {
        if let v = view as? V { return v }
        for sub in view.subviews { if let v = find(type, sub) { return v } }
        return nil
    }

    /// Every "Categories" in the window: its top, height and how solid it is drawn (its own fade and its parents').
    private func titles() -> String {
        func all(_ view: UIView) -> [UILabel] { ((view as? UILabel).map { [$0] } ?? []) + view.subviews.flatMap(all) }
        return all(window).filter { $0.text == "Categories" }.map { label in
            let shown = sequence(first: label as UIView, next: \.superview).reduce(1.0) { $1.isHidden ? 0 : $0 * Double($1.layer.presentation()?.opacity ?? $1.layer.opacity) }
            let at = onScreen(label)
            return String(format: "%.1f/%.1f/%.2f", at.minY, at.height, shown)
        }.joined(separator: ";")
    }

    /// Where a view is on the glass this very frame, moving parts included.
    private func onScreen(_ view: UIView?) -> CGRect {
        guard let view else { return .zero }
        let layer = view.layer.presentation() ?? view.layer
        return layer.convert(layer.bounds, to: window.layer.presentation() ?? window.layer)
    }

    @objc private func tick(_ link: CADisplayLink) {
        let n = { (v: Double) in String(format: "%.1f", v) }
        let bar = onScreen(find(UINavigationBar.self, window)), control = onScreen(find(UISegmentedControl.self, window))
        lines.append([asked.map(n) ?? "-", n(list.contentOffset.y), n(list.adjustedContentInset.top), n(bar.maxY), n(control.minY), titles()].joined(separator: ","))
        guard !left.isEmpty else {
            link.invalidate()
            done?.resume(returning: lines.joined(separator: " "))
            done = nil
            return
        }
        asked = left.removeFirst()
        if let asked { list.contentOffset.y = asked }
    }
}

/// Temporary. The ways a switch can be kept at the top, side by side.
private struct TrialPage: View {
    enum Kind: String, CaseIterable { case none, bar, follow, barNoMargin, inset, outerBar, header, headerPlain }
    let kind: Kind
    @State private var tab = "income"
    @State private var pulled: CGFloat = 0

    private var kinds: some View {
        Picker("Kind", selection: $tab) { Text("Income").tag("income"); Text("Expense").tag("expense") }
            .pickerStyle(.segmented).glassEffect(.regular.interactive(), in: Capsule())
            .padding(.horizontal, 20).padding(.top, titleGap).padding(.bottom, 8)
    }

    private var rows: some View { ForEach(0..<40) { Text("Row \($0)") } }

    @ViewBuilder private var page: some View {
        switch kind {
        case .none: List { rows }.pageList()
        case .bar: List { rows }.pageList().safeAreaBar(edge: .top, spacing: 0) { kinds }
        case .follow:
            List { rows }.pageList()
                .onScrollGeometryChange(for: CGFloat.self) { max(0, -($0.contentOffset.y + $0.contentInsets.top)) } action: { pulled = $1 }
                .safeAreaBar(edge: .top, spacing: 0) { kinds.offset(y: pulled) }
        case .barNoMargin: List { rows }.listStyle(.insetGrouped).safeAreaBar(edge: .top, spacing: 0) { kinds }
        case .inset: List { rows }.pageList().safeAreaInset(edge: .top, spacing: 0) { kinds }
        case .outerBar: VStack(spacing: 0) { List { rows }.pageList() }.safeAreaBar(edge: .top, spacing: 0) { kinds }
        case .header: List { Section { rows } header: { kinds.textCase(nil).listRowInsets(EdgeInsets()) } }.pageList()
        case .headerPlain: List { Section { rows } header: { kinds.textCase(nil).listRowInsets(EdgeInsets()) } }.pageList().listStyle(.plain)
        }
    }

    var body: some View { page.navigationTitle("Categories").bigTitle() }
}
