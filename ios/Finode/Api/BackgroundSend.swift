import BackgroundTasks
import UIKit

/// Sends what was done on the phone when the app is not on screen: iOS gives it a little time as it is left, and another
/// go later (when it chooses) if something still waits, so a change made with no network is not held back until the app is
/// opened again.
enum BackgroundSend {
    /// Also in Info.plist (BGTaskSchedulerPermittedIdentifiers).
    static let id = "app.finode.send"

    /// The app went off the screen.
    @MainActor
    static func leaving(api: Api) {
        guard !api.changes.unsent.isEmpty || api.outbox.items.contains(where: { $0.problem == nil }) else { return }
        ask()
        let time = LeavingTime()
        time.start(id)
        Task { @MainActor in
            await send(api)
            time.end()
        }
    }

    /// iOS woke the app for it.
    static func run(_ api: Api) async {
        guard api.hasSession, await !send(api) else { return }
        ask()
    }

    /// True when nothing waits any more.
    @discardableResult
    private static func send(_ api: Api) async -> Bool {
        let sent = (try? await api.sendWaiting()) ?? false
        await api.outbox.sync(api: api)
        let left = await api.outbox.items.contains { $0.problem == nil }
        return sent && !left
    }

    private static func ask() { try? BGTaskScheduler.shared.submit(BGAppRefreshTaskRequest(identifier: id)) }
}

/// The little time iOS gives an app that is being left, given back as soon as it is not needed.
@MainActor
private final class LeavingTime {
    private var task = UIBackgroundTaskIdentifier.invalid

    func start(_ name: String) {
        task = UIApplication.shared.beginBackgroundTask(withName: name) { MainActor.assumeIsolated { self.end() } }
    }

    func end() {
        guard task != .invalid else { return }
        UIApplication.shared.endBackgroundTask(task)
        task = .invalid
    }
}
