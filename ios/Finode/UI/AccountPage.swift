import SwiftUI

/// An account's page, as on the web: a card shows one billing cycle at a time (what was spent, the statement, the bill
/// and Pay bill), a Cash account one month at a time (balance, money in and out); then what is dated ahead and the
/// entries with the running balance. Pin, Edit, Close or Reopen and Delete are in the toolbar's one "…" menu.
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
    @State private var paying: String?
    @State private var problem: String?
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        Loaded(key: "\(id)-\(changes)-\(reread)-\(cycle ?? "")-\(month ?? "")-\(shown)",
               load: { try await read() }) { (v: AccountView) in
            let early = v.hasMore ? LoadsMore.early(v.entries) : nil
            let more = { shown = v.nextOffset + AccountPages.page }
            List {
                if let problem { Text(problem).foregroundStyle(Tokens.danger).pageBlock() }
                HeroCard { hero(v) }.pageBlock(leads: true)
                // Under the card, so that the card starts right under the title on every page.
                if let details = v.details { Text(details).font(.subheadline).foregroundStyle(Tokens.muted).pageBlock() }
                if !v.upcoming.isEmpty {
                    HStack {
                        SectionHeading(text: "Coming up")
                        Spacer()
                        if let total = v.upcomingTotal { Text(money(total)).font(.footnote).foregroundStyle(Tokens.muted) }
                    }
                    .pageBlock()
                    ForEach(Array(v.upcoming.enumerated()), id: \.element.id) { i, u in
                        NavigationLink(value: Page.entry(u.id)) {
                            ListRow(icon: u.icon.isEmpty ? nil : u.icon, title: u.title,
                                    line: shortDate(u.date, today: books.today) + " · " + u.line.map { $0.joint + $0.text }.joined(),
                                    figure: signedMoney(u.amount, books.grouping, books.currency, sign(ofKind: u.kind)),
                                    tint: u.tint, bare: true)
                        }
                        .dayCardRow(first: i == 0, last: i == v.upcoming.count - 1)
                    }
                }
                SectionHeading(text: "Entries").pageBlock()
                if v.entries.isEmpty { Text("No entries here.").foregroundStyle(Tokens.muted).pageBlock() }
                ForEach(byDay(v.entries, date: \.date), id: \.day) { day in
                    Section {
                        ForEach(Array(day.rows.enumerated()), id: \.element.id) { i, r in
                            RegisterRowView(row: r, books: books, showBalance: true)
                                .dayCardRow(first: i == 0, last: i == day.rows.count - 1)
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
            .navigationTitle(v.name)
            .navigationSubtitle([v.sub, v.badge == "closed" ? "closed" : "", v.pinned ? "Pinned" : ""].filter { !$0.isEmpty }.joined(separator: " · "))
            .toolbar {
                // One "…" (the owner's choice, 2026-12-10): Pin sits inside it, as on the web and Android.
                if v.canEdit || v.canPin {
                    ToolbarItem(placement: .topBarTrailing) {
                        Menu {
                            if v.canPin {
                                Button(v.pinned ? "Unpin" : "Pin to top", systemImage: v.pinned ? "pin.slash" : "pin") {
                                    act { try await api.updateAccount(v.id, AccountUpdate(pinned: !v.pinned)) }
                                }
                            }
                            if v.canEdit {
                                Button("Edit", systemImage: "pencil") { editing = true }
                                let closed = v.badge == "closed"
                                Button(closed ? "Reopen" : "Close", systemImage: closed ? "arrow.uturn.backward" : "archivebox") {
                                    act { try await api.accountAction(v.id, closed ? "reopen" : "close") }
                                }
                                Button("Delete", systemImage: "trash", role: .destructive) { asking = true }
                            }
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
            CycleButton(cycle: c, today: books.today, money: money) { (cycle, shown) = ($0, 0) }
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
            let thisMonth = String(books.today.prefix(7))
            MonthButton(month: m.month, thisMonth: thisMonth, max: thisMonth) { (month, shown) = ($0 == thisMonth ? nil : $0, 0) }
            Text("Balance").font(.subheadline).foregroundStyle(Tokens.muted)
            HeroFigure(text: signedMoney(m.closing, books.grouping, books.currency, sign(of: m.closing)))
            Text((m.current ? "Today" : "At the month's end") + " · started at " + signedMoney(m.opening, books.grouping, books.currency, sign(of: m.opening)))
                .font(.footnote).foregroundStyle(Tokens.muted)
            if sign(of: m.moneyIn) != .none { line("Money in", "+" + money(m.moneyIn), color: Tokens.positive) }
            line("Money out", money(m.moneyOut))
        } else {
            Text("Balance today").font(.subheadline).foregroundStyle(Tokens.muted)
            HeroFigure(text: signedMoney(v.balance, books.grouping, books.currency, sign(of: v.balance)))
            if let bill = v.bill, sign(of: bill.bill) != .none { lastBill(bill, soon: v.billSoon) }
        }
        if v.canSetDays {
            Button("Add the bill days") { editing = true }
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
            Text(value).font(.figure(15)).foregroundStyle(color)
        }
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
