import SwiftUI

/// An amount typed on the phone's own number pad (2026-12-25, the owner's choice, in place of finode's keypad): digits and
/// one point, grouped as they are typed.
struct AmountField: View {
    @Binding var amount: String
    let books: Books
    let label: String
    /// How many decimals it can have, when it is not money (a percentage).
    var places: Int?
    /// What stands there while nothing is typed: "0", or what the row comes to.
    let placeholder: String
    /// Whether the placeholder is a figure that holds, and not a hint.
    var settled = false
    /// Before the digits, drawn but never kept.
    var prefix = ""

    var body: some View {
        TextField(label, text: Binding(get: { amount.isEmpty ? "" : prefix + typedFigure(amount, books.grouping) },
                                       set: { amount = typedInto(amount, $0, places: places ?? books.places) }),
                  prompt: Text(placeholder).foregroundStyle(settled ? Tokens.text : Tokens.faint))
            .keyboardType(amountPad(places ?? books.places))
            .foregroundStyle(Tokens.text)
            .accessibilityLabel(label)
    }
}

/// A row of the record form: its label quiet at the left, as on the entry's own page, then what it says.
struct FormLine<Content: View>: View {
    /// Said on a part's first row.
    let label: String?
    /// Several in one part stand closer together.
    var several = false
    @ViewBuilder let content: Content
    /// The labels' column grows with the phone's text.
    @ScaledMetric(relativeTo: .subheadline) private var column: CGFloat = 76

    var body: some View {
        HStack(spacing: 8) {
            Text(label ?? "").font(.subheadline).foregroundStyle(Tokens.muted).lineLimit(1)
                .frame(width: column, alignment: .leading)
                .accessibilityHidden(true)
            content
        }
        .frame(minHeight: several ? 42 : 50)
    }
}

/// The contacts an entry is shared with, as the form's With part, right before what it was for, since that is said of one's
/// own share only (the owner's choice, 2026-12-25): "Just me" (`none`) until some are chosen, then each with their share
/// once the server has worked it out and one's own (`mine`), or `note`, what is still asked for.
struct WithContacts {
    var contacts: [(name: String, share: String?)] = []
    var note: String?
    var mine: String?
    var none = false
    let open: () -> Void
}

/// What the record page is about (2026-12-25, the owner's choice, the plain form, project files record-page-slip/): the
/// accounts, who shares it, the category and the envelope, labelled rows of the system's list; several of one part have an
/// amount each, typed on the phone's number pad, and the last takes the rest. What the rows come to is Entry/Card.swift's.
struct FormRows: View {
    let card: EntryCard
    let laid: CardLayout
    let groups: [PickGroup]
    let envelopes: [PickOption]
    let books: Books
    let shared: WithContacts?
    /// The parts drawn here; nil: all the form has. Money with a contact has its envelopes in a card of their own.
    let only: [Part]?
    let writing: FocusState<String?>.Binding
    let amount: (Part, UUID) -> Binding<String>
    let pick: (Part, LaidRow) -> Void

    private func money(_ amount: String) -> String { withCurrency(formatMoney(amount, books.grouping), books.currency) }

    var body: some View {
        let parts = partsShown(card.kind, laid).filter { only?.contains($0) ?? true }
        ForEach(parts) { part in
            group(part, last: part == parts.last)
            // The contacts stand after the accounts: an expense or an income has one part of those.
            if part == parts.first, let shared { with(shared) }
        }
    }

    @ViewBuilder private func group(_ part: Part, last: Bool) -> some View {
        let rows = laid.rows[part] ?? []
        let title = side(card.kind, part).title
        let over = laid.over(part)
        let scaled = laid.typesFor[part] != nil && part == partsShown(card.kind, laid).first { laid.scaled.contains($0) }
        ForEach(rows) { row in
            line(row, part, title: title, several: rows.count > 1, first: row.id == rows.first?.id)
                .formRow(starts: row.id == rows.first?.id, ends: row.id == rows.last?.id && over == nil && !scaled)
        }
        if scaled { said("Scaled to your \(money(laid.whole[part] ?? "")) share", Tokens.muted, ends: over == nil) }
        if let over {
            Text("\(money(over)) over").font(.footnote.weight(.semibold)).foregroundStyle(Tokens.danger)
                .frame(maxWidth: .infinity, minHeight: 30, alignment: .trailing)
                .formRow(starts: false, ends: true)
        }
    }

