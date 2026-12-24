import SwiftUI
import UIKit
import XCTest
@testable import Finode

/// How far under its title each page starts (2026-12-24). Every page is drawn in a real window from the worked
/// examples' answers, and the gap is measured on the picture.
@MainActor
final class TitleGapTests: XCTestCase {
    private let base = "http://127.0.0.1:9"
    private let today = "2026-09-10"
    private var books: Books { Books(today: today, currency: "INR") }
    private var window: UIWindow?
    private var answers: [String: Any] = [:]

    override func setUp() async throws {
        let example = try workedExample("household")
        let day = try XCTUnwrap((example["days"] as? [[String: Any]])?.first { $0["today"] as? String == today })
        for page in try XCTUnwrap(day["pages"] as? [[String: Any]]) { answers[page["path"] as! String] = page["answer"] }
    }

    override func tearDown() {
        window?.isHidden = true
        window = nil
        ViewCache().clear()
        super.tearDown()
    }

    func testMeasure() async throws {
        let api = self.api()
        for (path, answer) in answers { try save(path, answer) }
        // A page of transactions is asked for with its query in any order.
        let month = try XCTUnwrap(answers["/api/views/transactions?month=2026-09&offset=0&limit=20"] as? [String: Any])
        try saveMonth(month)
        try save("/api/profile/", ["default_currency": "INR", "first_name": "Asha", "last_name": "Rao", "account_type_order": []])

        func id(_ list: String, _ name: String) throws -> String {
            let found = answers.first { $0.key.hasPrefix(list) && !$0.key.contains("?") && ($0.value as? [String: Any])?["name"] as? String == name }
            return String(try XCTUnwrap(found, name).key.dropFirst(list.count))
        }
        let who = Who(email: "asha@example.com", initial: "A")
        let go: () -> Void = {}
        let entry = String(try XCTUnwrap(answers.keys.sorted().first { $0.hasPrefix("/api/views/transactions/") }).dropFirst("/api/views/transactions/".count))
        let envelope = String(try XCTUnwrap(answers.keys.sorted().first { $0.hasPrefix("/api/views/envelope/") }).dropFirst("/api/views/envelope/".count))
        let category = try XCTUnwrap(answers.first { $0.key.hasPrefix("/api/views/categories/") && $0.key.hasSuffix("month=2026-09") && ($0.value as? [String: Any])?["name"] as? String == "Groceries" })
        let categoryId = String(category.key.dropFirst("/api/views/categories/".count).prefix(36))
        try save("/api/views/categories/\(categoryId)", category.value)

        try await measure("Envelopes, something to do", EnvelopesScreen(api: api, books: books, changes: 0))
        var calm = try XCTUnwrap(answers["/api/views/envelopes"] as? [String: Any])
        calm["unallocated"] = "0.00"; calm["short"] = [Any](); calm["to_sort"] = 0; calm["credit"] = NSNull()
        try save("/api/views/envelopes", calm)
        try await measure("Envelopes, nothing to do", EnvelopesScreen(api: api, books: books, changes: 0))
        try await measure("Accounts", AccountsScreen(api: api, books: books, changes: 0, changed: go))
        try await measure("Categories", CategoriesScreen(api: api, changes: 0, changed: go))
        try await measure("Tags", TagsScreen(api: api, books: books, changes: 0, changed: go))
        try await measure("Transactions, upcoming", TransactionsScreen(api: api, books: books, changes: 0))
        var plain = month
        plain["upcoming"] = [Any]()
        try saveMonth(plain)
        try await measure("Transactions", TransactionsScreen(api: api, books: books, changes: 0))
        try await measure("To sort", ToSortScreen(api: api, books: books, changes: 0))
        try await measure("To-do", TodoScreen(api: api, books: books, changes: 0))
        try await measure("People", PeopleScreen(api: api, books: books, changes: 0, changed: go))
        for name in ["Alice", "Bob"] {
            try await measure("Person \(name)", PersonScreen(api: api, books: books, id: try id("/api/views/people/", name), changes: 0, changed: go))
        }
        for name in ["HDFC", "Visa", "Old Savings"] {
            try await measure("Account \(name)", AccountScreen(api: api, books: books, id: try id("/api/views/accounts/", name), changes: 0, changed: go))
        }
        try await measure("Category", CategoryScreen(api: api, books: books, id: categoryId, changes: 0, changed: go))
        try await measure("Envelope", EnvelopeScreen(api: api, books: books, id: envelope, changes: 0, changed: go))
        try await measure("Entry", EntryScreen(api: api, books: books, id: entry, changes: 0, changed: go))
        try await measure("Settings", SettingsScreen(api: api, books: books, who: who, changed: go))

        // TEMP: does a top margin leave a gap over a pinned header?
        for margin in [0.0, 8.0] {
            let list = List {
                ForEach(1..<9) { d in
                    Section {
                        ForEach(0..<6) { i in Text("Row \(d) \(i)").dayCardRow(first: i == 0, last: i == 5) }
                    } header: { DayHeader(date: "2026-09-0\(d)", books: books) }
                }
            }
            .pageList().contentMargins(.top, margin, for: .scrollContent).navigationTitle("Pinned \(Int(margin))").bigTitle()
            try await measure("Pinned \(Int(margin)) top", list)
            try await measure("Pinned \(Int(margin)) scrolled", list, scrolled: true)
        }
    }

