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
                // What the account is for stands under the bars, so that the balance starts right under the title.
                if !unused {
                    PageHero(figure: figure(v).text, says: figure(v).says, notes: [v.details].compactMap { $0 }) {
                        EmptyView()
                    } content: {
                        hero(v)
                    }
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
                                        figureColor: figureColor(ofKind: u.kind),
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

    /// The page's one big amount, and what it is.
    private func figure(_ v: AccountView) -> (text: String, says: String) {
        if let c = v.cycle { return c.current ? (money(c.spent), "Spent so far") : (money(c.statementBalance ?? "0"), "Statement") }
        if let m = v.month { return (standing(m.closing, owed: m.owed), "Balance") }
        return (signedMoney(v.balance, books.grouping, books.currency, balanceSign(v.balance)), "Balance today")
    }

    /// What explains it: a line or two, the bill with Pay, and the bars.
    @ViewBuilder private func hero(_ v: AccountView) -> some View {
        if let c = v.cycle {
            if c.current {
                FactLine([Fact("Spent so far")] + (v.bill.map { [Fact(money($0.owedTotal), "in all")] } ?? []))
                if let bill = v.bill, sign(of: bill.bill) != .none { lastBill(bill, soon: v.billSoon) }
            } else {
                FactLine([Fact("Statement"), Fact(money(c.spent), "spent"), Fact(money(c.paid), "paid")])
                if c.latestStatement, let bill = v.bill {
                    FactLine(since(bill))
                    if sign(of: bill.bill) != .none {
                        payLine(bill, "left to pay, " + (bill.daysToDue < 0 ? "overdue since " : "due ") + shortDate(bill.dueDate, today: books.today),
                                quiet: bill.daysToDue < 0 ? Tokens.negative : Tokens.muted)
                    }
                } else if let due = c.dueDate {
                    FactLine([Fact("Was due \(shortDate(due, today: books.today))")])
                }
            }
        } else if let m = v.month {
            FactLine(facts(m))
            if let bill = v.bill, m.current, sign(of: bill.bill) != .none { lastBill(bill, soon: v.billSoon) }
        } else {
            FactLine([Fact("Balance today")])
            if let bill = v.bill, sign(of: bill.bill) != .none { lastBill(bill, soon: v.billSoon) }
        }
        if v.canSetDays {
            Button("Add the bill days") { editing = true }
                .buttonStyle(.borderless)
                .padding(.top, 6)
        }
        if let c = v.cycle {
            HeroBars(bars: PeriodBar.bills(c.cycles), selected: c.end, books: books, start: $barsFrom) { end in
                (cycle, shown) = (c.cycles?.first { $0.end == end }?.current == true ? nil : end, 0)
            }
        } else if let m = v.month {
            HeroBars(bars: PeriodBar.months(v.months, shown: m.month), selected: m.month, books: books, start: $barsFrom, owed: m.owed) {
                (month, shown) = ($0 == thisMonth ? nil : $0, 0)
            }
        }
    }

    /// What went in and out of it in the month.
    private func facts(_ m: AccountMonth) -> [Fact] {
        // Green only for money that came in; the word beside it says so, with no "+".
        let came = !m.owed && sign(of: m.moneyIn) != .none
        var facts = asOf(m.month, current: m.current, today: books.today)
        facts.append(Fact(money(m.moneyIn), m.owed ? "added" : "in", ink: came ? Tokens.positive : Tokens.text))
        facts.append(Fact(money(m.moneyOut), m.owed ? "repaid" : "out"))
        return facts
    }

    /// What was paid of the latest statement after it came.
    private func since(_ bill: CardBill) -> [Fact] {
        var facts = [Fact(money(bill.paidSince), "paid since")]
        if sign(of: bill.roundedBy) != .none { facts.append(Fact(money(bill.roundedBy), "rounded")) }
        if sign(of: bill.bill) == .none { facts.append(Fact("nothing left to pay")) }
        return facts
    }

    /// The latest bill while some of it is left to pay.
    private func lastBill(_ bill: CardBill, soon: Bool) -> some View {
        payLine(bill, (bill.daysToDue < 0 ? "bill overdue since " : "bill due ") + shortDate(bill.dueDate, today: books.today),
                quiet: bill.daysToDue < 0 ? Tokens.negative : soon ? Tokens.danger : Tokens.muted)
    }

    /// What is left of a bill and when it is due, with Pay beside it.
    private func payLine(_ bill: CardBill, _ words: String, quiet: Color) -> some View {
        RowStack(spacing: 8) {
            FactLine([Fact(money(bill.bill), words, quiet: quiet)]).frame(maxWidth: .infinity, alignment: .leading)
            Button("Pay") { paying = bill.bill }
                .buttonStyle(.inkProminent)
                .accessibilityLabel("Pay bill")
        }
        .padding(.top, 6)
    }

    /// A balance with its sign, if it has one (`balanceSign`).
    private func standing(_ balance: String, owed: Bool) -> String {
        signedMoney(balance, books.grouping, books.currency, balanceSign(balance, owed: owed))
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
