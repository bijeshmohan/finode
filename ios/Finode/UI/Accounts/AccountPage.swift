import SwiftUI

/// An account's page, as on the web: a card shows one billing cycle at a time (what was spent, the statement, the bill
/// and Pay bill), any other account one month at a time (balance, money in and out), chosen in the top bar and said
/// under the title as on a tag's list (the owner's choice, 2026-12-25); then what is dated ahead and the
/// entries with the running balance. Edit, Close or Reopen and Delete are in the toolbar's one "…" menu.
struct AccountScreen: View {
    let api: Api
    let books: Books
    let id: String
    let changes: Int
    let changed: () -> Void
    @State private var cycle: String?
    @State private var month: String?
    /// How many entries scrolling has come to. The whole list is read again with every change to the books, never
    /// added to: a part kept from before listed deleted entries, and others twice (2026-12-24).
    @State private var shown = 0
    @State private var moreFailed = false
    @State private var reread = 0
    @State private var editing = false
    @State private var asking = false
    @State private var choosingMonth = false
    /// Which months the bars show.
    @State private var barsFrom: Double?
    @State private var paying: String?
    @State private var recording = false
    @State private var problem: String?
    @Environment(\.dismiss) private var dismiss

    /// Never had an entry: no month to choose and no ₹0 card, only what will show here (2026-12-27).
    private func unused(_ v: AccountView) -> Bool {
        (v.cycle != nil || v.month != nil) && v.entries.isEmpty && v.nearest == nil && v.upcoming.isEmpty
    }

    /// An account that has nothing to list at all.
    private func first(_ v: AccountView) -> some View {
        EmptyPage(symbol: TypeSymbol.name(ofType: v.sub), title: "No transactions yet",
                  text: "Money in and out of \(v.name) shows here, with the balance after each transaction.") {
            if v.canEdit && v.badge != "closed" {
                Button("Record a transaction") { recording = true }.buttonStyle(.inkProminent)
            }
        }
    }

    /// Under the card, while the month or the cycle has nothing.
    @ViewBuilder private func quiet(_ v: AccountView) -> some View {
        if let near = v.nearest, let c = v.cycle {
            EmptyPeriodPage(says: EmptyPeriod(cycle: c, nearest: near, today: books.today)) {
                let there = EmptyPeriod.cycle(of: near, in: c)
                (cycle, shown) = (there?.current == true ? nil : there?.end, 0)
            }
            .underCard()
        } else if let near = v.nearest, let m = v.month {
            EmptyPeriodPage(says: EmptyPeriod(month: m.month, nearest: near, today: books.today)) {
                (month, shown) = (String(near.prefix(7)), 0)
            }
            .underCard()
        } else if v.cycle != nil || v.month != nil {
            first(v).underCard()
        } else {
            Text("No transactions yet.").foregroundStyle(Tokens.muted)
        }
    }

    private var thisMonth: String { String(books.today.prefix(7)) }

    /// The month or the cycle shown and how much is in it; what kind of account it is where there is neither.
    private func subtitle(_ v: AccountView) -> String {
        let period = v.cycle.map { cycleLabel($0.start, $0.end, current: $0.current, today: books.today) }
            ?? v.month.map { monthLabel($0.month, thisMonth: thisMonth) }
        let closed = v.badge == "closed" ? "closed" : ""
        if unused(v) { return closed }
        guard let period else { return [v.sub, closed].filter { !$0.isEmpty }.joined(separator: " · ") }
        return periodLine(period, v.total, "transaction", "transactions", closed)
    }

