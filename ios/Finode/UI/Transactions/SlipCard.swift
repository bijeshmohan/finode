import SwiftUI

/// Everything about one entry, in the cards of related rows that it is recorded in (the owner's choice, 2027-01-02): its
/// kind's mark, the payee over the day and the figure on one line, with who shares it; the accounts and the category; the
/// envelope; the note; the tags; a related entry (Entry/Slip.swift). Category and Envelope open their split sheet when tapped.
struct SlipCard: View {
    let details: TransactionDetails
    let books: Books
    let split: (SplitWhat) -> Void
    @ScaledMetric(relativeTo: .footnote) private var labelWidth: CGFloat = 68
    /// A line of a list's text; the system's list leaves 15 points above and below it.
    @ScaledMetric(relativeTo: .body) private var listLine: CGFloat = 22
    /// A line of tags: a chip is about 24 points tall, so two lines of them stand 8 apart.
    @ScaledMetric(relativeTo: .footnote) private var tagLine: CGFloat = 32
    @Environment(\.dynamicTypeSize) private var typeSize

    private func money(_ amount: String) -> String { withCurrency(formatMoney(amount, books.grouping), books.currency) }

    var body: some View {
        let d = details
        let groups = slipGroups(d, today: books.today, money: money)
        let note = d.comment.flatMap { $0.isEmpty ? nil : $0 }
        let fit = SlipFit(items: groups.reduce(0) { $0 + $1.items.count } + (d.tags.isEmpty ? 0 : 1),
                          words: note == nil ? 0 : 1)
        let height = self.height(fit)
        func at(_ place: SlipPlace) -> [SlipGroup] { groups.filter { $0.place == place } }
        return VStack(spacing: fit == .list ? 12 : 8) {
            card {
                head.padding(.vertical, 14)
                ForEach(at(.top)) { group in
                    line
                    rows(group, fit)
                }
            }
            card(at(.accounts), fit)
            card(at(.envelope), fit)
            if let note { card { words(note, fit) } }
            if !d.tags.isEmpty {
                card { fact("Tags", height: height) { tags(height) } }
            }
            card(at(.related), fit)
        }
    }

