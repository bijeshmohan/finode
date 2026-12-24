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

    func testEveryPageStartsTheSameDistanceUnderItsTitle() async throws {
        let api = self.api()
        for (path, answer) in answers { try save(path, answer) }
        // The whole month as the app asks for it: the examples have it in two parts.
        let parts = try [0, 20].map { try XCTUnwrap(answers["/api/views/transactions?month=2026-09&offset=\($0)&limit=20"] as? [String: Any]) }
        var month = parts[0]
        month["rows"] = parts.flatMap { $0["rows"] as? [Any] ?? [] }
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
        let busy = calm
        calm["unallocated"] = "0.00"; calm["short"] = [Any](); calm["to_sort"] = 0; calm["credit"] = NSNull()
        try save("/api/views/envelopes", calm)
        try await measure("Envelopes, nothing to do", words: true, EnvelopesScreen(api: api, books: books, changes: 0))
        try await measure("Accounts", AccountsScreen(api: api, books: books, changes: 0, changed: go))
        try await measure("Categories", CategoriesScreen(api: api, changes: 0, changed: go))
        try await measure("Tags", TagsScreen(api: api, books: books, changes: 0, changed: go))
        try await measure("Transactions, upcoming", TransactionsScreen(api: api, books: books, changes: 0))
        var plain = month
        plain["upcoming"] = [Any]()
        try saveMonth(plain)
        try await measure("Transactions", words: true, TransactionsScreen(api: api, books: books, changes: 0))
        try await measure("To sort", ToSortScreen(api: api, books: books, changes: 0))
        try await measure("To-do", words: true, TodoScreen(api: api, books: books, changes: 0))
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
        // TEMPORARY: pictures only.
        try await measure("x Sign in", check: false, SignInScreen(api: api, onSignedIn: go))
        try await measure("x No page", check: false, LoadError(message: "You're offline.", retry: go))
        try await measure("x Kinds", check: false, AccountsScreen(api: api, books: books, changes: 0, changed: go)
            .sheet(isPresented: .constant(true)) { KindSheet { _ in } })
        let some = ["Asha", "Bob", "Carol"].map { PickOption(id: $0, label: $0, balance: nil) }
        try await measure("x Split", check: false, AccountsScreen(api: api, books: books, changes: 0, changed: go)
            .sheet(isPresented: .constant(true)) { BillSplitSheet(api: api, books: self.books, people: some, total: "1240", date: self.today, split: BillSplit(), onDone: { _ in }) })
        try save("/api/views/envelopes", busy)
        for dark in [false, true] {
            try await measure("x Envelopes \(dark)", check: false, dark: dark, EnvelopesScreen(api: api, books: books, changes: 0))
            try await measure("x Accounts \(dark)", check: false, dark: dark, AccountsScreen(api: api, books: books, changes: 0, changed: go))
        }
        try await measure("x Large", check: false, EnvelopesScreen(api: api, books: books, changes: 0).dynamicTypeSize(.accessibility1))
    }

    // MARK: - Parts

    private let outbox = Outbox(file: FileManager.default.temporaryDirectory.appendingPathComponent("outbox-\(UUID().uuidString).json"))

    private let made = Changes()

    private func api() -> Api { Api(base: URL(string: base)!, outbox: outbox, changes: made, onSignedOut: {}) }

    private func save(_ path: String, _ answer: Any) throws {
        ViewCache().write(base + path, try JSONSerialization.data(withJSONObject: answer, options: .fragmentsAllowed))
    }

    private func saveMonth(_ answer: Any) throws {
        // The query's parts come in any order.
        let q = ["month=2026-09", "offset=0", "limit=\(ListPages.page)"]
        for (a, b, c) in [(0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)] {
            try save("/api/views/transactions?\(q[a])&\(q[b])&\(q[c])", answer)
        }
    }

    /// Draws a page and holds its start to `titleGap` under the bar, which holds the big title. `words`: it starts with
    /// a section's heading, which keeps the space the system's grouped list gives it.
    private func measure(_ name: String, words: Bool = false, check: Bool = true, dark: Bool = false, _ page: some View) async throws {
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        self.window?.isHidden = true
        let window = UIWindow(windowScene: scene)
        window.overrideUserInterfaceStyle = dark ? .dark : .light
        self.window = window
        window.rootViewController = UIHostingController(rootView: NavigationStack {
            page.toolbar { ToolbarItem(placement: .topBarTrailing) { Button {} label: { Avatar(initial: "A") } } }
        }.environmentObject(outbox).environmentObject(made).tint(Tokens.text))
        window.makeKeyAndVisible()
        try await Task.sleep(for: .milliseconds(2000))
        let bar = views(UINavigationBar.self, in: window).first.map { $0.convert($0.bounds, to: window) } ?? .zero
        let picture = UIGraphicsImageRenderer(bounds: window.bounds).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: true) }
        let gap = try start(picture, under: bar.maxY)
        // TEMPORARY: the picture in the log.
        let small = UIGraphicsImageRenderer(size: window.bounds.size, format: { let f = UIGraphicsImageRendererFormat(); f.scale = 1.5; return f }()).image { _ in picture.draw(in: window.bounds) }
        let data = small.jpegData(compressionQuality: 0.6)!.base64EncodedString()
        print("GAP|\(name)|\(gap)")
        for (n, start) in stride(from: 0, to: data.count, by: 4000).enumerated() {
            print("PIC|\(name)|\(n)|" + data.dropFirst(start).prefix(4000))
        }
        guard check else { return }
        XCTAssertGreaterThan(gap, titleGap - 1, name)
        XCTAssertLessThan(gap, titleGap + (words ? 15 : 1), name)
    }

    /// How far under `top` the first thing is drawn, in points.
    private func start(_ picture: UIImage, under top: CGFloat) throws -> CGFloat {
        let image = try XCTUnwrap(picture.cgImage)
        let (w, h, scale) = (image.width, image.height, picture.scale)
        var px = [UInt8](repeating: 0, count: w * h * 4)
        let context = try XCTUnwrap(CGContext(data: &px, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                                              space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        context.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        let paper = (0xF4, 0xF5, 0xF2)
        func drawn(_ x: Int, _ y: Int) -> Bool {
            let i = (y * w + x) * 4
            return abs(Int(px[i]) - paper.0) > 6 || abs(Int(px[i + 1]) - paper.1) > 6 || abs(Int(px[i + 2]) - paper.2) > 6
        }
        let across = stride(from: Int(12 * scale), to: w - Int(12 * scale), by: 2)
        let first = (Int(top * scale)..<h).first { y in across.contains { drawn($0, y) } }
        return CGFloat(first ?? h) / scale - top
    }

    private func views<V: UIView>(_ type: V.Type, in view: UIView) -> [V] {
        ((view as? V).map { [$0] } ?? []) + view.subviews.flatMap { views(type, in: $0) }
    }
}
