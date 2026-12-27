import SwiftUI

/// Tags, picked from the side panel (2026-12-27): each with how many entries carry it, on one line, so its row is as tall as a
/// category's (the owner's ask, 2026-12-25). A row's menu views the entries, renames (or merges) and deletes it.
struct TagsScreen: View {
    let api: Api
    let changes: Int
    let changed: () -> Void
    @State private var reread = 0
    @State private var renaming: String?
    @State private var deleting: String?
    @State private var problem: String?
    @Environment(\.record) private var record

    var body: some View {
        Loaded(key: "\(changes)-\(reread)", load: { try await api.tags() }) { (tags: [TagRead]) in
            List {
                if let problem { Text(problem).foregroundStyle(Tokens.danger) }
                ForEach(tags) { tag in
                    NavigationLink(value: Page.tag(tag.tag)) {
                        // Inside the link, so the › stays last: a `.badge` on the link was drawn after it (2026-12-26).
                        LabeledContent {
                            Text(tag.uses, format: .number).accessibilityLabel("\(tag.uses) \(tag.uses == 1 ? "entry" : "entries")")
                        } label: {
                            Text(tag.tag).foregroundStyle(Tokens.text).lineLimit(1)
                        }
                    }
                    .contextMenu {
                        Button("Rename or merge", systemImage: "pencil") { renaming = tag.tag }
                        Button("Delete tag", systemImage: "trash", role: .destructive) { deleting = tag.tag }
                    }
                    .swipeActions {
                        Button("Delete", role: .destructive) { deleting = tag.tag }
                        Button("Rename") { renaming = tag.tag }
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
        .tagActions(api, renaming: $renaming, deleting: $deleting) { _ in
            problem = nil
            reread += 1
            changed()
        } failed: { problem = $0 }
    }
}

extension View {
    /// Renaming (or merging) and deleting a tag, asked for by naming it in `renaming` or `deleting`; from the Tags list and
    /// the tag's own page. `done` gets the name it has now, nil once it is deleted.
    func tagActions(_ api: Api, renaming: Binding<String?>, deleting: Binding<String?>,
                    done: @escaping (String?) -> Void, failed: @escaping (String) -> Void) -> some View {
        modifier(TagActions(api: api, renaming: renaming, deleting: deleting, done: done, failed: failed))
    }
}

private struct TagActions: ViewModifier {
    let api: Api
    @Binding var renaming: String?
    @Binding var deleting: String?
    let done: (String?) -> Void
    let failed: (String) -> Void
    @State private var newName = ""

    func body(content: Content) -> some View {
        content
            .onChange(of: renaming) { _, tag in if let tag { newName = tag } }
            .alert("Rename tag", isPresented: Binding(get: { renaming != nil }, set: { if !$0 { renaming = nil } }), presenting: renaming) { tag in
                TextField("Name", text: $newName).textInputAutocapitalization(.never)
                Button("Rename") {
                    let to = newName.trimmingCharacters(in: .whitespaces)
                    if !to.isEmpty && to != tag { act { try await api.renameTag(tag, to: to) } }
                }
                Button("Cancel", role: .cancel) {}
            } message: { _ in
                Text("Naming another of your tags merges the two.")
            }
            .alert("Delete this tag?", isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } }), presenting: deleting) { tag in
                Button("Delete", role: .destructive) {
                    act {
                        try await api.deleteTag(tag)
                        return nil
                    }
                }
                Button("Cancel", role: .cancel) {}
            } message: { tag in
                Text("\(tag) comes off every entry that carries it. The entries stay as they are.")
            }
    }

    private func act(_ work: @escaping () async throws -> String?) {
        Task {
            do {
                done(try await work())
            } catch {
                failed(error.localizedDescription)
            }
        }
    }
}
