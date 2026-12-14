import SwiftUI

/// Budgets' "N entries to categorise" (2026-12-13): entries saved without a category wait as Uncategorised until they
/// are filed here, one tap each.
struct CategoriseCard: View {
    let waiting: WaitingSummary
    let books: Books
    let open: () -> Void

    var body: some View {
        Button(action: open) {
            HStack(spacing: 14) {
                Image(systemName: "circle.dashed")
                    .font(.title3)
                    .foregroundStyle(Tokens.muted)
                    .frame(width: 40, height: 40)
                    .background(Tokens.surface2, in: Circle())
                VStack(alignment: .leading, spacing: 2) {
                    Text(waiting.count == 1 ? "1 entry to categorise" : "\(waiting.count) entries to categorise")
                        .font(.headline).foregroundStyle(Tokens.text)
                    Text(line).font(.footnote).foregroundStyle(Tokens.muted)
                }
                Spacer()
                Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(Tokens.faint)
            }
            .padding(14)
            .background(Tokens.surface, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }

    private var line: String {
        let parts = [waiting.spent, waiting.earned].filter { sign(of: $0) != .none }
            .map { withCurrency(formatMoney($0, books.grouping), books.currency) }
        return (parts.isEmpty ? "" : parts.joined(separator: " · ") + " · ") + "not in a category yet"
    }
}

/// One waiting entry at a time, newest first: its payee's usual categories first, then the rest of its kind by use.
/// A tap files it and moves on; "Skip for now" leaves it.
struct CategoriseSheet: View {
    let api: Api
    let books: Books
    let changed: () -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var load: Load<ToCategoriseView> = .loading
    @State private var attempt = 0
    @State private var skipped: Set<String> = []
    @State private var filing = false
    @State private var problem: String?

    var body: some View {
        NavigationStack {
            Group {
                switch load {
                case .loading: Placeholder(hero: false, rows: 3)
                case .failed(let message): LoadError(message: message) { attempt += 1 }
                case .loaded(let view): content(view)
                }
            }
            .navigationTitle("Categorise")
            .navigationBarTitleDisplayMode(.inline)
        }
        .presentationDetents([.medium, .large])
        .task(id: attempt) {
            do {
                load = .loaded(try await api.toCategorise())
            } catch {
                load = .failed(error.localizedDescription)
            }
        }
    }

    @ViewBuilder private func content(_ view: ToCategoriseView) -> some View {
        let left = view.entries.filter { !skipped.contains($0.id) }
        if let entry = left.first {
            let kind = entry.kind
            let byId = Dictionary(uniqueKeysWithValues: view.categories.map { ($0.id, $0) })
            let suggested = entry.suggested.compactMap { byId[$0] }
            let rest = view.categories.filter { $0.kind == kind && !entry.suggested.contains($0.id) }
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    EntryRowView(row: entry.row, books: books, bare: false)
                        .padding(.horizontal, 14)
                        .padding(.vertical, 6)
                        .background(Tokens.surface, in: RoundedRectangle(cornerRadius: 20, style: .continuous))
                    if let first = suggested.first {
                        Text("\(entry.row.title) usually goes to \(first.name)").font(.footnote).foregroundStyle(Tokens.muted)
                    }
                    FlowChips(chips: suggested, strong: true, file: { file(entry, $0) })
                    FlowChips(chips: rest, strong: false, file: { file(entry, $0) })
                    if let problem { Text(problem).font(.footnote).foregroundStyle(Tokens.danger) }
                    HStack {
                        Button("Skip for now") { skipped.insert(entry.id) }
                            .foregroundStyle(Tokens.muted)
                        Spacer()
                        let done = view.entries.count - left.count
                        Text("\(done + 1) of \(view.entries.count)").font(.footnote).foregroundStyle(Tokens.faint)
                    }
                }
                .padding(20)
            }
            .disabled(filing)
        } else {
            ContentUnavailableView("Everything has a category", systemImage: "checkmark.circle")
                .task {
                    try? await Task.sleep(for: .milliseconds(900))
                    dismiss()
                }
        }
    }

    private func file(_ entry: WaitingEntry, _ chip: CategoryChip) {
        filing = true
        problem = nil
        Task {
            do {
                _ = try await api.categorise(entry.id, categoryId: chip.id)
                Haptics.saved()
                if case .loaded(let view) = load {
                    load = .loaded(ToCategoriseView(summary: view.summary, entries: view.entries.filter { $0.id != entry.id },
                                                    categories: view.categories))
                }
                changed()
            } catch {
                Haptics.refused()
                problem = error.localizedDescription
            }
            filing = false
        }
    }
}

/// Category chips that wrap onto as many lines as they need.
private struct FlowChips: View {
    let chips: [CategoryChip]
    let strong: Bool
    let file: (CategoryChip) -> Void

    var body: some View {
        Wrap(spacing: 8) {
            ForEach(chips) { chip in
                Button { file(chip) } label: {
                    HStack(spacing: 8) {
                        IconTile(name: chip.icon, size: 26, tint: chip.tint)
                        Text(chip.name).font(.subheadline.weight(.medium)).foregroundStyle(Tokens.text)
                    }
                    .padding(.leading, 6)
                    .padding(.trailing, 12)
                    .padding(.vertical, 6)
                    .background(strong ? Tokens.surface : Tokens.surface2.opacity(0.6), in: Capsule())
                    .overlay { if strong { Capsule().stroke(Tokens.text.opacity(0.5), lineWidth: 1) } }
                }
                .buttonStyle(.plain)
            }
        }
    }
}

/// Lays its children out in rows, wrapping when a row is full.
struct Wrap: Layout {
    var spacing: CGFloat

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let width = proposal.width ?? .infinity
        var x: CGFloat = 0, y: CGFloat = 0, line: CGFloat = 0, widest: CGFloat = 0
        for view in subviews {
            let size = view.sizeThatFits(.unspecified)
            if x > 0 && x + size.width > width {
                y += line + spacing
                x = 0
                line = 0
            }
            x += size.width + spacing
            line = max(line, size.height)
            widest = max(widest, x - spacing)
        }
        return CGSize(width: proposal.width ?? widest, height: subviews.isEmpty ? 0 : y + line)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var x = bounds.minX, y = bounds.minY, line: CGFloat = 0
        for view in subviews {
            let size = view.sizeThatFits(.unspecified)
            if x > bounds.minX && x + size.width > bounds.maxX {
                y += line + spacing
                x = bounds.minX
                line = 0
            }
            view.place(at: CGPoint(x: x, y: y), proposal: ProposedViewSize(size))
            x += size.width + spacing
            line = max(line, size.height)
        }
    }
}
