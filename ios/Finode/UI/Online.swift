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

/// Shown over the pages while there is no network: the screens show what the phone last saw, and new entries wait on
/// the phone until the network returns.
struct OfflineBar: View {
    var waiting = 0
    private var line: String {
        switch waiting {
        case 0: "You're offline. New entries will sync when you're back."
        case 1: "You're offline. 1 entry will sync when you're back."
        default: "You're offline. \(waiting) entries will sync when you're back."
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

/// The entries saved on the phone and not yet sent, as rows at the top of a list. One the server refused shows its
/// reason; tapping a row offers Try again and Delete. Nothing shows while nothing waits.
struct WaitingToSync: View {
    let api: Api
    let books: Books
    @EnvironmentObject private var outbox: Outbox
    @State private var chosen: Pending?

    var body: some View {
        if !outbox.items.isEmpty {
            SectionHeading(text: "Waiting to sync").pageBlock()
            ForEach(outbox.items) { item in
                Button { chosen = item } label: {
                    ListRow(
                        icon: "smartphone",
                        title: item.title,
                        line: item.problem.map { "Not saved: \($0)" } ?? "\(dateChip(item.date, today: books.today)) · on this phone",
                        figure: signedMoney(item.amount, books.grouping, books.currency, sign(ofKind: item.kind)),
                        figureColor: item.kind == "income" ? Tokens.positive : Tokens.text)
                }
                .buttonStyle(.plain)
                .pageRow()
            }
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
