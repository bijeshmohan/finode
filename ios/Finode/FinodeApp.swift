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
    /// Entries saved offline, waiting to be sent.
    let outbox = Outbox()

    init() {
        let address = Bundle.main.object(forInfoDictionaryKey: "FinodeAPIURL") as? String ?? "http://localhost:8000"
        let ref = ModelRef()
        outbox.load()
        api = Api(base: URL(string: address)!, outbox: outbox) { Task { @MainActor in ref.model?.signedIn = false } }
        signedIn = api.hasSession
        ref.model = self
    }
}

@main
struct FinodeApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @StateObject private var model = AppModel()
    @StateObject private var lock = AppLock()
    @AppStorage("appearance") private var appearance = Appearance.auto
    @Environment(\.scenePhase) private var phase

    var body: some Scene {
        WindowGroup {
            Group {
                if model.signedIn {
                    SignedIn(api: model.api)
                        .environmentObject(model.outbox)
                        .overlay { if lock.locked { LockScreen(lock: lock) } }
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
            .onChange(of: phase) { _, now in
                switch now {
                case .background: lock.leaving()
                case .active:
                    appearance.apply()
                    lock.returning()
                default: break
                }
            }
        }
    }
}
