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
        let month = try wholeMonth()
        try saveMonth(month)
        try save("/api/profile/", ["default_currency": "INR", "first_name": "Asha", "last_name": "Rao", "account_type_order": []])

        func id(_ list: String, _ name: String) throws -> String {
            let found = answers.first { $0.key.hasPrefix(list) && !$0.key.contains("?") && ($0.value as? [String: Any])?["name"] as? String == name }
            return String(try XCTUnwrap(found, name).key.dropFirst(list.count))
        }
        let who = Who(email: "asha@example.com")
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
        try await measure("Envelopes, nothing to do", words: true, EnvelopesScreen(api: api, books: books, changes: 0))
        try await measure("Accounts", AccountsScreen(api: api, books: books, changes: 0, changed: go))
        try await measure("Categories", CategoriesScreen(api: api, changes: 0, changed: go))
        try await measure("Tags", TagsScreen(api: api, changes: 0, changed: go))
        try await measure("Transactions, upcoming", words: true, TransactionsScreen(api: api, books: books, changes: 0))
        var plain = month
        plain["upcoming"] = [Any]()
        try saveMonth(plain)
        try await measure("Transactions", words: true, TransactionsScreen(api: api, books: books, changes: 0))
        try await measure("To sort", ToSortScreen(api: api, books: books, changes: 0))
        try await measure("To-do", words: true, TodoScreen(api: api, books: books, changes: 0))
        try await measure("Contacts", ContactsScreen(api: api, books: books, changes: 0, changed: go))
        for name in ["Alice", "Bob"] {
            try await measure("Contact \(name)", ContactScreen(api: api, books: books, id: try id("/api/views/contacts/", name), changes: 0, changed: go))
        }
        // Old Savings never had an entry, and such a page has no figure (2026-12-27): it is drawn as in a quiet month.
        let quiet = "/api/views/accounts/" + (try id("/api/views/accounts/", "Old Savings"))
        var old = try XCTUnwrap(answers[quiet] as? [String: Any])
        old["nearest"] = "2026-03-04"
        try save(quiet, old)
        for name in ["HDFC", "Visa", "Old Savings"] {
            try await measure("Account \(name)", words: true, AccountScreen(api: api, books: books, id: try id("/api/views/accounts/", name), changes: 0, changed: go))
        }
        try await measure("Category", words: true, CategoryScreen(api: api, books: books, id: categoryId, changes: 0, changed: go))
        try await measure("Envelope", words: true, EnvelopeScreen(api: api, books: books, id: envelope, changes: 0, changed: go))
        try await measure("Entry", EntryScreen(api: api, books: books, id: entry, changes: 0, changed: go))
        try await measure("Settings", SettingsScreen(api: api, books: books, who: who, changes: 0, changed: go))
        try await measure("Sync", SyncScreen(api: api, who: who).environment(\.synced, true))
    }

    /// Lines of tags stand 8 points apart (the owner's choice, 2027-01-02): a second one adds its chip's 24 and those 8,
    /// and one line of tags is as tall as any other row, in a card 12 below the one before it. Two of these
    /// names do not fit on one line.
    func testASecondLineOfTagsStandsCloseToTheFirst() {
        let long = ["a-tag-as-long-as-nearly-a-line", "b-tag-as-long-as-nearly-a-line"]
        let none = slipHeight(categories: 1, .large)
        let one = slipHeight(categories: 1, tags: [long[0]], .large)
        let two = slipHeight(categories: 1, tags: long, .large)
        XCTAssertEqual(one - none, 64, accuracy: 1)
        XCTAssertEqual(two - one, 32, accuracy: 0.5)
    }

    /// A row on an entry's page is as tall as one in the lists (the owner's choice, 2026-12-26), at larger text too.
    func testAnEntrysRowsAreAsTallAsTheLists() async throws {
        for size in [DynamicTypeSize.large, .xxxLarge] {
            let plain = try await rowHeights(List { ForEach(0..<3) { ListRow(icon: nil, title: "Row \($0)") } }.pageList().dynamicTypeSize(size))
            let row = slipHeight(categories: 3, size) - slipHeight(categories: 2, size)
            XCTAssertEqual(row, try XCTUnwrap(plain.first), accuracy: 0.5, "\(size)")
        }
    }

    /// A category's icon leaves its row as tall as a row with no icon (the owner's choice, 2026-12-24), and a tag's
    /// count leaves its row so too (2026-12-25).
    func testCategoryAndTagRowsAreNoTallerThanAPlainOne() async throws {
        try save("/api/views/categories?tab=income", XCTUnwrap(answers["/api/views/categories?tab=income"]))
        try save("/api/tags/", XCTUnwrap(answers["/api/tags/"]))
        let plain = try await rowHeights(List { ForEach(0..<3) { ListRow(icon: nil, title: "Row \($0)") } }.pageList())
        let categories = try await rowHeights(CategoriesScreen(api: api(), changes: 0, changed: {}))
        let tags = try await rowHeights(TagsScreen(api: api(), changes: 0, changed: {}))
        let height = try XCTUnwrap(plain.first)
        XCTAssertFalse(categories.isEmpty)
        XCTAssertFalse(tags.isEmpty)
        for row in categories + tags { XCTAssertEqual(row, height, accuracy: 0.5) }
    }

    /// A tag's row ends in the ›, its count before it (the owner's ask, 2026-12-26): its end looks as a plain link's does.
    func testATagsCountComesBeforeTheChevron() async throws {
        try save("/api/tags/", XCTUnwrap(answers["/api/tags/"]))
        let plain = try await rowEnd(List { ForEach(0..<3) { n in NavigationLink(value: n) { Text("Row \(n)") } } }.pageList())
        let tags = try await rowEnd(TagsScreen(api: api(), changes: 0, changed: {}))
        XCTAssertTrue(plain.contains { $0 < 230 }, "The plain link's › was not drawn")
        XCTAssertEqual(plain.count, tags.count)
        let apart = zip(plain, tags).filter { abs(Int($0) - Int($1)) > 24 }.count
        XCTAssertLessThan(apart, plain.count / 100)
    }

    /// The switch on Categories is drawn whole (2026-12-27): as a row at the top of its section, iOS had cut its upper
    /// corners to the shape of a card. Its ends are the same above and below, so each half mirrors the other.
    func testTheCategoriesSwitchKeepsItsCorners() async throws {
        try save("/api/views/categories?tab=income", XCTUnwrap(answers["/api/views/categories?tab=income"]))
        let window = try await show(CategoriesScreen(api: api(), changes: 0, changed: {}), .dark)
        XCTAssertLessThan(try unevenEnds(in: window), 0.01)
    }

    /// The amount over the newest bar is drawn whole (2026-12-29): in a row at the top of the list, iOS cut the corner off
    /// its last digit to the shape of a card.
    func testTheAmountOverTheLastBarKeepsItsCorner() async throws {
        let months = ["2026-07", "2026-08", "2026-09"].map { ["month": $0, "amount": $0 == "2026-09" ? "88888.00" : "40000.00"] }
        let bars = PeriodBar.months(months.map { MonthBar(month: $0["month"]!, amount: $0["amount"]!) })
        let alone = VStack { PeriodBars(bars: bars, selected: "2026-09", books: books, start: .constant(-3)) { _ in }; Spacer() }.padding(.horizontal, 16)
        // Twice: the first chart of all takes seconds to be drawn at all.
        _ = try await firstWords(alone)
        let whole = Double(try await firstWords(alone))
        XCTAssertGreaterThan(whole, 200)

        let category = try XCTUnwrap(answers.first { $0.key.hasPrefix("/api/views/categories/") && $0.key.hasSuffix("month=2026-09") && ($0.value as? [String: Any])?["name"] as? String == "Groceries" })
        let id = String(category.key.dropFirst("/api/views/categories/".count).prefix(36))
        var page = try XCTUnwrap(category.value as? [String: Any])
        page["months"] = months
        try save("/api/views/categories/\(id)", page)
        var month = try wholeMonth()
        month["months"] = months
        try saveMonth(month)

        let onCategory = Double(try await firstWords(CategoryScreen(api: api(), books: books, id: id, changes: 0, changed: {})))
        XCTAssertEqual(onCategory, whole, accuracy: whole * 0.04, "Category")
        let onTransactions = Double(try await firstWords(TransactionsScreen(api: api(), books: books, changes: 0)))
        XCTAssertEqual(onTransactions, whole, accuracy: whole * 0.04, "Transactions")
    }

    /// The six boxes for a code are drawn whole (2026-12-30): in a row, iOS had cut the outer corners off the first and the
    /// last one to the shape of a card. Just inside each outer corner there is box, just at it paper.
    func testTheBoxesForACodeKeepTheirCorners() async throws {
        let page = Form { CodeSection(label: "Code", code: .constant("")) { Text("Type the code.") } }.pageList()
        let window = try await show(page)
        let field = try XCTUnwrap(views(UITextField.self, in: window).first)
        let middle = field.convert(field.bounds, to: window)
        let (left, right) = (CGFloat(16), window.bounds.width - 16)
        let picture = UIGraphicsImageRenderer(bounds: window.bounds).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: true) }
        func grey(_ x: CGFloat, _ y: CGFloat) throws -> Int { Int(try XCTUnwrap(greys(picture, CGRect(x: x, y: y, width: 1, height: 1)).0.first)) }
        // A box is 52 points tall at the usual text size, and its corners are rounded by 12.
        for (side, inward) in [(left, CGFloat(1)), (right, -1)] {
            let inside = try grey(side + 20 * inward, middle.midY)
            for (edge, down) in [(middle.midY - 26, CGFloat(1)), (middle.midY + 26, -1)] {
                XCTAssertEqual(try grey(side + 6 * inward, edge + 6 * down), inside, accuracy: 3, "\(side), \(edge)")
                XCTAssertGreaterThan(abs(try grey(side + 1.5 * inward, edge + 1.5 * down) - inside), 4, "\(side), \(edge)")
            }
        }
    }

    // MARK: - Parts

    /// How many pixels are in ink in the first 8 points of what a page starts with, as tall as the digits over a bar.
    private func firstWords(_ page: some View) async throws -> Int {
        let window = try await show(page)
        try await Task.sleep(for: .milliseconds(2000))
        let top = views(UINavigationBar.self, in: window).first.map { $0.convert($0.bounds, to: window).maxY } ?? 0
        let picture = UIGraphicsImageRenderer(bounds: window.bounds).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: true) }
        let (px, width) = try greys(picture, CGRect(x: 0, y: top, width: window.bounds.width, height: 200))
        let first = try XCTUnwrap(px.firstIndex { $0 < 60 }) / width
        return px[(first * width)..<((first + Int(8 * picture.scale)) * width)].count { $0 < 60 }
    }

    /// How tall an entry's cards are with this many categories.
    private func slipHeight(categories: Int, tags: [String] = [], _ size: DynamicTypeSize) -> CGFloat {
        let parts = (0..<categories).map { CategoryPart(categoryId: "\($0)", name: "Food", icon: "utensils", amount: "10.00") }
        let entry = TransactionDetails(
            row: DetailRow(id: "e", title: "Shop", amount: "100.00", kind: "expense", date: today, icon: ""),
            fromLabel: "From", fromLines: [], toLabel: "To", toLines: [], comment: nil, tags: tags,
            categories: CategorySplit(kind: "expense", total: "100.00", split: "100.00", left: "0.00", parts: parts, editable: true),
            envelopes: nil, sharedWith: nil)
        let host = UIHostingController(rootView: SlipCard(details: entry, books: books) { _ in }.dynamicTypeSize(size))
        return host.sizeThatFits(in: CGSize(width: 362, height: 2000)).height
    }

    /// The last 32 points of the first row, a band 20 points high around its middle, in greys.
    private func rowEnd(_ page: some View) async throws -> [UInt8] {
        let window = try await show(page)
        let row = try XCTUnwrap(views(UICollectionViewCell.self, in: window).map { $0.convert($0.bounds, to: window) }.min { $0.minY < $1.minY })
        let band = CGRect(x: (row.maxX - 32).rounded(), y: (row.midY - 10).rounded(), width: 32, height: 20)
        let picture = UIGraphicsImageRenderer(bounds: window.bounds).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: true) }
        return try greys(picture, band).0
    }

    /// How much of the segmented control's two ends differs from its own mirror image, top to bottom: 0 to 1.
    private func unevenEnds(in window: UIWindow) throws -> Double {
        let control = try XCTUnwrap(views(UISegmentedControl.self, in: window).first)
        let frame = control.convert(control.bounds, to: window)
        let picture = UIGraphicsImageRenderer(bounds: window.bounds).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: true) }
        let end = frame.height / 2
        var (uneven, all) = (0, 0)
        for x in [frame.minX, frame.maxX - end] {
            let (px, width) = try greys(picture, CGRect(x: x, y: frame.minY, width: end, height: frame.height))
            let height = px.count / width
            for y in 0..<(height / 2) {
                for x in 0..<width where abs(Int(px[y * width + x]) - Int(px[(height - 1 - y) * width + x])) > 24 { uneven += 1 }
            }
            all += width * (height / 2)
        }
        return Double(uneven) / Double(all)
    }

    /// Part of a picture in greys, row by row, and how many pixels a row has.
    private func greys(_ picture: UIImage, _ part: CGRect) throws -> ([UInt8], Int) {
        let scale = picture.scale
        let image = try XCTUnwrap(picture.cgImage?.cropping(to: CGRect(x: part.minX * scale, y: part.minY * scale, width: part.width * scale, height: part.height * scale)))
        var px = [UInt8](repeating: 0, count: image.width * image.height)
        let context = try XCTUnwrap(CGContext(data: &px, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: image.width,
                                              space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue))
        context.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        return (px, image.width)
    }

    private func rowHeights(_ page: some View) async throws -> [CGFloat] {
        let window = try await show(page)
        return views(UICollectionViewCell.self, in: window).filter { views(UISegmentedControl.self, in: $0).isEmpty }.map(\.bounds.height)
    }


    private let made = Changes()

    private func api() -> Api { Api(base: URL(string: base)!, changes: made, booksFile: noBooks(), onSession: { _ in }) }

    private func save(_ path: String, _ answer: Any) throws {
        ViewCache().write(base + path, try JSONSerialization.data(withJSONObject: answer, options: .fragmentsAllowed))
    }

    /// The whole month as the app asks for it: the examples have it in two parts.
    private func wholeMonth() throws -> [String: Any] {
        let parts = try [0, 20].map { try XCTUnwrap(answers["/api/views/transactions?month=2026-09&offset=\($0)&limit=20"] as? [String: Any]) }
        var month = parts[0]
        month["rows"] = parts.flatMap { $0["rows"] as? [Any] ?? [] }
        return month
    }

    private func saveMonth(_ answer: Any) throws {
        // The query's parts come in any order.
        let q = ["month=2026-09", "offset=0", "limit=\(ListPages.page)"]
        for (a, b, c) in [(0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)] {
            try save("/api/views/transactions?\(q[a])&\(q[b])&\(q[c])", answer)
        }
    }

    /// A page in a real window, given time to settle.
    private func show(_ page: some View, _ style: UIUserInterfaceStyle = .light) async throws -> UIWindow {
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        self.window?.isHidden = true
        let window = UIWindow(windowScene: scene)
        window.overrideUserInterfaceStyle = style
        self.window = window
        window.rootViewController = UIHostingController(rootView: NavigationStack {
            page.toolbar { ToolbarItem(placement: .topBarLeading) { MenuButton() } }
        }.environmentObject(made).tint(Tokens.text))
        window.makeKeyAndVisible()
        try await Task.sleep(for: .milliseconds(2000))
        return window
    }

    /// Draws a page and holds its start to `titleGap` under the bar, which holds the big title. `words`: it starts with
    /// a section's heading, which keeps the space the system's grouped list gives it, or with a figure, whose digits
    /// stand a little under the top of their line.
    private func measure(_ name: String, words: Bool = false, _ page: some View) async throws {
        let window = try await show(page)
        let bar = views(UINavigationBar.self, in: window).first.map { $0.convert($0.bounds, to: window) } ?? .zero
        let picture = UIGraphicsImageRenderer(bounds: window.bounds).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: true) }
        let gap = try start(picture, under: bar.maxY)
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