    @ViewBuilder private func with(_ shared: WithContacts) -> some View {
        let several = shared.contacts.count + (shared.note == nil ? 0 : 1) > 1
        if shared.none {
            Button(action: shared.open) {
                FormLine(label: "With") {
                    Text("Just me").foregroundStyle(Tokens.faint)
                    Spacer(minLength: 4)
                    chevron
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityElement(children: .ignore)
            .accessibilityAddTraits(.isButton)
            .accessibilityLabel("With: just me")
            .formRow(ends: true)
        }
        ForEach(Array(shared.contacts.enumerated()), id: \.offset) { i, contact in
            Button(action: shared.open) {
                FormLine(label: i == 0 ? "With" : nil, several: several) {
                    Text(contact.name).font(.body.weight(.semibold)).foregroundStyle(Tokens.text).lineLimit(1)
                    Spacer(minLength: 4)
                    if let share = contact.share { Text(money(share)).font(.figure(.body, weight: .semibold)).foregroundStyle(Tokens.text) }
                    if !several { chevron }
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityElement(children: .ignore)
            .accessibilityAddTraits(.isButton)
            .accessibilityLabel("With \(contact.name)" + (contact.share.map { ", \(money($0))" } ?? ""))
            .formRow(starts: i == 0, ends: i == shared.contacts.count - 1 && shared.note == nil && shared.mine == nil)
        }
        if let note = shared.note {
            Button(action: shared.open) {
                FormLine(label: shared.contacts.isEmpty ? "With" : nil, several: several) {
                    Text(note).font(.subheadline).foregroundStyle(Tokens.muted)
                    Spacer(minLength: 4)
                    if !several { chevron }
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .formRow(starts: shared.contacts.isEmpty, ends: shared.mine == nil)
        }
        if let mine = shared.mine { said("Your share \(money(mine))", Tokens.text, ends: true) }
    }

    /// What a part says of its rows, under them.
    private func said(_ words: String, _ color: Color, ends: Bool) -> some View {
        FormLine(label: nil, several: true) { Text(words).font(.footnote).foregroundStyle(color).padding(.bottom, 6) }
            .formRow(starts: false, ends: ends)
    }

    private var chevron: some View {
        Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(Tokens.faint).accessibilityHidden(true)
    }

    private func line(_ row: LaidRow, _ part: Part, title: String, several: Bool, first: Bool) -> some View {
        let name = (part == .envelopes ? envelopes.first { $0.id == row.choice }?.label : optionOf(row.choice, groups)?.label)
            ?? open(part, several: several)
        // Money coming in that no envelope was chosen for is in Unallocated: nothing is left to say.
        let settled = row.choice != nil || (part == .envelopes && laid.way == .into)
        // One row is the whole amount and says nothing of it, except where it covers only a part of the entry.
        let partly = row.choice != nil && !row.value.isEmpty && formatMoney(row.value, .western) != formatMoney(card.total, .western)
        let holds = self.holds(row, part)
        return HStack(spacing: 8) {
            Button { pick(part, row) } label: {
                FormLine(label: first ? title : nil, several: several) {
                    if settled { mark(row, part) }
                    let words = Text(name)
                        .font(settled ? .body.weight(.semibold) : .body)
                        .foregroundStyle(settled ? Tokens.text : Tokens.faint)
                        .lineLimit(1)
                    if let holds {
                        let left = Text(holds.text).font(.footnote).foregroundStyle(holds.short ? Tokens.negative : Tokens.muted).fixedSize()
                        // Under the name where the two don't fit beside the amount: the name is never cut for it.
                        ViewThatFits(in: .horizontal) {
                            HStack(spacing: 8) { words; left }
                            VStack(alignment: .leading, spacing: 0) { words; left }
                        }
                    } else {
                        words
                    }
                    if holds == nil, let day = row.postsOn {
                        Text("Posts \(shortDate(day, today: books.today))").font(.footnote).foregroundStyle(Tokens.muted).fixedSize()
                    }
                    Spacer(minLength: 0)
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityElement(children: .ignore)
            .accessibilityAddTraits(.isButton)
            .accessibilityLabel("\(title): \(name)" + (holds.map { ", \($0.text)" } ?? ""))
            if several && row.choice != nil {
                let symbol = withCurrency("", books.currency)
                AmountField(amount: amount(part, row.id), books: books, label: "Amount for \(name)",
                            placeholder: row.value.isEmpty ? "Amount" : money(row.value),
                            settled: !row.value.isEmpty && writing.wrappedValue != row.id.uuidString,
                            prefix: symbol.hasPrefix(" ") ? "" : symbol)
                    .font(.figure(.body, weight: .semibold))
                    .multilineTextAlignment(.trailing)
                    .focused(writing, equals: row.id.uuidString)
                    .fixedSize()
                    .frame(minHeight: 42)
            } else if (several || partly) && !row.value.isEmpty {
                Text(money(row.value)).font(.figure(.body, weight: .semibold)).foregroundStyle(settled ? Tokens.text : Tokens.faint).fixedSize()
            } else if !several {
                chevron
            }
        }
    }

    /// What an envelope would hold after the entry.
    private func holds(_ row: LaidRow, _ part: Part) -> (text: String, short: Bool)? {
        guard part == .envelopes, let envelope = envelopes.first(where: { $0.id == row.choice }) else { return nil }
        let after = envelopeAfter(envelope.balance, row.value, back: laid.way == .into)
        return ("\(money(after.amount)) \(after.short ? "short" : "left")", after.short)
    }

    /// What a row still open says: that something goes there, or that nobody has taken what is left.
    private func open(_ part: Part, several: Bool) -> String {
        if part == .envelopes { return laid.way == .into ? "Unallocated" : several ? "No envelope" : "Optional" }
        if part == categoryPart(card.kind) { return several ? "No category" : "Optional" }
        return "Account"
    }

    /// A category's own tile, else a plain sign: an account's type in the budget's blue or the rest's grey, the one
    /// envelope every envelope has.
    @ViewBuilder private func mark(_ row: LaidRow, _ part: Part) -> some View {
        let group = groupOf(row.choice, groups)
        if part == categoryPart(card.kind), let option = optionOf(row.choice, groups), let icon = option.icon {
            IconTile(name: icon, size: 28, tint: option.tint)
        } else {
            Image(systemName: part == .envelopes ? "envelope" : symbol(group))
                .font(.system(size: 17, weight: .medium))
                .foregroundStyle(part == .envelopes || group == "Contacts" ? Tokens.muted : BudgetColour.of(budgetGroups.contains(group ?? "")))
                .frame(width: 26, height: 28)
                .accessibilityHidden(true)
        }
    }

    private func symbol(_ group: String?) -> String {
        group == "Contacts" ? "person" : TypeSymbol.name(ofType: group ?? "")
    }
}

extension View {
    /// A row of the form's list: the rows of one part stand together, with the system's line only where a part `starts`
    /// and the one before it `ends` (either side can hide it).
    func formRow(starts: Bool = true, ends: Bool) -> some View {
        listRowInsets(EdgeInsets(top: 0, leading: 16, bottom: 0, trailing: 16))
            .listRowBackground(Tokens.surface)
            .listRowSeparator(ends ? .automatic : .hidden, edges: .bottom)
            .listRowSeparator(starts ? .automatic : .hidden, edges: .top)
            .alignmentGuide(.listRowSeparatorLeading) { _ in 0 }
    }
}