    private func card<Content: View>(@ViewBuilder _ content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 0, content: content)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 16)
            .background(Tokens.surface, in: RoundedRectangle(cornerRadius: 26, style: .continuous))
    }

    /// A card of related rows; nothing at all without any.
    @ViewBuilder private func card(_ groups: [SlipGroup], _ fit: SlipFit) -> some View {
        if !groups.isEmpty {
            card {
                ForEach(groups) { group in
                    if group != groups.first { line }
                    rows(group, fit)
                }
            }
        }
    }

    private var line: some View { Rectangle().fill(Tokens.border).frame(height: 1) }

    private func rows(_ group: SlipGroup, _ fit: SlipFit) -> some View {
        fact(group.label, height: height(fit)) {
            VStack(alignment: .leading, spacing: 0) {
                ForEach(Array(group.items.enumerated()), id: \.offset) { _, item in
                    row(item, fit)
                }
                if group.label == "Category", let c = details.categories, !c.editable, let reason = c.reason {
                    Text(reason).font(.footnote).foregroundStyle(Tokens.muted).padding(.bottom, 8)
                }
            }
        }
    }

    private func tags(_ height: CGFloat) -> some View {
        let blue = Tokens.tints["blue"]
        return Wrapped(spacing: 6) {
            ForEach(details.tags, id: \.self) { tag in
                NavigationLink(value: Page.tag(tag)) {
                    Text(tag)
                        .font(.footnote.weight(.medium))
                        .foregroundStyle(blue?.1 ?? Tokens.text)
                        .padding(.horizontal, 10)
                        .padding(.vertical, 4)
                        .background(blue?.0 ?? Tokens.surface2, in: Capsule())
                        // Taller than the chip: a tap between two lines of tags still finds one.
                        .frame(minHeight: tagLine)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
        }
        .padding(.vertical, max(0, (height - tagLine) / 2))
    }

    /// The payee stays on one line and ends in "…" when it is long (the owner's choice, 2026-12-26: one line, and only what
    /// iOS has; it has no rolling text). The figure is never cut: it takes its room first. At the accessibility text sizes
    /// it goes under the payee, as Apple asks of a line that gets crowded.
    private var head: some View {
        let row = details.row
        let kind = Kind(rawValue: row.kind) ?? .transfer
        let day = dateChip(row.date, today: books.today)
        let stacked = typeSize.isAccessibilitySize
        let layout = stacked ? AnyLayout(VStackLayout(alignment: .leading, spacing: 6)) : AnyLayout(HStackLayout(spacing: 12))
        return layout {
            HStack(spacing: 12) {
                KindDot(kind: kind, size: 44)
                VStack(alignment: .leading, spacing: 2) {
                    Text(row.title)
                        .font(.title3.weight(.semibold))
                        .foregroundStyle(Tokens.text)
                        .lineLimit(1)
                        .accessibilityAddTraits(.isHeader)
                    Text(day)
                        .font(.footnote)
                        .foregroundStyle(Tokens.muted)
                        .lineLimit(1)
                        .accessibilityLabel("\(kind.label), \(day)")
                }
                .frame(minWidth: 64, maxWidth: .infinity, alignment: .leading)
            }
            VStack(alignment: stacked ? .leading : .trailing, spacing: 0) {
                HeroFigure(text: signedMoney(row.amount, books.grouping, books.currency, sign(ofKind: row.kind)),
                           color: kind == .income ? Tokens.positive : Tokens.text, size: 28)
                if let shared = details.sharedWith {
                    Text("Your share \(money(shared.yourShare))").font(.footnote).foregroundStyle(Tokens.muted).lineLimit(1)
                }
            }
            .layoutPriority(1)
        }
    }

    /// A group: its label in the quiet column, its rows beside it.
    private func fact<Content: View>(_ label: String, height: CGFloat, @ViewBuilder _ content: () -> Content) -> some View {
        HStack(alignment: .top, spacing: 0) {
            Text(label)
                .font(.footnote)
                .foregroundStyle(Tokens.muted)
                .frame(width: labelWidth, alignment: .leading)
                .frame(minHeight: height)
            content().frame(maxWidth: .infinity, alignment: .leading)
        }
        .accessibilityElement(children: .contain)
        .accessibilityLabel(label)
    }

    private func height(_ fit: SlipFit) -> CGFloat {
        switch fit {
        case .list: listLine + 30
        case .closer: 44
        case .closest: 34
        }
    }

    /// The note is its card: no label, plain text as tall as it is.
    private func words(_ text: String, _ fit: SlipFit) -> some View {
        Text(text)
            .font(fit == .list ? .body : .subheadline)
            .foregroundStyle(Tokens.text)
            .padding(.vertical, fit == .list ? 15 : 6)
            .frame(minHeight: height(fit))
            .textSelection(.enabled)
    }

    @ViewBuilder private func row(_ item: SlipItem, _ fit: SlipFit) -> some View {
        switch item.goal {
        case .account(let id): NavigationLink(value: Page.account(id)) { inside(item, fit) }.buttonStyle(.plain)
        case .contact(let id): NavigationLink(value: Page.contact(id)) { inside(item, fit) }.buttonStyle(.plain)
        case .entry(let id): NavigationLink(value: Page.entry(id)) { inside(item, fit) }.buttonStyle(.plain)
        case .split(let what): Button { split(what) } label: { inside(item, fit) }.buttonStyle(.plain)
        case nil: inside(item, fit)
        }
    }

    private func inside(_ item: SlipItem, _ fit: SlipFit) -> some View {
        HStack(spacing: 10) {
            SlipMarkView(mark: item.mark, size: fit == .closest ? 26 : 30)
            if item.missing, item.goal != nil {
                Text("Choose")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Tokens.text)
                    .padding(.horizontal, 12)
                    .padding(.vertical, 5)
                    .background(Tokens.surface2, in: Capsule())
                    .fixedSize()
                    .accessibilityLabel(item.name)
            } else {
                name(item, weight: fit == .list ? .regular : .medium).font(fit == .list ? .body : .subheadline)
            }
            Spacer(minLength: 0)
            if let amount = item.amount {
                Text(signedMoney(amount, books.grouping, books.currency, item.sign))
                    .font(.figure(fit == .list ? .callout : .subheadline))
                    .foregroundStyle(item.sign == .incoming ? Tokens.positive : Tokens.text)
                    .lineLimit(1)
                    .fixedSize()
            }
        }
        .frame(minHeight: height(fit))
        .contentShape(Rectangle())
    }

    /// The name with its few quiet words after it, wrapping as one line of text.
    private func name(_ item: SlipItem, weight: Font.Weight) -> Text {
        let name: Text = Text(item.name).fontWeight(item.missing ? .regular : weight).foregroundStyle(item.missing ? Tokens.muted : Tokens.text)
        guard let sub = item.sub else { return name }
        return Text("\(name)  \(Text(sub).font(.footnote).foregroundStyle(Tokens.muted))")
    }
}

