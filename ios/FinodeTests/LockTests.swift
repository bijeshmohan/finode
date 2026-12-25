import SwiftUI
import XCTest
@testable import Finode

@MainActor
final class LockTests: XCTestCase {
    override func tearDown() { UserDefaults.standard.removeObject(forKey: AppLock.key) }

    /// An unlocked finode with the lock on, as after the person has opened it.
    private func unlocked() -> AppLock {
        UserDefaults.standard.set(false, forKey: AppLock.key)
        let lock = AppLock()
        UserDefaults.standard.set(true, forKey: AppLock.key)
        return lock
    }

    func testLocksAfterAMinuteAway() {
        let lock = unlocked()
        let left = Date()
        lock.leaving(at: left)
        lock.returning(at: left.addingTimeInterval(120))
        XCTAssertTrue(lock.locked)
    }

    // The Face ID sheet takes finode off screen and back without it going to the background: that return must not
    // read the old time away again, or finode locks straight after unlocking and asks again, over and over.
    func testTheTimeAwayIsUsedOnce() {
        let lock = unlocked()
        let left = Date()
        lock.leaving(at: left)
        lock.returning(at: left.addingTimeInterval(30))
        lock.returning(at: left.addingTimeInterval(120))
        XCTAssertFalse(lock.locked)
    }

    // The app switcher takes its picture once finode is no longer in front.
    func testTheBooksAreHiddenWheneverFinodeIsNotInFront() {
        let lock = unlocked()
        lock.isInFront(true)
        XCTAssertFalse(lock.hidden)
        lock.isInFront(false)
        XCTAssertTrue(lock.hidden)
        XCTAssertFalse(lock.locked, "a glance at the app switcher does not lock finode")
    }

    func testWithoutTheLockNothingIsHidden() {
        let lock = AppLock()
        lock.isInFront(false)
        XCTAssertFalse(lock.hidden)
    }

    // A sheet is drawn above everything in its own window, so the lock screen must stand in one above that.
    func testTheLockScreenStandsAboveAnOpenSheet() throws {
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        let app = UIWindow(windowScene: scene)
        app.rootViewController = UIViewController()
        app.makeKeyAndVisible()
        defer { app.isHidden = true }
        app.rootViewController?.present(UIViewController(), animated: false)

        UserDefaults.standard.set(true, forKey: AppLock.key)
        let lock = AppLock()
        let cover = LockWindow()
        cover.update(lock, hidden: lock.hidden, look: .auto)
        let above = try XCTUnwrap(scene.windows.first { $0.rootViewController is UIHostingController<LockScreen> })
        XCTAssertFalse(above.isHidden)
        XCTAssertGreaterThan(above.windowLevel, app.windowLevel)
        XCTAssertTrue(above.isKeyWindow, "typing must not reach the page under the lock")

        cover.update(lock, hidden: false, look: .auto)
        XCTAssertTrue(above.isHidden)
        XCTAssertTrue(app.isKeyWindow)
    }
}
