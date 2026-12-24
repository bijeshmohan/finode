import SwiftUI

/// The row the keypad types into; none: the amount.
struct TypingRow: Equatable {
    let part: Part
    let id: UUID
}

/// What the Add screen is about (2026-12-24, the owner's choice, the quiet page, project files record-page-payee/): the
/// accounts, the category and the envelope, a plain row each, straight on the page; several of one part have an amount
/// each, typed on the page's keypad, and the last takes the rest. What the rows come to is Entry/Card.swift's.
struct EntryCardView: View {
    let card: EntryCard
    let laid: CardLayout
    let groups: [PickGroup]
    let envelopes: [PickOption]
    let books: Books
    let paint: KindPaint
    @Binding var typing: TypingRow?
    let pick: (Part, LaidRow) -> Void

    /// Many rows draw closer, so the page still fits with its keypad.
    private var dense: Bool { laid.count > 5 }
    private var height: CGFloat { dense ? 39 : 52 }

    private func money(_ amount: String) -> String { withCurrency(formatMoney(amount, books.grouping), books.currency) }

    var body: some View {
        let parts = partsShown(card.kind, laid)
        VStack(spacing: 0) {
            ForEach(parts) { part in
                if part != parts.first { Rectangle().fill(paint.ink.opacity(0.2)).frame(height: 1) }
                group(part)
            }
        }
    }

    private func group(_ part: Part) -> some View {
        let rows = laid.rows[part] ?? []
        let title = side(card.kind, part).title
        return VStack(alignment: .leading, spacing: 0) {
            ForEach(rows) { row in line(row, part, title: title, several: rows.count > 1, first: row.id == rows.first?.id) }
            if let over = laid.over(part) {
                Text("\(money(over)) over").font(.footnote.weight(.semibold)).foregroundStyle(paint.ink).padding(.bottom, 6)
            }
        }
        .accessibilityElement(children: .contain)
        .accessibilityLabel(title)
    }

    private func line(_ row: LaidRow, _ part: Part, title: String, several: Bool, first: Bool) -> some View {
        let name = part == .envelopes ? envelopes.first { $0.id == row.choice }?.label : optionOf(row.choice, groups)?.label
        // One row is the whole amount and says nothing of it, except where it covers only a part of the entry.
        let figure = several || (row.choice != nil && !row.value.isEmpty && formatMoney(row.value, .western) != formatMoney(card.total, .western))
        // Which way the money goes, where the account's name alone does not say it.
        let way = first && row.choice != nil && part != .envelopes && part != categoryPart(card.kind) && card.kind != .expense ? title : nil
        let quiet = holds(row, part)
        return HStack(spacing: 8) {
            Button { pick(part, row) } label: {
                HStack(spacing: 13) {
                    mark(row, part)
                    says(name ?? open(part, several: several), row, part, way: way, quiet: figure ? quiet : nil).lineLimit(1)
                    Spacer(minLength: 0)
                    if !figure, let quiet { quiet.lineLimit(1).fixedSize() }
                }
                .frame(minHeight: height)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("\(title): \(name ?? open(part, several: several))")
            if !figure {
                if row.choice != nil || settled(row, part) {
                    Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(paint.faint).accessibilityHidden(true)
                }
            } else if several && row.choice != nil {
                amount(row, part, name ?? title)
            } else {
                Text(money(row.value)).font(.figure(.body, weight: .bold)).foregroundStyle(paint.ink).fixedSize()
            }
        }
    }

    /// The name, with the way the money goes before it, and its few quiet words after it: what an envelope would hold where
    /// the row also has an amount, the day an account posts.
    private func says(_ name: String, _ row: LaidRow, _ part: Part, way: String?, quiet: Text?) -> Text {
        let chosen = row.choice != nil || settled(row, part)
        var text = Text(name).font(.body.weight(chosen ? .semibold : .medium)).foregroundStyle(chosen ? paint.ink : paint.muted)
        if let way { text = Text("\(Text(way).font(.body).foregroundStyle(paint.muted)) \(text)") }
        if let quiet { text = Text("\(text)  \(quiet)") }
        guard let day = row.postsOn else { return text }
        return Text("\(text)  \(Text("Posts \(shortDate(day, today: books.today))").font(.footnote).foregroundStyle(paint.muted))")
    }

    /// What an envelope would hold after the entry.
    private func holds(_ row: LaidRow, _ part: Part) -> Text? {
        guard part == .envelopes, let envelope = envelopes.first(where: { $0.id == row.choice }) else { return nil }
        let after = envelopeAfter(envelope.balance, row.value, back: laid.way == .into)
        return Text("\(money(after.amount)) \(after.short ? "short" : "left")")
            .font(.footnote.weight(after.short ? .bold : .regular)).foregroundStyle(after.short ? paint.ink : paint.muted)
    }

    /// Money coming in that no envelope was chosen for is in Unallocated: nothing is left to say.
    private func settled(_ row: LaidRow, _ part: Part) -> Bool { part == .envelopes && laid.way == .into }

    /// What a row still open says: what goes there, or that nobody has taken what is left.
    private func open(_ part: Part, several: Bool) -> String {
        if part == .envelopes { return laid.way == .into ? "Unallocated" : several ? "No envelope" : "Envelope" }
        if part == categoryPart(card.kind) { return several ? "No category" : "Category" }
        return card.kind == .transfer ? "\(side(card.kind, part).title) account" : "Account"
    }

    private func amount(_ row: LaidRow, _ part: Part, _ name: String) -> some View {
        let active = typing == TypingRow(part: part, id: row.id)
        return Button { typing = TypingRow(part: part, id: row.id) } label: {
            HStack(spacing: 6) {
                Text(row.value.isEmpty ? "Amount" : money(row.value))
                    .font(.figure(.body, weight: .bold))
                    .foregroundStyle(row.value.isEmpty ? paint.faint : paint.ink)
                    .padding(.vertical, 3)
                    .overlay(alignment: .bottom) { if active { Capsule().fill(paint.ink).frame(height: 2.5) } }
            }
            .fixedSize()
            .frame(minHeight: height)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel("Amount for \(name)")
        .accessibilityValue(row.value.isEmpty ? "None" : money(row.value))
        .accessibilityAddTraits(active ? .isSelected : [])
    }

    /// A category's own tile, else a plain sign: an account's type, the one envelope every envelope has.
    @ViewBuilder private func mark(_ row: LaidRow, _ part: Part) -> some View {
        let size: CGFloat = dense ? 26 : 30
        let option = optionOf(row.choice, groups)
        if part == categoryPart(card.kind), let icon = option?.icon {
            IconTile(name: icon, size: size, tint: option?.tint)
        } else {
            let category = part == categoryPart(card.kind)
            Image(systemName: part == .envelopes ? "envelope" : row.choice == nil ? (category ? "tag" : "wallet.bifold") : symbol(row.choice))
                .font(.system(size: size * 0.6, weight: .medium))
                .foregroundStyle(row.choice != nil || settled(row, part) ? paint.ink : paint.muted)
                .frame(width: size, height: size)
                .accessibilityHidden(true)
        }
    }

    private func symbol(_ id: String?) -> String {
        switch groupOf(id, groups) {
        case "Credit": "creditcard"
        case "Reserve": "chart.line.uptrend.xyaxis"
        case "Loan": "building.columns"
        case "People": "person"
        default: "banknote"
        }
    }
}
