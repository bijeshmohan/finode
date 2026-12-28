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
/// what waits (the owner's ask, 2026-12-28).
struct StuckBar: ViewModifier {
    let api: Api
    let books: Books
    let stuck: [Waiting]
    @State private var asking: Question?

    /// A change the server would not make, in words: refused by the rules, or what it changes was changed or deleted
    /// somewhere else since. Both are shown, and the person picks; nothing is written over without them.
    private struct Question {
        let change: Waiting
        let title: String
        let message: String
        /// What sends it again; none for a delete or a split of an entry that is gone.
        let again: String?
        let drop: String
    }

    func body(content: Content) -> some View {
        content
            .accessory(shown: !stuck.isEmpty) {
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
            .alert(asking?.title ?? "", isPresented: Binding(get: { asking != nil }, set: { if !$0 { asking = nil } }), presenting: asking) { question in
                if let again = question.again { Button(again) { decide(question.change, again: true) } }
                Button(question.drop, role: .destructive) { decide(question.change, again: false) }
                Button("Not now", role: .cancel) {}
            } message: { Text($0.message) }
    }

    private func decide(_ change: Waiting, again: Bool) { Task { try? await api.decide(change, again: again) } }

    private func line(_ name: String?, _ amount: String?, _ kind: String, _ date: String?) -> String {
        [name, amount.map { signedMoney($0, books.grouping, books.currency, sign(ofKind: kind)) }, date.map { shortDate($0, today: books.today) }]
            .compactMap { $0 }.joined(separator: " · ")
    }

    private func ask() {
        guard let change = stuck.first, let why = change.stuck?.why else { return }
        Task {
            let mine = await api.said(change)
            let here = mine.map { [$0.what, line($0.payee, $0.amount, $0.kind, $0.date)].filter { !$0.isEmpty }.joined(separator: "\n") } ?? ""
            switch why {
            case .refused:
                asking = Question(change: change, title: "This couldn't be saved", message: "\(here)\n\n\(change.stuck?.reason ?? "finode didn't say why.")",
                                  again: "Try again", drop: "Discard")
            case .clash:
                let theirs = await savedCopy { try await api.entry(change.action.id) }?.row
                let there = theirs.map { line($0.title, $0.amount, $0.kind, $0.date) } ?? ""
                asking = Question(change: change, title: "Changed in two places", message: "On this phone:\n\(here)\n\nSomewhere else:\n\(there)",
                                  again: "Keep mine", drop: "Keep the other")
            case .gone:
                var again: String?
                var there = "The entry itself was deleted somewhere else."
                if case .change = change.action { again = "Save it again" }
                switch change.action {
                case .books, .people: there = "It was deleted, or merged into another, somewhere else."
                default: break
                }
                asking = Question(change: change, title: "Deleted somewhere else",
                                  message: "On this phone:\n\(here)\n\n\(there)", again: again, drop: "Leave it deleted")
            }
        }
    }
}

private extension View {
    /// The system's own place above the tab bar. iOS 26.0 can't take it away again once it is there, so there it is a line
    /// above the pages, which start under it.
    @ViewBuilder func accessory(shown: Bool, @ViewBuilder content: () -> some View) -> some View {
        if #available(iOS 26.1, *) {
            tabViewBottomAccessory(isEnabled: shown, content: content)
        } else {
            VStack(spacing: 0) {
                if shown { content() }
                self
            }
        }
    }
}
