import SwiftUI

/// Recurring: the rules that record entries on a schedule, live ones first. A rule's menu skips its next one, pauses or
/// resumes it, or deletes it (asked first; what it already recorded stays).
struct RecurringScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    let changed: () -> Void
    @State private var reread = 0
    @State private var deleting: RuleRow?
    @State private var problem: String?

    var body: some View {
        Loaded(key: "\(changes)-\(reread)", load: { try await api.recurring() }) { (v: RecurringView) in
            List {
                if v.live.isEmpty && v.stopped.isEmpty {
                    Text("Nothing repeats yet. On the Add screen, choose Repeat to record an entry on a schedule.")
                        .foregroundStyle(Tokens.muted).pageBlock()
                }
                if let problem { Text(problem).foregroundStyle(Tokens.danger).pageBlock() }
                if !v.live.isEmpty { SectionHeading(text: "Live").pageBlock() }
                ForEach(v.live) { rule($0).pageRow() }
                if !v.stopped.isEmpty { SectionHeading(text: "Stopped").pageBlock() }
                ForEach(v.stopped) { rule($0).pageRow() }
            }
            .pageList()
        }
        .navigationTitle("Recurring")
        .navigationBarTitleDisplayMode(.large)
        .alert("Delete this rule?", isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } }),
               presenting: deleting) { r in
            Button("Delete", role: .destructive) { act { try await api.deleteRule(r.id) } }
            Button("Cancel", role: .cancel) {}
        } message: { r in
            Text("\(r.title) stops repeating. The entries it already recorded stay.")
        }
    }

    private func rule(_ r: RuleRow) -> some View {
        Menu {
            if r.status == "active" || r.status == "error" {
                Button("Skip next", systemImage: "forward") { act { try await api.ruleAction(r.id, "skip") } }
                Button("Pause", systemImage: "pause") { act { try await api.ruleAction(r.id, "pause") } }
            }
            if r.status == "paused" {
                Button("Resume", systemImage: "play") { act { try await api.ruleAction(r.id, "resume") } }
            }
            Button("Delete rule", systemImage: "trash", role: .destructive) { deleting = r }
        } label: {
            ListRow(icon: nil, title: r.title, line: line(r),
                    figure: withCurrency(formatMoney(r.amount, books.grouping), books.currency),
                    figureColor: r.status == "error" ? Tokens.negative : Tokens.text)
        }
        .buttonStyle(.plain)
    }

    private func line(_ r: RuleRow) -> String {
        switch r.status {
        case "paused": "\(r.schedule) · paused"
        case "ended": "\(r.schedule) · ended"
        case "error": r.lastError ?? "Could not record the last one"
        default: "\(r.schedule) · next \(shortDate(r.nextDate, today: books.today))"
        }
    }

    private func act(_ work: @escaping () async throws -> Void) {
        Task {
            do {
                try await work()
                problem = nil
                reread += 1
                changed()
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}