    var body: some View {
        Loaded(key: "\(id)-\(changes)-\(reread)-\(cycle ?? "")-\(month ?? "")-\(shown)", gone: "account",
               load: { try await read() }) { (v: AccountView) in
            let early = v.hasMore ? LoadsMore.early(v.entries) : nil
            let more = { shown = v.nextOffset + AccountPages.page }
            let unused = unused(v)
            List {
                if let problem { Text(problem).foregroundStyle(Tokens.danger) }
                // What the account is for stands under the card, so that the card starts right under the title.
                if !unused {
                    HeroCard(notes: [v.details].compactMap { $0 }) { hero(v) }
                } else if let details = v.details {
                    Text(details).font(.footnote).foregroundStyle(Tokens.muted).onPaper()
                }
                if !v.upcoming.isEmpty {
                    Section {
                        ForEach(v.upcoming) { u in
                            NavigationLink(value: Page.entry(u.id)) {
                                ListRow(icon: u.icon.isEmpty ? nil : u.icon, title: u.title,
                                        line: shortDate(u.date, today: books.today) + " · " + u.line.map { $0.joint + $0.text }.joined(),
                                        figure: signedMoney(u.amount, books.grouping, books.currency, sign(ofKind: u.kind)),
                                        tint: u.tint, bare: true)
                            }
                        }
                    } header: {
                        TotalHeader(text: "Coming up", total: v.upcomingTotal.map(money))
                    }
                }
                if v.entries.isEmpty && !unused { quiet(v) }
                ForEach(byDay(v.entries, date: \.date), id: \.day) { day in
                    Section {
                        ForEach(day.rows) { r in
                            RegisterRowView(row: r, books: books, showBalance: true)
                                .onAppear { if r.id == early { more() } }
                        }
                    } header: {
                        DayHeader(date: day.day, books: books)
                    }
                }
                if v.hasMore {
                    LoadsMore(failed: moreFailed, retry: { reread += 1 }, more: more).id("more-\(v.entries.count)")
                }
            }
            .pageList()
            .whenEmpty(unused) { first(v) }
            // Another month or cycle starts at its top, not as far down as the last one was read.
            .id(v.cycle?.end ?? v.month?.month ?? "")
            .navigationTitle(v.name)
            .navigationSubtitle(subtitle(v))
            .toolbar {
                if (v.cycle != nil || v.month != nil) && !unused {
                    ToolbarItem(placement: .topBarTrailing) {
                        if let c = v.cycle {
                            CycleButton(cycle: c, today: books.today, money: money) { (cycle, shown) = ($0, 0) }
                        } else if let m = v.month {
                            MonthButton(month: m.month, thisMonth: thisMonth, choosing: $choosingMonth)
                        }
                    }
                    ToolbarSpacer(.fixed, placement: .topBarTrailing)
                }
                // One "…" (the owner's choice, 2026-12-10), as on the web and Android.
                if v.canEdit {
                    ToolbarItem(placement: .topBarTrailing) {
                        Menu {
                            Button("Edit", systemImage: "pencil") { editing = true }
                            let closed = v.badge == "closed"
                            Button(closed ? "Reopen" : "Close", systemImage: closed ? "arrow.uturn.backward" : "archivebox") {
                                act { try await api.accountAction(v.id, closed ? "reopen" : "close") }
                            }
                            Button("Delete", systemImage: "trash", role: .destructive) { asking = true }
                        } label: {
                            Image(systemName: "ellipsis")
                        }
                    }
                }
            }
            .monthSheet($choosingMonth, month: v.month?.month ?? thisMonth, thisMonth: thisMonth) { (month, shown) = ($0, 0) }
            .alert("Delete \(v.name)?", isPresented: $asking) {
                Button("Delete", role: .destructive) {
                    Task {
                        do {
                            try await api.deleteAccount(v.id)
                            changed()
                            dismiss()
                        } catch {
                            problem = error.localizedDescription
                        }
                    }
                }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("It goes for good. An account with entries can't be deleted: close it instead.")
            }
        }
        .bigTitle()
        .sheet(isPresented: $editing) { AccountSheet(api: api, accountId: id) { reread += 1; changed() } }
        .sheet(isPresented: $recording) {
            AddScreen(api: api, books: books, ask: ["account": id]) {
                recording = false
                reread += 1
                changed()
            }
        }
        .sheet(item: Binding(get: { paying.map { Paying(amount: $0) } }, set: { paying = $0?.amount })) { pay in
            AddScreen(api: api, books: books, ask: ["pay": id, "amount": pay.amount]) {
                paying = nil
                reread += 1
                changed()
            }
        }
    }

    /// The page with as many entries as were scrolled to; says when the server could not give the rest.
    private func read() async throws -> AccountView {
        do {
            let page = try await api.account(id, shown: shown, cycle: cycle, month: month)
            moreFailed = false
            return page
        } catch {
            if !SavedFirst.only && !Task.isCancelled { moreFailed = shown > 0 }
            throw error
        }
    }

