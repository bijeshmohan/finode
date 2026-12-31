import SwiftUI
import UIKit

/// Where a long press on finode's icon asked to go (Info.plist's UIApplicationShortcutItems, 2026-12-12): "add",
/// "transactions" or "budgets". The scene delegate hands each one here; the tabs take it once they show, after sign-in
/// and the lock.
@MainActor
final class QuickActions: ObservableObject {
    static let shared = QuickActions()
    @Published var pending: String?
}

/// Passes the quick action a cold start carries, and one chosen while finode runs, to `QuickActions`.
final class AppDelegate: NSObject, UIApplicationDelegate {
    func application(
        _ application: UIApplication,
        configurationForConnecting connectingSceneSession: UISceneSession,
        options: UIScene.ConnectionOptions
    ) -> UISceneConfiguration {
        // no test can run this: only iOS makes the options of a start, and it starts finode from the icon by itself
        if let item = options.shortcutItem {
            let type = item.type
            Task { @MainActor in QuickActions.shared.pending = type }
        }
        let configuration = UISceneConfiguration(name: nil, sessionRole: connectingSceneSession.role)
        configuration.delegateClass = QuickActionScene.self
        return configuration
    }
}

final class QuickActionScene: NSObject, UIWindowSceneDelegate {
    func windowScene(
        _ windowScene: UIWindowScene,
        performActionFor shortcutItem: UIApplicationShortcutItem,
        completionHandler: @escaping (Bool) -> Void
    ) {
        let type = shortcutItem.type
        Task { @MainActor in QuickActions.shared.pending = type }
        completionHandler(true)
    }
}
