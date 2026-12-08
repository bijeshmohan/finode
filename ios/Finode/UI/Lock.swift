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

    func leaving() { leftAt = Date() }

    func returning() {
        guard enabled, let leftAt, Date().timeIntervalSince(leftAt) > AppLock.away else { return }
        locked = true
    }

    func unlock() async {
        let context = LAContext()
        let given = (try? await context.evaluatePolicy(.deviceOwnerAuthentication, localizedReason: "Unlock your books")) ?? false
        if given { locked = false }
    }
}

/// finode locked: nothing of the books shows until Face ID, Touch ID or the passcode is given.
struct LockScreen: View {
    @ObservedObject var lock: AppLock

    var body: some View {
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
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(.ultraThinMaterial)
        .background(Tokens.bg)
        .task { await lock.unlock() }
    }
}
