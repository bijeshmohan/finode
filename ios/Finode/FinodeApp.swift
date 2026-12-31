import SwiftUI

/// Lets the API tell the app that sync was turned on or off, without holding the app alive.
private final class ModelRef: @unchecked Sendable {
    weak var model: AppModel?
}

/// The app's one API client and whether someone is signed in, so the books sync.
@MainActor
final class AppModel: ObservableObject {
    @Published var synced: Bool
    let api: Api
    /// What was done to the books on this phone and is not back from the server yet.
    let changes = Changes()

    init() {
        var address = Bundle.main.object(forInfoDictionaryKey: "FinodeAPIURL") as? String ?? "http://localhost:8000"
        var booksFile: URL?
        #if DEBUG
        // The whole-app tests (FinodeUITests) start a finode that was never opened before, on books and a server of
        // their own. A release build has none of this.
        let asked = ProcessInfo.processInfo.environment
        if let books = asked["FINODE_TEST_BOOKS"], let server = asked["FINODE_TEST_SERVER"] {
            address = server
            booksFile = URL(fileURLWithPath: books)
            UIView.setAnimationsEnabled(false)
            if asked["FINODE_TEST_AGAIN"] == nil {
                TokenStore().clear()
                ViewCache().clear()
                UserDefaults.standard.removePersistentDomain(forName: Bundle.main.bundleIdentifier ?? "")
            }
        }
        #endif
        let ref = ModelRef()
        api = Api(base: URL(string: address)!, changes: changes, booksFile: booksFile) { on in Task { @MainActor in ref.model?.synced = on } }
        synced = api.hasSession
        ref.model = self
        CrashReports.shared.watch()
    }
}

@main
struct FinodeApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @StateObject private var model = AppModel()
    @StateObject private var lock = AppLock()
    @State private var lockWindow = LockWindow()
    @AppStorage("appearance") private var appearance = Appearance.auto
    @Environment(\.scenePhase) private var phase

    var body: some Scene {
        WindowGroup {
            // Nobody has to sign in: the phone keeps books of its own until sync is turned on.
            OpenBooks(api: model.api)
                .environmentObject(model.changes)
                .environment(\.synced, model.synced)
                // A widget names the place it opens, as a long press on the icon does.
                .onOpenURL { url in if url.scheme == "finode" { QuickActions.shared.pending = String(url.absoluteString.dropFirst("finode:".count)) } }
                // The lock screen has a window of its own (LockWindow); this one hides the books in the moment before
                // that window stands, as finode opens.
                .overlay { if lock.locked { LockCover() } }
            .tint(Tokens.text)
            // The look goes on the window itself, not through preferredColorScheme: SwiftUI does not always let go of
            // a scheme it was once given, so after Light or Dark, Automatic stayed in that look instead of following
            // the phone (2026-12-14). The window's own setting returns to the phone's whenever it is set back.
            .onAppear { appearance.apply() }
            .onChange(of: appearance) { _, now in now.apply() }
            .onAppear { cover() }
            .onChange(of: lock.hidden) { cover() }
            .onChange(of: lock.locked) { cover() }
            .onChange(of: phase, initial: true) { _, now in
                switch now {
                case .background:
                    lock.leaving()
                    BackgroundSend.leaving(api: model.api)
                case .active:
                    appearance.apply()
                    lock.returning()
                default: break
                }
                // After `returning`, so a finode that locks on coming back never shows the books in between.
                lock.isInFront(now == .active)
            }
        }
        .backgroundTask(.appRefresh(BackgroundSend.id)) { [api = model.api] in await BackgroundSend.run(api) }
    }

    private func cover() {
        lockWindow.update(lock, hidden: lock.hidden, look: appearance)
    }
}
