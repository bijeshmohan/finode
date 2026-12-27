import SwiftUI

/// What one row can be, a page of the record form's own sheet (2026-12-25, no sheet over a sheet): accounts by type with their balances, categories with their icons, or envelopes with
/// what each holds. The search box also makes a new one of the name typed. Where a part may hold several, Select (top
/// right, where Photos and Mail put it) ticks more than one (2026-12-15).
struct PickerPage: View {
    var title = "Choose"
    let groups: [PickGroup]
    let books: Books
    /// Envelopes: each row says what it holds, "₹6,000 left" or "₹120 short".
    var holds = false
    /// What can be made from here ("account", "expense" or "income" for a category, "envelope"), handed to `onNew` with
    /// the name typed so far.
    var makes: String? = nil
    /// Chosen elsewhere on the entry: not offered again.
    var taken: Set<String> = []
    var onNew: (String) -> Void = { _ in }
    /// Offer Select: the ones ticked, in the list's order.
    var onMany: (([String]) -> Void)? = nil
    /// While choosing several: what is ticked so far.
    @State var ticked: [String]? = nil
    let onPick: (String) -> Void
    @State private var typed = ""

    private var noun: String { makes == "account" ? "account" : makes == "envelope" ? "envelope" : "category" }

    private var wanted: String { typed.trimmingCharacters(in: .whitespaces) }

    private var shown: [PickGroup] {
        groups.compactMap { group in
            let options = group.options.filter { option in
                (ticked != nil || !taken.contains(option.id)) && (wanted.isEmpty || option.label.localizedStandardContains(wanted))
            }
            return options.isEmpty ? nil : PickGroup(title: group.title, options: options)
        }
    }

    var body: some View {
        List {
            if groups.allSatisfy(\.options.isEmpty) && makes == nil && wanted.isEmpty {
                Text("Nothing to choose yet: add one in finode first.").foregroundStyle(Tokens.muted)
            }
            ForEach(shown, id: \.title) { group in
                // One list needs no heading: the sheet's title says it.
                if groups.count > 1 {
                    Section(group.title == "Expenses" ? "Expense categories" : group.title == "Income" ? "Income categories" : group.title) { rows(group) }
                } else {
                    Section { rows(group) }
                }
            }
            if makes != nil && ticked == nil {
                let name = typed.trimmingCharacters(in: .whitespaces)
                Button(name.isEmpty ? "New \(noun)" : "New \(noun) “\(name)”", systemImage: "plus") { onNew(name) }
            }
        }
        .overlay {
            // Nothing of that name, and nothing to make of it: the system's own words for it.
            if shown.isEmpty, !wanted.isEmpty, makes == nil || ticked != nil { ContentUnavailableView.search(text: wanted) }
        }
        .searchable(text: $typed, placement: .navigationBarDrawer(displayMode: .always), prompt: makes == nil ? "Search" : "Search or add new")
        .navigationTitle(ticked.map { "\($0.count) selected" } ?? title)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            if onMany != nil {
                ToolbarItem(placement: .topBarTrailing) {
                    if let ticked {
                        Button("Done") { done(ticked) }.buttonStyle(.inkProminent)
                    } else {
                        Button("Select") { withAnimation(.snappy) { ticked = [] } }
                    }
                }
            }
        }
    }

    private func rows(_ group: PickGroup) -> some View {
        ForEach(group.options) { option in
            Button { tap(option.id) } label: {
                HStack(spacing: 12) {
                    if let ticked {
                        let on = ticked.contains(option.id)
                        Image(systemName: on ? "checkmark.circle.fill" : "circle")
                            .font(.title3)
                            .foregroundStyle(on ? Color.accentColor : Tokens.faint)
                            .contentTransition(.symbolEffect(.replace))
                    }
                    if holds {
                        Image(systemName: "envelope").font(.footnote.weight(.semibold)).foregroundStyle(Tokens.tints["slate"]?.1 ?? Tokens.muted)
                            .frame(width: 30, height: 30)
                            .background(Tokens.tints["slate"]?.0 ?? Tokens.surface2, in: RoundedRectangle(cornerRadius: 8, style: .continuous))
                            .accessibilityHidden(true)
                    } else if option.balance == nil, let icon = option.icon {
                        IconTile(name: icon, size: 30, tint: option.tint)
                    } else if let icon = option.icon {
                        TypeSymbol(icon: icon, inBudget: budgetGroups.contains(group.title)).frame(width: 26)
                    }
                    Text(option.label).foregroundStyle(Tokens.text)
                    Spacer()
                    if let balance = option.balance { figure(balance) }
                }
            }
            .accessibilityAddTraits(ticked?.contains(option.id) == true ? .isSelected : [])
        }
    }

    @ViewBuilder private func figure(_ balance: String) -> some View {
        if holds {
            let now = envelopeAfter(balance, "0")
            Text("\(withCurrency(formatMoney(now.amount, books.grouping), books.currency)) \(now.short ? "short" : "left")")
                .font(.figure(.subheadline)).foregroundStyle(now.short ? Tokens.negative : Tokens.muted)
        } else {
            Text(formatMoney(balance, books.grouping)).font(.figure(.subheadline)).foregroundStyle(Tokens.muted)
        }
    }

    private func tap(_ id: String) {
        guard var now = ticked else { return onPick(id) }
        if let at = now.firstIndex(of: id) { now.remove(at: at) } else { now.append(id) }
        withAnimation(.snappy(duration: 0.2)) { ticked = now }
    }

    private func done(_ chosen: [String]) {
        onMany?(groups.flatMap { $0.options.map(\.id) }.filter { chosen.contains($0) })
    }
}

/// The same choices in a sheet of their own, for a form's single field.
struct PickerSheet: View {
    let groups: [PickGroup]
    let books: Books
    let onPick: (String) -> Void

    var body: some View {
        NavigationStack { PickerPage(groups: groups, books: books, onPick: onPick) }
            .presentationDetents([.medium, .large])
    }
}
