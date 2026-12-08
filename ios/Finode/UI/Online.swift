import Network
import SwiftUI

/// Whether the phone has a network now; follows it as it comes and goes.
@MainActor
final class Online: ObservableObject {
    @Published private(set) var connected = true
    private let monitor = NWPathMonitor()

    init() {
        monitor.pathUpdateHandler = { [weak self] path in
            let up = path.status == .satisfied
            Task { @MainActor in self?.connected = up }
        }
        monitor.start(queue: DispatchQueue(label: "finode.online"))
    }

    deinit { monitor.cancel() }
}

/// Shown over the pages while there is no network: what is on screen may be out of date, and nothing can be saved.
struct OfflineBar: View {
    var body: some View {
        Label("You're offline. finode will refresh when you're back.", systemImage: "wifi.slash")
            .font(.subheadline)
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
            .glassEffect(.regular, in: Capsule())
            .padding(.horizontal, 16)
            .padding(.bottom, 4)
    }
}
