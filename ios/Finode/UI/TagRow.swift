import SwiftUI

/// Choosing an entry's tags, in its Tags row (2026-12-25): a search button, then the tags on the entry and the ones
/// suggested for it (the payee's usual tags first, then the most recent); a tap puts a tag on or takes it off, and the
/// check ends it. Search turns the row into a field: the matching tags show above it, Create last for a new name, and a
/// name that breaks a rule says why (TagRules). A chosen tag turns solid.
struct TagRow: View {
    let api: Api
    @Binding var tags: [String]
    let payee: String
    let done: () -> Void
    @State private var suggested: [String] = []
    @State private var all: [String] = []
    @State private var searching = false
    @State private var typed = ""
    @FocusState private var focused: Bool

    private var full: Bool { tags.count >= TagRules.maxPerEntry }

    var body: some View {
        Group {
            if searching {
                search
            } else {
                HStack(spacing: 8) {
                    row
                    Button(action: done) { Image(systemName: "checkmark").font(.subheadline.weight(.semibold)).frame(width: 36, height: 36) }
                        .buttonStyle(.plain)
                        .accessibilityLabel("Done with tags")
                }
            }
        }
        .task(id: payee.lowercased()) {
            // Typing the payee asks again only once it rests a moment.
            try? await Task.sleep(for: .milliseconds(250))
            guard !Task.isCancelled else { return }
            if let found = try? await api.tagSuggestions(payee: payee.trimmingCharacters(in: .whitespaces)) {
                suggested = found
            }
        }
    }

    private var row: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                Button {
                    searching = true
                    focused = true
                    Task { all = ((try? await api.tags()) ?? []).map(\.tag) }
                } label: {
                    Image(systemName: "magnifyingglass").font(.subheadline.weight(.semibold)).frame(width: 36, height: 36)
                }
                .buttonStyle(.plain)
                .background(Tokens.surface2, in: Circle())
                .accessibilityLabel("Find or add a tag")
                ForEach(tags + suggested.filter { !tags.contains($0) }, id: \.self) { chip($0) }
            }
            .padding(.horizontal, 2)
        }
        .foregroundStyle(Tokens.text)
        .accessibilityElement(children: .contain)
        .accessibilityLabel("Tags")
    }

    private var search: some View {
        let wanted = TagRules.clean(typed)
        var names: [String] = []
        for name in tags + all + suggested where !names.contains(name) { names.append(name) }
        let matches = wanted.isEmpty ? names : names.filter { $0.contains(wanted) }
        let creatable = !wanted.isEmpty && !names.contains(wanted)
        let problem = creatable ? TagRules.problem(typed) : nil
        return VStack(alignment: .leading, spacing: 8) {
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 8) {
                    ForEach(matches, id: \.self) { chip($0) }
                    if creatable {
                        Button { create(wanted) } label: {
                            Label("Create \(wanted)", systemImage: "plus")
                                .font(.subheadline.weight(.semibold))
                                .padding(.horizontal, 14)
                                .frame(height: 36)
                                .foregroundStyle(Tokens.surface)
                                .background(Tokens.text, in: Capsule())
                        }
                        .buttonStyle(.plain)
                        .disabled(problem != nil || full)
                        .opacity(problem != nil || full ? 0.45 : 1)
                    }
                }
                .padding(.horizontal, 2)
            }
            if let problem {
                Label(problem, systemImage: "info.circle").font(.footnote.weight(.semibold))
            } else if full {
                Text("An entry can have at most \(TagRules.maxPerEntry) tags").font(.footnote.weight(.semibold))
            }
            HStack(spacing: 10) {
                Image(systemName: "magnifyingglass").font(.subheadline.weight(.semibold))
                TextField("Find or create a tag", text: $typed, prompt: Text("Find or create a tag").foregroundStyle(Tokens.faint))
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .submitLabel(.done)
                    .focused($focused)
                    .onSubmit {
                        if creatable, problem == nil { create(wanted) } else { close() }
                    }
                Button(action: close) {
                    Image(systemName: "xmark").font(.caption.weight(.bold)).frame(width: 28, height: 28)
                        .background(Tokens.surface, in: Circle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Close the search")
            }
            .padding(.leading, 14)
            .padding(.trailing, 8)
            .frame(height: 44)
            .background(Tokens.surface2, in: Capsule())
        }
        .foregroundStyle(Tokens.text)
    }

    private func chip(_ name: String) -> some View {
        let on = tags.contains(name)
        return Button {
            if on { tags.removeAll { $0 == name } } else if !full { tags.append(name) }
        } label: {
            HStack(spacing: 5) {
                if on { Image(systemName: "checkmark").font(.caption.weight(.bold)) }
                Text(name).font(.subheadline.weight(.semibold))
            }
            .padding(.horizontal, 14)
            .frame(height: 36)
            .foregroundStyle(on ? Tokens.surface : Tokens.text)
            .background(on ? Tokens.text : Tokens.surface2, in: Capsule())
        }
        .buttonStyle(.plain)
        .disabled(!on && full)
        .opacity(!on && full ? 0.45 : 1)
        .accessibilityAddTraits(on ? .isSelected : [])
        .sensoryFeedback(.selection, trigger: on)
    }

    private func create(_ name: String) {
        guard TagRules.isTag(name), !full else { return }
        if !tags.contains(name) { tags.append(name) }
        typed = ""
    }

    private func close() {
        typed = ""
        focused = false
        searching = false
    }
}