private struct SlipMarkView: View {
    let mark: SlipMark
    let size: CGFloat

    var body: some View {
        switch mark {
        case .tile(let icon, let tint):
            IconTile(name: icon, size: size, tint: tint)
        case .account(let icon, let inBudget):
            FinIcon(name: icon, size: 22, color: Tokens.tints[inBudget ? "blue" : "slate"]?.1 ?? Tokens.muted)
                .frame(width: size, height: size)
        case .envelope:
            symbol("envelope").background(Tokens.tints["slate"]?.0 ?? Tokens.surface2, in: shape)
        case .missing(let envelope):
            // The mark of the tab it is chosen from: Envelopes' or Categories'.
            symbol(envelope ? "envelope" : "tag").overlay(shape.strokeBorder(Tokens.faint, style: StrokeStyle(lineWidth: 1, dash: [3, 3])))
        }
    }

    private var shape: RoundedRectangle { RoundedRectangle(cornerRadius: size * 0.26, style: .continuous) }

    private func symbol(_ name: String) -> some View {
        Image(systemName: name)
            .font(.system(size: size * 0.43))
            .foregroundStyle(Tokens.tints["slate"]?.1 ?? Tokens.muted)
            .frame(width: size, height: size)
            .accessibilityHidden(true)
    }
}

/// Views one after another, going to a new line when the next does not fit (an entry's tags).
private struct Wrapped: Layout {
    let spacing: CGFloat

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let width = proposal.width ?? .infinity
        let places = arrange(subviews, width)
        let widest = zip(places, subviews).map { $0.x + $1.sizeThatFits(.unspecified).width }.max() ?? 0
        let lowest = zip(places, subviews).map { $0.y + $1.sizeThatFits(.unspecified).height }.max() ?? 0
        return CGSize(width: min(widest, width), height: lowest)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (place, view) in zip(arrange(subviews, bounds.width), subviews) {
            view.place(at: CGPoint(x: bounds.minX + place.x, y: bounds.minY + place.y), proposal: .unspecified)
        }
    }

    private func arrange(_ subviews: Subviews, _ width: CGFloat) -> [CGPoint] {
        var x: CGFloat = 0, y: CGFloat = 0, line: CGFloat = 0
        return subviews.map { view in
            let size = view.sizeThatFits(.unspecified)
            if x > 0, x + size.width > width {
                x = 0
                y += line
                line = 0
            }
            defer {
                x += size.width + spacing
                line = max(line, size.height)
            }
            return CGPoint(x: x, y: y)
        }
    }
}
