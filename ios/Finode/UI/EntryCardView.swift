import SwiftUI

/// The row the keypad types into; none: the amount.
struct TypingRow: Equatable {
    let part: Part
    let id: UUID
}

/// The Add screen's card (2026-12-24, the owner's choice, project files record-page/): laid out like an entry's own
/// page (UI/SlipCard.swift). The accounts, the category and the envelope, a row each; several of one part have an amount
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
    let swap: () -> Void
    @ScaledMetric(relativeTo: .footnote) private var labelWidth: CGFloat = 70

    /// Many rows draw closer, so the page still fits with its keypad.
    private var dense: Bool { laid.count > 4 }
    private var height: CGFloat { dense ? 36 : 46 }

    private func money(_ amount: String) -> String { withCurrency(formatMoney(amount, books.grouping), books.currency) }

    var body: some View {
        let parts = partsShown(card.kind, laid)
        VStack(spacing: 0) {
            ForEach(parts) { part in
                if part != parts.first { Rectangle().fill(paint.ink.opacity(0.18)).frame(height: 1) }
                group(part)
                    .overlay(alignment: .bottomTrailing) {
                        if card.kind == .transfer, part == .from { swapButton.offset(x: -34, y: 17) }
                    }
                    .zIndex(part == .from ? 1 : 0)
            }
        }
        .padding(.horizontal, 14)
        .padding(.vertical, dense ? 2 : 4)
        .glassEffect(.regular.tint(paint.field), in: RoundedRectangle(cornerRadius: 24, style: .continuous))
    }

    private func group(_ part: Part) -> some View {
        let rows = laid.rows[part] ?? []
        let title = side(card.kind, part).title
        return HStack(alignment: .top, spacing: 0) {
            Text(title)
                .font(.footnote)
                .foregroundStyle(paint.muted)
                .frame(width: labelWidth, alignment: .leading)
                .frame(minHeight: height)
            VStack(alignment: .leading, spacing: 0) {
                ForEach(rows) { row in line(row, part, title: title, several: rows.count > 1) }
                if let over = laid.over(part) {
                    Text("\(money(over)) over").font(.footnote.weight(.semibold)).foregroundStyle(paint.ink).padding(.bottom, 6)
                }
            }
        }
        .accessibilityElement(children: .contain)
        .accessibilityLabel(title)
    }

    private func line(_ row: LaidRow, _ part: Part, title: String, several: Bool) -> some View {
        let name = part == .envelopes ? envelopes.first { $0.id == row.choice }?.label : optionOf(row.choice, groups)?.label
        // One row is the whole amount and says nothing of it, except where it covers only a part of the entry.
        let figure = several || (row.choice != nil && !row.value.isEmpty && formatMoney(row.value, .western) != formatMoney(card.total, .western))
        return HStack(spacing: 8) {
            Button { pick(part, row) } label: {
                HStack(spacing: 10) {
                    mark(row, part)
                    says(name ?? open(part, several: several), row, part)
                        .foregroundStyle(paint.ink)
                        .lineLimit(1)
                    Spacer(minLength: 0)
                }
                .frame(minHeight: height)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("\(title): \(name ?? open(part, several: several))")
            if !figure {
                Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(paint.muted)
            } else if several && row.choice != nil {
                amount(row, part, name ?? title)
            } else {
                Text(money(row.value)).font(.figure(.callout, weight: .semibold)).foregroundStyle(paint.ink).fixedSize()
            }
        }
    }

    /// The name, with its few quiet words after it: what an envelope would hold, the day an account posts.
    private func says(_ name: String, _ row: LaidRow, _ part: Part) -> Text {
        let text: Text = Text(name).font(.subheadline.weight(row.choice == nil ? .regular : .semibold))
            .foregroundStyle(row.choice == nil ? paint.muted : paint.ink)
        if part == .envelopes, let envelope = envelopes.first(where: { $0.id == row.choice }) {
            let after = envelopeAfter(envelope.balance, row.value, back: laid.way == .into)
            let quiet = Text("\(money(after.amount)) \(after.short ? "short" : "left")")
                .font(.caption.weight(after.short ? .bold : .regular)).foregroundStyle(after.short ? paint.ink : paint.muted)
            return Text("\(text)  \(quiet)")
        }
        guard let day = row.postsOn else { return text }
        return Text("\(text)  \(Text("Posts \(shortDate(day, today: books.today))").font(.caption).foregroundStyle(paint.muted))")
    }

    /// What a row still open says: that it can be left out, or what nobody has taken yet.
    private func open(_ part: Part, several: Bool) -> String {
        if part == .envelopes, laid.way == .into { return "Unallocated" }
        if part != .envelopes, part != categoryPart(card.kind) { return "Choose" }
        return several ? "None yet" : "Optional"
    }

    private func amount(_ row: LaidRow, _ part: Part, _ name: String) -> some View {
        let active = typing == TypingRow(part: part, id: row.id)
        return Button { typing = TypingRow(part: part, id: row.id) } label: {
            HStack(spacing: 6) {
                if row.rest && part != .envelopes { Text("the rest").font(.caption).foregroundStyle(paint.muted) }
                Text(row.value.isEmpty ? "Amount" : money(row.value))
                    .font(.figure(.callout, weight: .semibold))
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

    private var swapButton: some View {
        Button(action: swap) {
            Image(systemName: "arrow.up.arrow.down").font(.footnote.weight(.bold)).foregroundStyle(paint.ink).frame(width: 34, height: 34)
        }
        .buttonStyle(.plain)
        .glassEffect(.regular.tint(paint.field), in: .circle)
        .accessibilityLabel("Swap")
    }

    /// A category's own tile, an account type's sign, the one envelope every envelope has; dashed while nothing is chosen.
    @ViewBuilder private func mark(_ row: LaidRow, _ part: Part) -> some View {
        let size: CGFloat = dense ? 26 : 30
        let shape = RoundedRectangle(cornerRadius: size * 0.28, style: .continuous)
        let option = optionOf(row.choice, groups)
        if part == categoryPart(card.kind), let icon = option?.icon {
            IconTile(name: icon, size: size, tint: option?.tint)
        } else {
            let settled = row.choice != nil || part == .envelopes && laid.way == .into
            Image(systemName: part == .envelopes ? "envelope" : row.choice == nil ? (part == categoryPart(card.kind) ? "tag" : "plus") : symbol(row.choice))
                .font(.system(size: size * 0.45, weight: .semibold))
                .foregroundStyle(settled ? paint.ink : paint.muted)
                .frame(width: size, height: size)
                .background(settled ? paint.field : .clear, in: shape)
                .overlay { if !settled { shape.strokeBorder(paint.ink.opacity(0.55), style: StrokeStyle(lineWidth: 1.2, dash: [3, 3])) } }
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