    // MARK: - Parts

    private let outbox = Outbox(file: FileManager.default.temporaryDirectory.appendingPathComponent("outbox-\(UUID().uuidString).json"))

    private let made = Changes()

    private func api() -> Api { Api(base: URL(string: base)!, outbox: outbox, changes: made, onSignedOut: {}) }

    private func save(_ path: String, _ answer: Any) throws {
        ViewCache().write(base + path, try JSONSerialization.data(withJSONObject: answer, options: .fragmentsAllowed))
    }

    private func saveMonth(_ answer: Any) throws {
        let q = ["month=2026-09", "offset=0", "limit=20"]
        for (a, b, c) in [(0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)] {
            try save("/api/views/transactions?\(q[a])&\(q[b])&\(q[c])", answer)
        }
    }

    private func measure(_ name: String, _ page: some View, scrolled: Bool = false) async throws {
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        self.window?.isHidden = true
        let window = UIWindow(windowScene: scene)
        window.overrideUserInterfaceStyle = .light
        self.window = window
        window.rootViewController = UIHostingController(rootView: NavigationStack {
            page.toolbar { ToolbarItem(placement: .topBarTrailing) { Button {} label: { Avatar(initial: "A") } } }
        }.environmentObject(outbox).environmentObject(made))
        window.makeKeyAndVisible()
        try await Task.sleep(for: .milliseconds(2000))
        if scrolled, let list = views(UICollectionView.self, in: window).first {
            list.setContentOffset(CGPoint(x: 0, y: 300), animated: true)
            try await Task.sleep(for: .milliseconds(1200))
        }
        let bar = views(UINavigationBar.self, in: window).first.map { $0.convert($0.bounds, to: window) } ?? .zero
        let labels = views(UILabel.self, in: window).filter { l in
            sequence(first: l as UIView, next: \.superview).allSatisfy { !$0.isHidden && $0.alpha > 0.01 }
        }.map { "\($0.text ?? "")@\($0.convert($0.bounds, to: window))" }
        let picture = UIGraphicsImageRenderer(bounds: window.bounds).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: true) }
        let at = try marks(picture, from: bar.maxY)
        print("GAP|\(name)|bar \(bar.maxY)|first \(at.first - bar.maxY)|card \(at.card - bar.maxY)|safe \(window.safeAreaInsets.top)|\(labels.prefix(4))")
        let small = CGSize(width: window.bounds.width, height: window.bounds.height * 0.62)
        let format = UIGraphicsImageRendererFormat(); format.scale = 1.5
        let jpeg = UIGraphicsImageRenderer(size: small, format: format).jpegData(withCompressionQuality: 0.7) { _ in picture.draw(at: .zero) }
        let text = Array(jpeg.base64EncodedString())
        for (n, i) in stride(from: 0, to: text.count, by: 900).enumerated() {
            print("SHOT|\(name)|\(n)|\(String(text[i..<min(i + 900, text.count)]))")
        }
    }

    /// Where, under `top`, the first thing is drawn, and where the first card starts (its colour at both sides and the
    /// middle), in points.
    private func marks(_ picture: UIImage, from top: CGFloat) throws -> (first: CGFloat, card: CGFloat) {
        let image = try XCTUnwrap(picture.cgImage)
        let (w, h, scale) = (image.width, image.height, picture.scale)
        var px = [UInt8](repeating: 0, count: w * h * 4)
        let context = try XCTUnwrap(CGContext(data: &px, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                                              space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        context.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        func near(_ x: Int, _ y: Int, _ c: (Int, Int, Int), _ by: Int) -> Bool {
            let i = (y * w + x) * 4
            return abs(Int(px[i]) - c.0) <= by && abs(Int(px[i + 1]) - c.1) <= by && abs(Int(px[i + 2]) - c.2) <= by
        }
        let paper = (0xF4, 0xF5, 0xF2), card = (0xFF, 0xFF, 0xFF)
        let side = Int(60 * scale)
        var first: Int?, tile: Int?
        for y in Int(top * scale)..<h {
            if first == nil, stride(from: Int(12 * scale), to: w - Int(12 * scale), by: 2).contains(where: { !near($0, y, paper, 6) }) { first = y }
            if [side, w / 2, w - side].allSatisfy({ near($0, y, card, 2) }) { tile = y; break }
        }
        return (CGFloat(first ?? h) / scale, CGFloat(tile ?? h) / scale)
    }

    private func views<V: UIView>(_ type: V.Type, in view: UIView) -> [V] {
        ((view as? V).map { [$0] } ?? []) + view.subviews.flatMap { views(type, in: $0) }
    }
}
