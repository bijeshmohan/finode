import XCTest
@testable import Finode

@MainActor
final class LockTests: XCTestCase {
    override func tearDown() { UserDefaults.standard.removeObject(forKey: AppLock.key) }

    /// An unlocked finode with the lock on, as after the person has opened it.
    private func unlocked() -> AppLock {
        UserDefaults.standard.set(false, forKey: AppLock.key)
        let lock = unlocked()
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
}
