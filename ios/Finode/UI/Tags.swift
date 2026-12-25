import SwiftUI

/// Tags, one of the main tabs (2026-12-23): each with how many entries carry it, on one line, so its row is as tall as a
/// category's (the owner's ask, 2026-12-25). A row's menu views the entries, renames (or merges) and deletes it.
struct TagsScreen: View {
    let api: Api
    let changes: Int
    let changed: () -> Void
    @State private var reread = 0
    @State private var renaming: TagRead?
    @State private var newName = ""
    @State private var deleting: TagRead?
    @State private var problem: String?
    @Environment(\.record) private var record

    var body: some View {
        Loaded(key: "\(changes)-\(reread)", load: { try await api.tags() }) { (tags: [TagRead]) in
            List {
                if let problem { Text(problem).foregroundStyle(Tokens.danger) }
                ForEach(tags) { tag in
                    NavigationLink(value: Page.tag(tag.tag)) {
                        ListRow(icon: nil, title: tag.tag)
                    }
                    .badge(Text(tag.uses, format: .number).accessibilityLabel("\(tag.uses) \(tag.uses == 1 ? "entry" : "entries")"))
                    .contextMenu {
                        Button("Rename or merge", systemImage: "pencil") { newName = tag.tag; renaming = tag }
                        Button("Delete tag", systemImage: "trash", role: .destructive) { deleting = tag }
                    }
                    .swipeActions {
                        Button("Delete", role: .destructive) { deleting = tag }
                        Button("Rename") { newName = tag.tag; renaming = tag }
                    }
                }
            }
            .pageList()
            .whenEmpty(tags.isEmpty) {
                EmptyPage(symbol: "number", title: "No tags yet",
                          text: "Tags group transactions across categories, such as goa-trip or reimbursable. Add them as you record.") {
                    Button("Record a transaction") { record.run() }.buttonStyle(.glass)
                }
            }
        }
        .navigationTitle("Tags")
        .bigTitle()
        .alert("Rename tag", isPresented: Binding(get: { renaming != nil }, set: { if !$0 { renaming = nil } }), presenting: renaming) { tag in
            TextField("Name", text: $newName).textInputAutocapitalization(.never)
            Button("Rename") {
                let to = newName.trimmingCharacters(in: .whitespaces)
                if !to.isEmpty && to != tag.tag { act { try await api.renameTag(tag.tag, to: to) } }
            }
            Button("Cancel", role: .cancel) {}
        } message: { _ in
            Text("Naming another of your tags merges the two.")
        }
        .alert("Delete this tag?", isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } }), presenting: deleting) { tag in
            Button("Delete", role: .destructive) { act { try await api.deleteTag(tag.tag) } }
            Button("Cancel", role: .cancel) {}
        } message: { tag in
            Text("\(tag.tag) comes off every entry that carries it. The entries stay as they are.")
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
