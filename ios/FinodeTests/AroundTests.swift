import Combine
import SwiftUI
import UserNotifications
import XCTest
@testable import Finode

/// What the phone itself keeps for finode: the sign-in in the Keychain, what waits to be sent as the app is left, the
/// widgets' words, and where a long press on the icon goes.
@MainActor
final class AroundTests: XCTestCase {
    private var site: Site!
    private var api: Api!

    override func setUp() async throws {
        site = try await Site()
        site.books = try Server("household")
        TokenStore().clear()
        ViewCache().clear()
        api = Api(base: URL(string: site.address)!, changes: Changes(), booksFile: noBooks()) { _ in }
    }

    override func tearDown() async throws {
        TokenStore().clear()
        ViewCache().clear()
        site.close()
        QuickActions.shared.pending = nil
        UserDefaults.standard.removeObject(forKey: AppLock.key)
    }

    private func pair(_ access: String) throws -> TokenPair { try Api.decoder.decode(TokenPair.self, from: Data(Site.pair(access: access).utf8)) }

    /// Waits for what finode does on its own time.
    private func soon(_ what: String, line: UInt = #line, _ holds: () async -> Bool) async throws {
        for _ in 0..<50 {
            if await holds() { return }
            try await Task.sleep(for: .milliseconds(100))
        }
        XCTFail("\(what): not so", line: line)
    }

    func testTheSignInIsKeptReplacedAndForgotten() throws {
        XCTAssertNil(TokenStore().load())
        TokenStore().save(try pair("one"))
        XCTAssertEqual(TokenStore().load()?.accessToken.hasPrefix("one."), true)
        TokenStore().save(try pair("two"))
        XCTAssertEqual(TokenStore().load()?.accessToken.hasPrefix("two."), true)
        TokenStore().clear()
        XCTAssertNil(TokenStore().load())
    }

    func testWhatWaitsIsSentAsTheAppIsLeft() async throws {
        TokenStore().save(try pair("one"))
        let read = try await api.refreshBooks()
        XCTAssertTrue(read)
        site.gone = true
        try await api.newEnvelope(NewEnvelope(name: "Gifts"))
        XCTAssertFalse(api.changes.unsent.isEmpty)
        await BackgroundSend.run(api)
        XCTAssertFalse(api.changes.unsent.isEmpty, "No network: it waits on")

        site.gone = false
        BackgroundSend.leaving(api: api)
        try await soon("sent") { self.api.changes.unsent.isEmpty }
        func sent() -> Int { site.asked.count { $0.hasPrefix("POST /api/sync") } }
        let asked = sent()
        XCTAssertGreaterThan(asked, 0)

        BackgroundSend.leaving(api: api)
        try await Task.sleep(for: .milliseconds(200))
        XCTAssertEqual(sent(), asked, "Nothing waits, so nothing is sent")
    }

    /// On coming back several parts of the app read the server at once: whichever is first, the pages are read again.
    func testWhatAnotherPartReadFirstStillCountsAsNew() async throws {
        TokenStore().save(try pair("one"))
        _ = try await api.refreshBooks()
        let left = await api.booksRevision()
        let first = try await api.categoryChoices("expense").first
        let id = try XCTUnwrap(first?.id)
        try site.books.make(.books(.removeCategory(id: id, date: "2026-09-10")))
        _ = try await api.sendWaiting()
        let now = try await api.refreshBooks()
        XCTAssertFalse(now)
        let since = try await api.refreshBooks(since: left)
        XCTAssertTrue(since)
    }

    func testWithoutASignInNothingIsSent() async {
        await BackgroundSend.run(api)
        XCTAssertEqual(site.asked, [])
    }

    func testTheWidgetsAreToldWhatTheBooksSay() async throws {
        let group = try XCTUnwrap(Bundle.main.object(forInfoDictionaryKey: "FinodeAppGroup") as? String)
        let store = try XCTUnwrap(UserDefaults(suiteName: group))
        store.removeObject(forKey: "widgetSnapshot")
        defer { store.removeObject(forKey: "widgetSnapshot") }
        let books = Books(today: "2026-09-10", currency: "INR")

        await WidgetFeed.refresh(api: api, books: books)
        XCTAssertNil(WidgetSnapshot.load(), "What can't be read changes nothing")

        let day = try XCTUnwrap((try workedExample("household")["days"] as? [[String: Any]])?.first { $0["today"] as? String == "2026-09-10" })
        for page in try XCTUnwrap(day["pages"] as? [[String: Any]]) where ["/api/views/home", "/api/views/coming-up"].contains(page["path"] as? String) {
            site["GET \(page["path"]!)"] = (200, String(decoding: try JSONSerialization.data(withJSONObject: page["answer"]!), as: UTF8.self))
        }
        site["GET /api/sync"] = (404, "{}")
        TokenStore().save(try pair("one"))
        await WidgetFeed.refresh(api: api, books: books)
        let said = try XCTUnwrap(WidgetSnapshot.load())
        XCTAssertEqual(said.month, "September")
        XCTAssertTrue(said.figure.hasPrefix("₹"), said.figure)
        XCTAssertEqual(said.coming.count, min(3, said.comingCount))
        XCTAssertTrue(said.coming.allSatisfy { !$0.title.isEmpty && $0.amount.contains("₹") })
    }

    func testTheLastBackupIsSaidByItsDay() {
        let today = Day(local: Date())
        XCTAssertEqual(LastBackup.line(""), "Not yet")
        XCTAssertEqual(LastBackup.line("\(today.year)-02-03"), "Last on 3 February")
        XCTAssertEqual(LastBackup.line("2020-11-30"), "Last on 30 November 2020")
    }

