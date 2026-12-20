import SwiftUI

/// Home's tiles under the hero (the owner's choice, 2026-12-13: the blend of directions A and B): Next 7 days, Where it
/// went with the categories worth a look and one comparison with last month, and net worth as one slim row. Each is a
/// group of rows on one rounded card, as Budgets draws its categories. Every figure is the server's.
struct HomeTiles: View {
    let view: HomeView
    let books: Books
    let open: (Page) -> Void

    var body: some View {
        if let soon = view.soon, !soon.rows.isEmpty {
            gap
            head("Next 7 days", link: "Coming up") { open(.todo) }
            ForEach(soon.rows) { r in
                Button {
                    if r.bill, let id = r.accountId { open(.account(id)) }
                } label: {
                    ListRow(icon: r.icon, title: r.title, line: detail(r),
                            figure: signedMoney(r.amount, books.grouping, books.currency, sign(ofKind: r.kind)),
                            figureColor: r.kind == "income" ? Tokens.positive : Tokens.text, tint: r.tint)
                }
                .buttonStyle(.plain)
                .cardRow(first: false, last: sign(of: soon.goingOut) == .none && r.id == soon.rows.last?.id)
            }
            if sign(of: soon.goingOut) != .none {
                foot(icon: "check", tint: nil,
                     text: Text("Your bank and cash will still hold \(Text(money(soon.cashAfter)).fontWeight(.semibold).foregroundStyle(Tokens.text))"))
            }
        }
        if let shares = view.where, !shares.isEmpty {
            gap
            head("Where it went")
            VStack(alignment: .leading, spacing: 12) {
                SplitBar(shares: shares)
                Wrap(spacing: 8) {
                    ForEach(shares) { s in
                        HStack(spacing: 6) {
                            RoundedRectangle(cornerRadius: 3).fill(ink(s.tint, s.icon)).frame(width: 9, height: 9)
                            Text(s.name).foregroundStyle(Tokens.text)
                            Text(money(s.amount)).foregroundStyle(Tokens.muted).monospacedDigit()
                        }
                        .font(.footnote)
                        .padding(.trailing, 6)
                    }
                }
            }
            .padding(.vertical, 6)
            .cardRow(first: false, last: (view.watch ?? []).isEmpty && view.insight == nil)
            ForEach(view.watch ?? []) { w in
                let over = sign(of: w.left) == .outgoing
                Button { open(.envelope(w.envelopeId)) } label: {
                    ListRow(icon: w.icon, title: w.name, line: "\(money(w.spent)) of \(money(w.of))",
                            figure: "\(money(w.left)) \(over ? "over" : "left")",
                            figureColor: over ? Tokens.negative : Tokens.text, tint: w.tint)
                }
                .buttonStyle(.plain)
                .cardRow(first: false, last: view.insight == nil && w.id == view.watch?.last?.id)
            }
            if let i = view.insight {
                foot(icon: i.icon, tint: i.tint,
                     text: Text("\(i.name) is \(Text("\(money(i.difference)) \(i.less ? "less" : "more")").fontWeight(.semibold).foregroundStyle(Tokens.text)) than by this day in \(i.lastMonthName)"))
            }
        }
        if let worth = view.worth {
            gap
            let change = sign(of: worth.change)
            ListRow(icon: "landmark", title: "Net worth",
                    line: change == .none ? "With Reserve and Loan"
                        : "\(signedMoney(worth.change, books.grouping, books.currency, change)) this month",
                    figure: signedMoney(worth.total, books.grouping, books.currency,
                                        sign(of: worth.total) == .outgoing ? .outgoing : .none),
                    tint: "slate")
            .cardRow(first: true, last: true)
        }
    }

    /// Room between two cards.
    private var gap: some View {
        Color.clear.frame(height: 4).pageBlock()
    }

    private func head(_ title: String, link: String? = nil, action: @escaping () -> Void = {}) -> some View {
        HStack(alignment: .firstTextBaseline) {
            Text(title).font(.subheadline.weight(.medium)).foregroundStyle(Tokens.muted)
            Spacer()
            if let link {
                Button(link, action: action).font(.subheadline.weight(.medium))
            }
        }
        .padding(.top, 8)
        .cardRow(first: true, last: false)
    }

    private func foot(icon: String, tint: String?, text: Text) -> some View {
        HStack(spacing: 10) {
            FinIcon(name: icon, size: 18, color: tint == nil && icon == "check" ? Tokens.muted : ink(tint, icon))
            text.font(.footnote).foregroundStyle(Tokens.muted)
        }
        .padding(.vertical, 10)
        .cardRow(first: false, last: true)
    }

