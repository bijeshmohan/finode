import SwiftUI

/// Recurring: the rules that record entries on a schedule, live ones first. A rule's menu skips its next one, pauses or
/// resumes it, changes it in the recurring form, or deletes it (asked first; what it already recorded stays).
struct RecurringScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    let changed: () -> Void
    @State private var reread = 0
    @State private var deleting: RuleRow?
    @State private var problem: String?
    // The recurring form: a new rule ("new") or one being changed (its id).
    @State private var editing: Editing?

    private struct Editing: Identifiable { let id: String }

    var body: some View {
        Loaded(key: "\(changes)-\(reread)", load: { try await api.recurring() }) { (v: RecurringView) in
            List {
                if v.live.isEmpty && v.stopped.isEmpty {
                    Text("Nothing repeats yet. Make a rule with +, or choose Repeat on the Add screen.")
                        .foregroundStyle(Tokens.muted).pageBlock()
                }
                if let problem { Text(problem).foregroundStyle(Tokens.danger).pageBlock() }
                if !v.live.isEmpty { SectionHeading(text: "Live").pageBlock() }
                ForEach(Array(v.live.enumerated()), id: \.element.id) { i, r in rule(r).listCardRow(i, of: v.live.count, tiled: false) }
                if !v.stopped.isEmpty { SectionHeading(text: "Stopped").pageBlock() }
                ForEach(Array(v.stopped.enumerated()), id: \.element.id) { i, r in
                    rule(r).listCardRow(i, of: v.stopped.count, tiled: false)
                }
            }
            .pageList()
        }
        .navigationTitle("Recurring")
        .navigationBarTitleDisplayMode(.large)
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button { editing = Editing(id: "new") } label: { Image(systemName: "plus") }
                    .accessibilityLabel("New recurring")
            }
        }
        .sheet(item: $editing) { e in
            RuleEditScreen(api: api, books: books, ruleId: e.id == "new" ? nil : e.id) {
                editing = nil
                reread += 1
                changed()
            }
        }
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
            if r.status != "ended" {
                Button("Edit rule", systemImage: "pencil") { editing = Editing(id: r.id) }
            }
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