    func testBillRemindersFollowTheToDoListWhileTheyAreOn() async throws {
        defer { UserDefaults.standard.removeObject(forKey: BillReminders.key) }
        let center = UNUserNotificationCenter.current()
        func set() async -> [String] { await center.pendingNotificationRequests().map(\.identifier).filter { $0.hasPrefix("bill-") } }
        let today = Day(local: Date()), due = today.adding(days: 5)
        let books = Books(today: today.iso, currency: "INR")
        site["GET /api/sync"] = (404, "{}")
        site["GET /api/views/todo"] = (200, #"{"card_bills": [{"account_id": "a", "name": "Visa", "bill": "900", "due_date": "\#(due.iso)", "days_to_due": 5}]}"#)
        TokenStore().save(try pair("one"))

        await BillReminders.refresh(api: api, books: books)
        XCTAssertEqual(site.asked.filter { $0.hasPrefix("GET /api/views/todo") }, [], "Off: nothing is read")

        UserDefaults.standard.set(true, forKey: BillReminders.key)
        await BillReminders.refresh(api: api, books: books)
        XCTAssertEqual(site.asked.filter { $0.hasPrefix("GET /api/views/todo") }.count, 1)
        // iOS keeps a reminder only once the person let finode notify, which a test can't answer for them.
        let allowed = await center.notificationSettings().authorizationStatus == .authorized
        let kept = await set()
        XCTAssertEqual(!kept.isEmpty, allowed)
        await BillReminders.clear()
        let left = await set()
        XCTAssertEqual(left, [])
    }

    func testAnIconOfEveryShapeIsDrawn() {
        let shapes: [(String, CGRect)] = [
            (#"<ellipse cx="10" cy="8" rx="4" ry="2"/>"#, CGRect(x: 6, y: 6, width: 8, height: 4)),
            (#"<rect x="2" y="3" width="10" height="5" ry="1"/>"#, CGRect(x: 2, y: 3, width: 10, height: 5)),
            (#"<line x1="1" y1="2" x2="9" y2="4"/>"#, CGRect(x: 1, y: 2, width: 8, height: 2)),
            (#"<polyline points="1 2 5 6 9 2"/>"#, CGRect(x: 1, y: 2, width: 8, height: 4)),
            (#"<polygon points="1,2 5,6 9,2"/>"#, CGRect(x: 1, y: 2, width: 8, height: 4)),
            (#"<path d="M2 2H10V6h-4v4q2 2 4 0T14 10S16 12 18 10z"/>"#, CGRect(x: 2, y: 2, width: 16, height: 9)),
        ]
        for (markup, box) in shapes {
            let drawn = SVGMarkup.path(markup).boundingRect
            for (one, other) in [(drawn.minX, box.minX), (drawn.minY, box.minY), (drawn.width, box.width), (drawn.height, box.height)] {
                XCTAssertEqual(one, other, accuracy: 1.1, markup)
            }
        }
        XCTAssertTrue(SVGMarkup.path(#"<polygon points=""/>"#).isEmpty)
        XCTAssertEqual(IconBook.path("no such icon").boundingRect, IconBook.path("circle-dashed").boundingRect)
        XCTAssertEqual(IconBook.tint("no such icon"), "slate")
    }

    func testALongPressOnTheIconIsPassedOn() async throws {
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        // The app around these tests takes it at once, so what came by is what is looked at.
        var done = false, passed: [String?] = []
        let watch = QuickActions.shared.$pending.sink { passed.append($0) }
        defer { watch.cancel() }
        QuickActionScene().windowScene(scene, performActionFor: UIApplicationShortcutItem(type: "transactions", localizedTitle: "Transactions")) { done = $0 }
        XCTAssertTrue(done)
        try await soon("passed on") { passed.contains("transactions") }
    }

    func testTheLockAsksOnceByItselfThenOnlyWhenTapped() async {
        UserDefaults.standard.set(true, forKey: AppLock.key)
        let phone = Phone()
        let lock = AppLock { await phone.answer() }
        XCTAssertTrue(lock.locked && !lock.asked)
        await lock.unlockOnce()
        XCTAssertTrue(lock.locked && lock.asked && !lock.unlocking, "Not given: it stays locked")
        await lock.unlockOnce()
        var times = await phone.times
        XCTAssertEqual(times, 1)
        await phone.give()
        await lock.unlock()
        XCTAssertFalse(lock.locked)
        await lock.unlock()
        times = await phone.times
        XCTAssertEqual(times, 2, "Open: nothing to ask")
        XCTAssertFalse(AppLock.method.isEmpty)
    }

    func testTheLockScreenAsksByItselfOnceFinodeIsInFront() async throws {
        UserDefaults.standard.set(true, forKey: AppLock.key)
        let phone = Phone()
        await phone.give()
        let lock = AppLock { await phone.answer() }
        let window = UIWindow(windowScene: try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first))
        window.rootViewController = UIHostingController(rootView: LockScreen(lock: lock))
        window.makeKeyAndVisible()
        defer { window.isHidden = true }
        lock.isInFront(true)
        try await soon("unlocked") { !lock.locked }
        let times = await phone.times
        XCTAssertEqual(times, 1)
    }

    func testTheLockScreenSaysHowToOpenTheBooksOnceTheQuestionEnded() async throws {
        UserDefaults.standard.set(true, forKey: AppLock.key)
        let lock = AppLock { false }
        func picture() throws -> Data { try XCTUnwrap(ImageRenderer(content: LockScreen(lock: lock).frame(width: 390, height: 700)).uiImage?.pngData()) }
        let asking = try picture()
        await lock.unlock()
        XCTAssertNotEqual(asking, try picture())
    }
}

/// Stands in for Face ID.
private actor Phone {
    private(set) var times = 0
    private var given = false
    func give() { given = true }
    func answer() -> Bool {
        times += 1
        return given
    }
}
