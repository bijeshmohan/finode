import SwiftUI

/// Lets the API tell the app it signed out, without holding the app alive.
private final class ModelRef: @unchecked Sendable {
    weak var model: AppModel?
}

/// The app's one API client and whether there is a session.
@MainActor
final class AppModel: ObservableObject {
    @Published var signedIn: Bool
    let api: Api
    /// Entries with people saved offline, waiting to be sent.
    let outbox = Outbox()
    /// What was done to the books on this phone and is not back from the server yet.
    let changes = Changes()

    init() {
        let address = Bundle.main.object(forInfoDictionaryKey: "FinodeAPIURL") as? String ?? "http://localhost:8000"
        let ref = ModelRef()
        outbox.load()
        api = Api(base: URL(string: address)!, outbox: outbox, changes: changes) { Task { @MainActor in ref.model?.signedIn = false } }
        signedIn = api.hasSession
        ref.model = self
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
            Group {
                if let trial = SwitchTrial.asked {
                    SwitchTrial(kind: trial)
                } else if model.signedIn {
                    SignedIn(api: model.api)
                        .environmentObject(model.outbox)
                        .environmentObject(model.changes)
                        // The lock screen has a window of its own (LockWindow); this one hides the books in the moment
                        // before that window stands, as finode opens.
                        .overlay { if lock.locked { LockCover() } }
                } else {
                    SignInScreen(api: model.api) { model.signedIn = true }
                }
            }
            .tint(Tokens.text)
            // The look goes on the window itself, not through preferredColorScheme: SwiftUI does not always let go of
            // a scheme it was once given, so after Light or Dark, Automatic stayed in that look instead of following
            // the phone (2026-12-14). The window's own setting returns to the phone's whenever it is set back.
            .onAppear { appearance.apply() }
            .onChange(of: appearance) { _, now in now.apply() }
            .onAppear { cover() }
            .onChange(of: lock.hidden) { cover() }
            .onChange(of: lock.locked) { cover() }
            .onChange(of: model.signedIn) { cover() }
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

    /// Nobody signed in: there are no books to hide.
    private func cover() {
        lockWindow.update(lock, hidden: model.signedIn && lock.hidden, look: appearance)
    }
}