    private func detail(_ r: HomeSoonRow) -> String {
        let day = friendlyDate(r.date, today: books.today)
        if r.bill { return r.date < books.today ? "Was due \(day)" : "Due \(day)" }
        let line = r.line.map { $0.joint + $0.text }.joined()
        return line.isEmpty ? day : "\(day) · \(line)"
    }

    private func money(_ value: String) -> String { signedMoney(value, books.grouping, books.currency, .none) }

    private func ink(_ tint: String?, _ icon: String) -> Color {
        Tokens.tints[tint ?? IconBook.tint(icon)]?.1 ?? Tokens.muted
    }
}

/// Where it went as one bar: each category's piece as wide as its share, in its tint's deep shade.
private struct SplitBar: View {
    let shares: [HomeShare]
    var body: some View {
        GeometryReader { geo in
            let gaps = CGFloat(max(shares.count - 1, 0)) * 2
            HStack(spacing: 2) {
                ForEach(shares) { s in
                    Rectangle()
                        .fill(Tokens.tints[s.tint ?? IconBook.tint(s.icon)]?.1 ?? Tokens.muted)
                        .frame(width: max(3, (geo.size.width - gaps) * CGFloat(s.part) / 1000))
                }
            }
        }
        .frame(height: 8)
        .clipShape(Capsule())
        .accessibilityHidden(true)
    }
}

/// The pace chart: the month's spending by day in ink, the month before quiet, the budget dotted. The server sends the
/// points already scaled (thousandths of the chart's height).
struct PaceChart: View {
    let pace: HomePace
    let month: String
    let isCurrent: Bool
    let showBudget: Bool

    private var days: Int {
        let parts = month.split(separator: "-").compactMap { Int($0) }
        guard parts.count == 2,
              let date = Calendar(identifier: .gregorian).date(from: DateComponents(year: parts[0], month: parts[1])),
              let range = Calendar(identifier: .gregorian).range(of: .day, in: .month, for: date)
        else { return 30 }
        return range.count
    }

    var body: some View {
        let span = CGFloat(max(days, pace.lastMonth.count, 2) - 1)
        let short = String(monthName(month).prefix(3))
        VStack(spacing: 4) {
            GeometryReader { geo in
                let w = geo.size.width, h = geo.size.height
                let point = { (i: Int, v: Int) in CGPoint(x: w * CGFloat(i) / span, y: h - h * CGFloat(v) / 1000) }
                ZStack(alignment: .topLeading) {
                    if showBudget, let b = pace.budget {
                        Path { p in p.move(to: CGPoint(x: 0, y: h - h * CGFloat(b) / 1000)); p.addLine(to: CGPoint(x: w, y: h - h * CGFloat(b) / 1000)) }
                            .stroke(Tokens.muted, style: StrokeStyle(lineWidth: 1.2, dash: [2, 4]))
                    }
                    Path { p in
                        for (i, v) in pace.lastMonth.enumerated() {
                            if i == 0 { p.move(to: point(i, v)) } else { p.addLine(to: point(i, v)) }
                        }
                    }
                    .stroke(Tokens.muted.opacity(0.5), style: StrokeStyle(lineWidth: 1.8, lineJoin: .round))
                    if pace.thisMonth.count > 1 {
                        Path { p in
                            p.move(to: CGPoint(x: 0, y: h))
                            for (i, v) in pace.thisMonth.enumerated() { p.addLine(to: point(i, v)) }
                            p.addLine(to: CGPoint(x: point(pace.thisMonth.count - 1, 0).x, y: h))
                            p.closeSubpath()
                        }
                        .fill(Tokens.text.opacity(0.07))
                        Path { p in
                            for (i, v) in pace.thisMonth.enumerated() {
                                if i == 0 { p.move(to: point(i, v)) } else { p.addLine(to: point(i, v)) }
                            }
                        }
                        .stroke(Tokens.text, style: StrokeStyle(lineWidth: 2.5, lineCap: .round, lineJoin: .round))
                    }
                    if let last = pace.thisMonth.last {
                        let at = point(pace.thisMonth.count - 1, last)
                        Circle().fill(Tokens.text).frame(width: 11, height: 11)
                            .overlay(Circle().stroke(Tokens.surface, lineWidth: 2.5))
                            .position(at)
                    }
                }
            }
            .frame(height: 96)
            Divider().overlay(Tokens.border)
            HStack {
                Text("1 \(short)")
                Spacer()
                if isCurrent { Text("Today").fontWeight(.semibold).foregroundStyle(Tokens.text); Spacer() }
                Text("\(days) \(short)")
            }
            .font(.caption2)
            .foregroundStyle(Tokens.muted)
        }
        .padding(.top, 6)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("What \(monthName(month)) spent day by day, against \(pace.lastMonthName)")
    }
}
