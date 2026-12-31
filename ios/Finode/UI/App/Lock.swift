import LocalAuthentication
import SwiftUI

/// The app lock: when the person turns it on in Settings, finode asks for Face ID, Touch ID or the passcode when it
/// opens and when it comes back after a minute away, and shows nothing of the books in the app switcher. It only hides
/// the screens on this phone; it does not scramble what is kept on it.
@MainActor
final class AppLock: ObservableObject {
    static let key = "appLock"
    private static let away: TimeInterval = 60

    @Published private(set) var locked: Bool
    private var leftAt: Date?
    // One Face ID question at a time, and only one asked by itself each time finode locks: the rest come from the
    // Unlock button.
    // While the phone is asking, the lock screen shows only the wordmark; the locked note and Unlock button come once
    // a question has ended without unlocking (cancelled, or the face not matched).
    @Published private(set) var unlocking = false
    @Published private(set) var asked = false
    /// Whether finode is the app in front; anything else (the app switcher, a call, the Face ID sheet) covers the books.
    @Published private(set) var front = false

    private let ask: @Sendable () async -> Bool

    /// `ask`: Face ID, Touch ID or the passcode; a test answers for them.
    init(ask: @escaping @Sendable () async -> Bool = AppLock.askPhone) {
        self.ask = ask
        locked = UserDefaults.standard.bool(forKey: AppLock.key)
    }

    private var enabled: Bool { UserDefaults.standard.bool(forKey: AppLock.key) }

    /// Whether this phone has Face ID, Touch ID or a passcode to ask for.
    static var available: Bool { LAContext().canEvaluatePolicy(.deviceOwnerAuthentication, error: nil) }

    /// What the phone asks with, for the setting's name.
    static var method: String {
        let context = LAContext()
        _ = context.canEvaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, error: nil)
        switch context.biometryType {
        case .faceID: return "Face ID"
        case .touchID: return "Touch ID"
        case .opticID: return "Optic ID"
        default: return "your passcode"
        }
    }

    /// Whether the books must not be seen: locked, or the lock is on and finode is not in front.
    var hidden: Bool { locked || (enabled && !front) }

    func isInFront(_ now: Bool) { if front != now { front = now } }

    func leaving(at now: Date = Date()) { leftAt = now }

    /// Back on screen. The time away is used once: the Face ID sheet itself takes finode off screen and back, and
    /// reading the same time again would lock it straight after it unlocked, and ask again, over and over.
    func returning(at now: Date = Date()) {
        guard let away = leftAt else { return }
        leftAt = nil
        guard enabled, now.timeIntervalSince(away) > AppLock.away else { return }
        locked = true
        asked = false
    }

    /// The question finode asks by itself when the lock screen shows: once each time it locks.
    func unlockOnce() async {
        guard locked, !asked else { return }
        await unlock()
    }

    func unlock() async {
        guard locked, !unlocking else { return }
        asked = true
        unlocking = true
        defer { unlocking = false }
        if await ask() { locked = false }
    }

    // no test can run this: the phone itself asks for the face, the finger or the passcode
    nonisolated private static func askPhone() async -> Bool {
        (try? await LAContext().evaluatePolicy(.deviceOwnerAuthentication, localizedReason: "Unlock your books")) ?? false
    }
}

/// The plain page with the wordmark: what stands in for the books while they may not be seen.
struct LockCover: View {
    var body: some View {
        ZStack {
            Tokens.bg.ignoresSafeArea()
            Text("finode").font(.largeTitle.weight(.semibold)).foregroundStyle(Tokens.text)
                .accessibilityLabel("finode is locked")
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

/// finode locked: nothing of the books shows until Face ID, Touch ID or the passcode is given. While the phone asks,
/// only the wordmark shows on the plain page, as when finode opens; the locked note and the Unlock button come only if
/// the question ends without unlocking.
struct LockScreen: View {
    @ObservedObject var lock: AppLock

    private var choosing: Bool { lock.locked && lock.asked && !lock.unlocking }

    var body: some View {
        ZStack {
            Tokens.bg.ignoresSafeArea()
            if choosing {
                VStack(spacing: 16) {
                    Spacer()
                    Image(systemName: "lock.fill").font(.system(size: 44)).foregroundStyle(Tokens.text)
                    Text("finode is locked").font(.title2.weight(.semibold)).foregroundStyle(Tokens.text)
                    Text("Use \(AppLock.method) to open your books.").foregroundStyle(Tokens.muted)
                    Spacer()
                    Button { Task { await lock.unlock() } } label: {
                        Text("Unlock").font(.headline).frame(maxWidth: .infinity).padding(.vertical, 4)
                    }
                    .buttonStyle(.inkProminent)
                    .controlSize(.large)
                }
                .padding(24)
                .transition(.opacity)
            } else {
                LockCover()
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .animation(.easeOut(duration: 0.2), value: choosing)
        .tint(Tokens.text)
        // Asked only once finode is in front: a question started while it is still opening is cancelled by the phone.
        .task(id: lock.front) {
            guard lock.front else { return }
            await lock.unlockOnce()
        }
    }
}

/// Holds the lock screen in a window of its own above the app's: a sheet or a full-screen page (Add) opens over
/// anything drawn inside the app's window, so a lock screen drawn there left them in sight and in use (2026-12-25).
@MainActor
final class LockWindow {
    private var window: UIWindow?
    private weak var under: UIWindow?

    /// Shows or takes away the lock screen. `locked` also takes the keyboard and touches from the app; a passing cover
    /// (the app switcher) leaves them, so typing goes on where it was.
    func update(_ lock: AppLock, hidden: Bool, look: Appearance) {
        guard hidden else { return remove() }
        let window = window ?? make(lock)
        guard let window else { return }
        self.window = window
        window.overrideUserInterfaceStyle = look.style
        window.isHidden = false
        if lock.locked, !window.isKeyWindow {
            under = window.windowScene?.keyWindow
            under?.endEditing(true)
            window.makeKey()
        }
    }

    private func make(_ lock: AppLock) -> UIWindow? {
        let scenes = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
        guard let scene = scenes.first(where: { $0.activationState == .foregroundActive }) ?? scenes.first else { return nil }
        let window = UIWindow(windowScene: scene)
        window.windowLevel = .alert + 1
        window.rootViewController = UIHostingController(rootView: LockScreen(lock: lock))
        window.accessibilityViewIsModal = true
        return window
    }

    private func remove() {
        guard let window else { return }
        let wasKey = window.isKeyWindow
        window.isHidden = true
        self.window = nil
        if wasKey { under?.makeKey() }
    }
}
