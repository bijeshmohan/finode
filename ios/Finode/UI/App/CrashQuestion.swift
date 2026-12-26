import SwiftUI

/// After the first crash, over the tabs: whether to send a report when this happens, asked once. Once allowed, what waits
/// is sent as finode opens or comes back.
struct CrashQuestion: ViewModifier {
    let api: Api
    @ObservedObject private var crashes = CrashReports.shared
    @Environment(\.scenePhase) private var phase

    init(api: Api) { self.api = api }

    func body(content: Content) -> some View {
        content
            .alert("finode closed by itself", isPresented: Binding(get: { crashes.asks }, set: { _ in })) {
                Button("Don’t send", role: .cancel) { crashes.choose(false) }
                Button("Send") { crashes.choose(true) }.keyboardShortcut(.defaultAction)
            } message: {
                Text("Send a report when this happens? It says which part of the code failed, never what you entered, or who you are. You can change this in Settings.")
            }
            .task(id: "\(crashes.waiting.count)-\(crashes.on)-\(phase == .active)") {
                guard phase == .active else { return }
                await crashes.send { try await api.crashed($0) }
            }
    }
}