    @ViewBuilder private func hero(_ v: AccountView) -> some View {
        if let c = v.cycle {
            if c.current {
                Text("Spent").font(.subheadline).foregroundStyle(Tokens.muted)
                HeroFigure(text: money(c.spent))
                Text("Statement on \(shortDate(c.end, today: books.today))" + (v.bill.map { " · \(money($0.owedTotal)) owed in all" } ?? ""))
                    .font(.footnote).foregroundStyle(Tokens.muted)
                if let bill = v.bill, sign(of: bill.bill) != .none { lastBill(bill, soon: v.billSoon) }
            } else {
                Text("Statement").font(.subheadline).foregroundStyle(Tokens.muted)
                HeroFigure(text: money(c.statementBalance ?? "0"))
                Text("Statement of \(shortDate(c.end, today: books.today)) · spent \(money(c.spent)), paid \(money(c.paid))")
                    .font(.footnote).foregroundStyle(Tokens.muted)
                if c.latestStatement, let bill = v.bill {
                    line("Paid since", money(bill.paidSince))
                    if sign(of: bill.roundedBy) != .none { line("Rounded", money(bill.roundedBy)) }
                    line("Left to pay", money(bill.bill))
                    if sign(of: bill.bill) != .none {
                        Text("Due \(shortDate(bill.dueDate, today: books.today))").font(.footnote)
                            .foregroundStyle(bill.daysToDue < 0 ? Tokens.negative : Tokens.muted)
                        payButton(bill.bill)
                    }
                } else if let due = c.dueDate {
                    Text("Was due \(shortDate(due, today: books.today))").font(.footnote).foregroundStyle(Tokens.muted)
                }
            }
        } else if let m = v.month {
            Text("Balance").font(.subheadline).foregroundStyle(Tokens.muted)
            HeroFigure(text: standing(m.closing, owed: m.owed))
            Text((m.current ? "Today" : "At the month's end") + " · started at " + standing(m.opening, owed: m.owed))
                .font(.footnote).foregroundStyle(Tokens.muted)
            if m.owed {
                line("Added", money(m.moneyIn))
                line("Repaid", money(m.moneyOut))
            } else {
                // Green and "+" only for money that came in.
                let came = sign(of: m.moneyIn) != .none
                line("Money in", (came ? "+" : "") + money(m.moneyIn), color: came ? Tokens.positive : Tokens.text)
                line("Money out", money(m.moneyOut))
            }
            if let bill = v.bill, m.current, sign(of: bill.bill) != .none { lastBill(bill, soon: v.billSoon) }
        } else {
            Text("Balance today").font(.subheadline).foregroundStyle(Tokens.muted)
            HeroFigure(text: signedMoney(v.balance, books.grouping, books.currency, sign(of: v.balance)))
            if let bill = v.bill, sign(of: bill.bill) != .none { lastBill(bill, soon: v.billSoon) }
        }
        if v.canSetDays {
            Button("Add the bill days") { editing = true }
        }
        if let c = v.cycle {
            CardBars(bars: PeriodBar.bills(c.cycles), selected: c.end, books: books, start: $barsFrom) { end in
                (cycle, shown) = (c.cycles?.first { $0.end == end }?.current == true ? nil : end, 0)
            }
        } else if let m = v.month {
            CardBars(bars: PeriodBar.months(v.months), selected: m.month, books: books, start: $barsFrom, owed: m.owed) {
                (month, shown) = ($0 == thisMonth ? nil : $0, 0)
            }
        }
    }

    @ViewBuilder private func lastBill(_ bill: CardBill, soon: Bool) -> some View {
        line("Last bill", money(bill.bill))
        Text(bill.daysToDue < 0 ? "Overdue since \(shortDate(bill.dueDate, today: books.today))" : "Due \(shortDate(bill.dueDate, today: books.today))")
            .font(.footnote)
            .foregroundStyle(bill.daysToDue < 0 ? Tokens.negative : soon ? Tokens.danger : Tokens.muted)
        payButton(bill.bill)
    }

    private func payButton(_ amount: String) -> some View {
        Button("Pay bill") { paying = amount }
            .buttonStyle(.inkProminent)
    }

    private func line(_ label: String, _ value: String, color: Color = Tokens.text) -> some View {
        HStack {
            Text(label).font(.subheadline).foregroundStyle(Tokens.muted)
            Spacer()
            Text(value).font(.figure(.callout)).foregroundStyle(color)
        }
    }

    /// A balance signed as it stands for the person: what is held "+", what is owed "−".
    private func standing(_ balance: String, owed: Bool) -> String {
        signedMoney(balance, books.grouping, books.currency, owedSign(balance, owed: owed))
    }

    private func money(_ value: String) -> String { withCurrency(formatMoney(value, books.grouping), books.currency) }

    private func act(_ work: @escaping () async throws -> Void) {
        Task {
            do {
                try await work()
                problem = nil
                reread += 1
                changed()
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}

private struct Paying: Identifiable {
    let amount: String
    var id: String { amount }
}
