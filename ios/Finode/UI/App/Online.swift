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

/// Shown over the pages while there is no network: the screens show the books on the phone, and what is done to them
/// waits there until the network returns.
struct OfflineBar: View {
    var waiting = 0
    private var line: String {
        switch waiting {
        case 0: "You're offline. Changes will sync when you're back."
        case 1: "You're offline. 1 change will sync when you're back."
        default: "You're offline. \(waiting) changes will sync when you're back."
        }
    }

    var body: some View {
        Label(line, systemImage: "wifi.slash")
            .font(.subheadline)
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
            .glassEffect(.regular, in: Capsule())
            .padding(.horizontal, 16)
            .padding(.bottom, 4)
    }
}

/// Shown over the pages while a change made here could not be made on the server: tapping it asks what to do, one change
/// at a time.
struct StuckBar: View {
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

    var body: some View {
        Button { ask() } label: {
            Label(stuck.count == 1 ? "1 change couldn't be saved. Tap to fix it." : "\(stuck.count) changes couldn't be saved. Tap to fix them.",
                  systemImage: "exclamationmark.triangle")
                .font(.subheadline)
                .foregroundStyle(Tokens.danger)
                .padding(.horizontal, 14)
                .padding(.vertical, 10)
        }
        .buttonStyle(.plain)
        .glassEffect(.regular.interactive(), in: Capsule())
        .padding(.horizontal, 16)
        .padding(.bottom, 4)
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
                if case .books = change.action { there = "It was deleted, or merged into another, somewhere else." }
                asking = Question(change: change, title: "Deleted somewhere else",
                                  message: "On this phone:\n\(here)\n\n\(there)", again: again, drop: "Leave it deleted")
            }
        }
    }
}

/// The entries with people saved on the phone and not yet sent, as rows at the top of a list. One the server refused shows its
/// reason; tapping a row offers Try again and Delete. Nothing shows while nothing waits.
struct WaitingToSync: View {
    let api: Api
    let books: Books
    @EnvironmentObject private var outbox: Outbox
    @State private var chosen: Pending?

    var body: some View {
        if !outbox.items.isEmpty {
            Section {
                ForEach(outbox.items) { item in
                    Button { chosen = item } label: {
                        ListRow(
                            icon: "smartphone",
                            title: item.title,
                            line: item.problem.map { "Not saved: \($0)" } ?? "\(dateChip(item.date, today: books.today)) · on this phone",
                            figure: signedMoney(item.amount, books.grouping, books.currency, sign(ofKind: item.kind)),
                            figureColor: item.kind == "income" ? Tokens.positive : Tokens.text)
                    }
                }
            } header: {
                Text("Waiting to sync")
                    .alert(chosen?.title ?? "", isPresented: Binding(get: { chosen != nil }, set: { if !$0 { chosen = nil } }), presenting: chosen) { item in
                        Button("Try again") {
                            outbox.retry(item.id)
                            Task { await outbox.sync(api: api) }
                        }
                        Button("Delete", role: .destructive) { outbox.remove(item.id) }
                        Button("Cancel", role: .cancel) {}
                    } message: { item in
                        Text(item.problem.map { "finode didn't save this entry: \($0)" }
                             ?? "This entry is saved on this phone and will be sent to finode when you're back online.")
                    }
            }
        }
    }
}
