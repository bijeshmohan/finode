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

/// Says that a change made here could not be made on the server, just above the tab bar, where it covers no button; a tap
/// asks what to do, one change at a time. Being offline is nothing to tell: everything works, and Settings › Sync says
/// what waits (the owner's ask, 2026-12-28). In the same place, and before that: this version is too old to sync, and
/// nothing can be sent until it is updated.
struct StuckBar: ViewModifier {
    let api: Api
    let books: Books
    let stuck: [Waiting]
    let old: OldVersion?
    @State private var asking: Question?

    /// Money the server could not take (its account was deleted somewhere else since, say): what it was and why, and the
    /// person picks. Everything else it settles by itself.
    private struct Question {
        let change: Waiting
        let message: String
    }

    func body(content: Content) -> some View {
        content
            .accessory(shown: old != nil || !stuck.isEmpty) {
                if let old {
                    OldLine(old: old)
                } else {
                    Button { ask() } label: {
                        Label(stuck.count == 1 ? "1 change couldn’t be saved" : "\(stuck.count) changes couldn’t be saved",
                              systemImage: "exclamationmark.triangle")
                            .font(.subheadline.weight(.medium))
                            .foregroundStyle(Tokens.danger)
                            .lineLimit(1)
                            .frame(maxWidth: .infinity, minHeight: 44)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityHint("Asks what to do")
                }
            }
            .alert("This couldn’t be saved", isPresented: Binding(get: { asking != nil }, set: { if !$0 { asking = nil } }), presenting: asking) { question in
                Button("Try again") { decide(question.change, again: true) }
                Button("Discard", role: .destructive) { decide(question.change, again: false) }
                Button("Not now", role: .cancel) {}
            } message: { Text($0.message) }
    }

    private func decide(_ change: Waiting, again: Bool) { Task { try? await api.decide(change, again: again) } }

    private func line(_ name: String?, _ amount: String?, _ kind: String, _ date: String?) -> String {
        [name, amount.map { signedMoney($0, books.grouping, books.currency, sign(ofKind: kind)) }, date.map { shortDate($0, today: books.today) }]
            .compactMap { $0 }.joined(separator: " · ")
    }

    private func ask() {
        guard let change = stuck.first else { return }
        Task {
            let mine = await api.said(change)
            let here = mine.map { [$0.what, line($0.payee, $0.amount, $0.kind, $0.date)].filter { !$0.isEmpty }.joined(separator: "\n") } ?? ""
            asking = Question(change: change, message: "\(here)\n\n\(change.stuck?.reason ?? "finode didn’t say why.")")
        }
    }
}

/// "Update finode to go on syncing", with the way to the update where the server knows it.
private struct OldLine: View {
    let old: OldVersion
    @Environment(\.openURL) private var openURL
    @Environment(\.tabViewBottomAccessoryPlacement) private var placement

    var body: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 0) {
                Text("Update finode to go on syncing").font(.subheadline.weight(.medium))
                // Beside the shrunken bar there is room for one line.
                if placement != .inline { Text("Everything else works as before.").font(.caption).foregroundStyle(Tokens.muted) }
            }
            .lineLimit(1)
            .minimumScaleFactor(0.8)
            Spacer(minLength: 0)
            if let update = old.update {
                Button("Update") { openURL(update) }.buttonStyle(.inkProminent).controlSize(.small)
            }
        }
        .padding(.horizontal, 16)
        .frame(maxWidth: .infinity, minHeight: 44)
    }
}

private extension View {
    /// The system's own place above the tab bar. iOS 26.0 can't take it away again once it is there, so there it is a line
    /// above the pages, which start under it.
    @ViewBuilder func accessory(shown: Bool, @ViewBuilder content: () -> some View) -> some View {
        if #available(iOS 26.1, *) {
            tabViewBottomAccessory(isEnabled: shown, content: content)
        } else {
            // no test can run this: the tests run on a newer iOS
            VStack(spacing: 0) {
                if shown { content() }
                self
            }
        }
    }
}
