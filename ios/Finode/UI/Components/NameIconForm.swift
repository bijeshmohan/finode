import SwiftUI

/// A name, a note unless `details` is nil, and one of finode's icons and a colour unless `iconFixed`: the form of a
/// category, which has no note (2026-12-24), and of an envelope, which has only that.
struct NameIconForm: View {
    let title: String
    let button: String
    let iconFixed: Bool
    let hasNote: Bool
    let tints: [String]?
    let startTint: String?
    let save: (String, String, String?, String?, Bool) async throws -> Void
    let done: () -> Void
    @State private var name: String
    @State private var details: String
    @State private var icon: String?
    @State private var tint: String?

    init(title: String, button: String, name: String, details: String?, icon: String?, tint: String?, iconFixed: Bool,
         tints: [String]?, save: @escaping (String, String, String?, String?, Bool) async throws -> Void,
         done: @escaping () -> Void) {
        self.title = title
        self.button = button
        self.iconFixed = iconFixed
        self.hasNote = details != nil
        self.tints = tints
        self.startTint = tint
        self.save = save
        self.done = done
        _name = State(initialValue: name)
        _details = State(initialValue: details ?? "")
        _icon = State(initialValue: icon)
        _tint = State(initialValue: tint)
    }

    var body: some View {
        ActionForm(title: title, button: button, check: {
            if name.trimmingCharacters(in: .whitespaces).isEmpty { return "Give it a name" }
            if icon == nil && !iconFixed { return "Choose an icon" }
            return nil
        }, save: {
            let trimmed = name.trimmingCharacters(in: .whitespaces)
            let note = details.trimmingCharacters(in: .whitespacesAndNewlines)
            try await save(trimmed, note, icon, tint, tint != startTint)
        }, done: done) {
            Section {
                TextField("Name", text: $name)
                if hasNote { TextField("Note", text: $details, axis: .vertical) }
            }
            if !iconFixed {
                // The colour (2026-12-13, the owner's choice): the chosen icon in each tint, after Automatic (its own).
                Section("Colour") {
                    let drawn = icon ?? "tag"
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 48), spacing: 10)], spacing: 10) {
                        ForEach([String?.none] + (tints ?? Tokens.tintNames).map { Optional($0) }, id: \.self) { each in
                            let on = each == tint
                            Button { tint = each } label: {
                                IconTile(name: drawn, size: 40, tint: each)
                                    .padding(3)
                                    .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous)
                                        .strokeBorder(on ? Tokens.text : .clear, lineWidth: 2))
                                    .overlay(alignment: .bottom) {
                                        if each == nil {
                                            Text("Auto").font(.caption2.weight(.semibold)).foregroundStyle(Tokens.muted)
                                                .padding(.horizontal, 4).background(Tokens.surface, in: Capsule())
                                                .offset(y: 6)
                                        }
                                    }
                            }
                            .buttonStyle(.plain)
                            .accessibilityLabel(each.map { $0.capitalized } ?? "Automatic")
                            .accessibilityAddTraits(on ? .isSelected : [])
                        }
                    }
                    .padding(.vertical, 6)
                }
                ForEach(IconBook.groups, id: \.name) { group in
                    Section(group.name) {
                        LazyVGrid(columns: [GridItem(.adaptive(minimum: 44), spacing: 8)], spacing: 8) {
                            ForEach(group.icons, id: \.self) { each in
                                let on = each == icon
                                Button { icon = each } label: {
                                    FinIcon(name: each, size: 20, color: on ? Tokens.bg : Tokens.text)
                                        .frame(width: 44, height: 44)
                                        .background(on ? Tokens.text : Tokens.surface,
                                                    in: RoundedRectangle(cornerRadius: on ? 22 : 12, style: .continuous))
                                }
                                .buttonStyle(.plain)
                                .accessibilityLabel(each)
                                .accessibilityAddTraits(on ? .isSelected : [])
                            }
                        }
                        .padding(.vertical, 4)
                    }
                }
            }
        }
    }
}
