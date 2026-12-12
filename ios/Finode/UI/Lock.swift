import LocalAuthentication
import SwiftUI

/// The app lock: when the person turns it on in Settings, finode asks for Face ID, Touch ID or the passcode when it
/// opens and when it comes back after a minute away. It only hides the screens on this phone; the books stay on the
/// server.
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

    init() {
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
        let context = LAContext()
        let given = (try? await context.evaluatePolicy(.deviceOwnerAuthentication, localizedReason: "Unlock your books")) ?? false
        if given { locked = false }
    }
}

/// finode locked: nothing of the books shows until Face ID, Touch ID or the passcode is given. While the phone asks,
/// only the wordmark shows on the plain page, as when finode opens; the locked note and the Unlock button come only if
/// the question ends without unlocking.
struct LockScreen: View {
    @ObservedObject var lock: AppLock
    @Environment(\.scenePhase) private var phase

    private var choosing: Bool { lock.asked && !lock.unlocking }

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
                    .buttonStyle(.glassProminent)
                    .controlSize(.large)
                }
                .padding(24)
                .transition(.opacity)
            } else {
                Text("finode").font(.largeTitle.weight(.semibold)).foregroundStyle(Tokens.text)
                    .accessibilityLabel("finode is locked")
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .animation(.easeOut(duration: 0.2), value: choosing)
        // Asked only once finode is on screen: a question started while it is still opening is cancelled by the phone.
        .task(id: phase == .active) {
            guard phase == .active else { return }
            await lock.unlockOnce()
        }
    }
}
