import SwiftUI

// The actions a page offers, each in a sheet: assign and move budget money, a new account or category, a bill sent by
// a linked person, settling up. Every rule stays on the server: a sheet sends what was typed and shows the server's
// refusal in its own words.

/// A sheet's form: its fields, the server's refusal, and one full-width Liquid Glass button at the end.
struct ActionForm<Content: View>: View {
    let title: String
    let button: String
    /// What is still missing, checked before anything is sent.
    var check: () -> String? = { nil }
    let save: () async throws -> Void
    let done: () -> Void
    @ViewBuilder let content: () -> Content
    @Environment(\.dismiss) private var dismiss
    @State private var busy = false
    @State private var problem: String?

    var body: some View {
        Form {
            content()
            if let problem { Text(problem).foregroundStyle(Tokens.danger) }
            Button(action: submit) {
                Text(busy ? "Saving…" : button).font(.headline).frame(maxWidth: .infinity).padding(.vertical, 4)
            }
            .buttonStyle(.glassProminent)
            .controlSize(.large)
            .disabled(busy)
            .listRowBackground(Color.clear)
            .listRowInsets(EdgeInsets())
        }
        .scrollContentBackground(.hidden)
        .navigationTitle(title)
        .navigationBarTitleDisplayMode(.inline)
    }

    private func submit() {
        if let missing = check() {
            problem = missing
            return
        }
        problem = nil
        busy = true
        Task {
            do {
                try await save()
                Haptics.saved()
                done()
                dismiss()
            } catch {
                Haptics.refused()
                problem = error.localizedDescription
            }
            busy = false
        }
    }
}

/// A sheet's frame: its own navigation bar with a close button, on glass.
struct ActionSheet<Content: View>: View {
    @ViewBuilder let content: () -> Content
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            content()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) {
                        Button { dismiss() } label: { Image(systemName: "xmark") }.accessibilityLabel("Close")
                    }
                }
        }
        .presentationDetents([.medium, .large])
    }
}

/// An amount as it is typed: digits and one point, two decimals at most.
struct AmountRow: View {
    let title: String
    @Binding var amount: String

    var body: some View {
        TextField(title, text: $amount)
            .font(.figure(20))
            .keyboardType(.decimalPad)
            .onChange(of: amount) { _, typed in
                let clean = cleanAmount(typed, places: 2)
                if clean != typed { amount = clean }
            }
    }
}

/// A row that opens a list of groups to pick one from.
struct PickRow: View {
    let title: String
    let groups: [PickGroup]
    let books: Books
    @Binding var selection: String?
    @State private var open = false

    var body: some View {
        Button { open = true } label: {
            HStack {
                Text(title).foregroundStyle(Tokens.muted)
                Spacer()
                Text(optionOf(selection, groups)?.label ?? "Choose").foregroundStyle(selection == nil ? Tokens.faint : Tokens.text)
            }
        }
        .sheet(isPresented: $open) {
            PickerSheet(groups: groups, books: books) { id in
                selection = id
                open = false
            }
        }
    }
}

/// An amount as a sheet starts it: the figure without its sign, or empty for nothing.
private func startAmount(_ value: String) -> String {
    let clean = cleanAmount(value.replacingOccurrences(of: "-", with: "").replacingOccurrences(of: minus, with: ""), places: 2)
    return clean.contains(where: { ("1"..."9").contains($0) }) ? clean : ""
}

private func money(_ value: String, _ books: Books) -> String {
    withCurrency(formatMoney(value, books.grouping).replacingOccurrences(of: minus, with: ""), books.currency)
}

// MARK: - Budget

/// Assign: the month's total for a spending category (not an addition to it); 0 takes it off the budget.
struct AssignSheet: View {
    let api: Api
    let books: Books
    let category: CategoryView
    let done: () -> Void
    @State private var amount = ""

    var body: some View {
        ActionSheet {
            ActionForm(title: "Assign to \(category.name)", button: "Assign", save: {
                try await api.assign(category.id, month: category.month, amount: amount.isEmpty ? "0" : amount)
            }, done: done) {
                Section {
                    AmountRow(title: "Assigned this month", amount: $amount)
                } footer: {
                    Text("What \(category.name) gets in \(monthName(category.month)) in all. Now \(money(category.budget?.assigned ?? "0", books)).")
                }
            }
        }
        .onAppear { amount = startAmount(category.budget?.assigned ?? "") }
    }
}

/// Move money: from this category to another, or into it from another; Ready to assign stays as it is.
struct MoveSheet: View {
    let api: Api
    let books: Books
    let category: CategoryView
    let done: () -> Void
    @State private var outward = true
    @State private var other: String?
    @State private var amount = ""

    var body: some View {
        ActionSheet {
            Loaded(key: category.id + category.month, fresh: true, load: { try await api.budgetMove(month: category.month, source: category.id) }) { (m: BudgetMoveView) in
                let others = [PickGroup(title: "Categories", options: m.lines.filter { $0.categoryId != category.id }
                    .map { PickOption(id: $0.categoryId, label: $0.name, balance: $0.available) })]
                ActionForm(title: "Move money", button: "Move", check: {
                    if other == nil { return "Choose a category" }
                    if amount.isEmpty { return "Enter an amount" }
                    return nil
                }, save: {
                    guard let other else { return }
                    if outward {
                        try await api.move(month: category.month, from: category.id, to: other, amount: amount)
                    } else {
                        try await api.move(month: category.month, from: other, to: category.id, amount: amount)
                    }
                }, done: done) {
                    Section {
                        Picker("Way", selection: $outward) {
                            Text("From \(category.name)").tag(true)
                            Text("Into \(category.name)").tag(false)
                        }
                        .pickerStyle(.segmented)
                        PickRow(title: outward ? "To" : "From", groups: others, books: books, selection: $other)
                        AmountRow(title: "Amount", amount: $amount)
                    } footer: {
                        Text("Only what is left in a category can move.")
                    }
                }
            }
        }
    }
}

// MARK: - Accounts and categories


/// A new account.
struct NewAccountSheet: View {
    let api: Api
    let done: () -> Void
    var body: some View { AccountSheet(api: api, done: done) }
}

/// The account form: a new account picks its type (kept for good: it decides the budget); editing keeps it. A name, a
/// note, what is in it or owed today (a change is recorded as an adjustment), and a card's bill days and rounding.
struct AccountSheet: View {
    let api: Api
    var accountId: String? = nil
    let done: () -> Void

    var body: some View {
        ActionSheet {
            Loaded(key: "account-form-\(accountId ?? "")", fresh: true, load: { try await api.accountForm(accountId: accountId) }) { (form: AccountFormView) in
                AccountFields(api: api, form: form, accountId: accountId, done: done)
            }
        }
    }
}

private struct AccountFields: View {
    let api: Api
    let form: AccountFormView
    let accountId: String?
    let done: () -> Void
    @State private var type: String
    @State private var name: String
    @State private var details: String
    @State private var balance: String
    @State private var statementDay: String
    @State private var dueDay: String
    @State private var rounding: String
    private let startBalance: String

    init(api: Api, form: AccountFormView, accountId: String?, done: @escaping () -> Void) {
        self.api = api
        self.form = form
        self.accountId = accountId
        self.done = done
        var b = form.balance ?? ""
        if b.contains(".") {
            while b.hasSuffix("0") { b.removeLast() }
            if b.hasSuffix(".") { b.removeLast() }
        }
        startBalance = b
        _type = State(initialValue: form.type ?? "")
        _name = State(initialValue: form.name)
        _details = State(initialValue: form.details ?? "")
        _balance = State(initialValue: b)
        _statementDay = State(initialValue: form.statementDay.map(String.init) ?? "")
        _dueDay = State(initialValue: form.dueDay.map(String.init) ?? "")
        _rounding = State(initialValue: form.billRounding)
    }

    private var card: Bool { type == "liabilities.cards" }
    private var owed: Bool { card || type == "liabilities.loan" }

    var body: some View {
        ActionForm(title: form.editing ? "Edit account" : "New account", button: form.editing ? "Save changes" : "Add account", check: {
            if type.isEmpty { return "Choose a type" }
            if name.trimmingCharacters(in: .whitespaces).isEmpty { return "Give it a name" }
            return nil
        }, save: {
            let trimmed = name.trimmingCharacters(in: .whitespaces)
            let note = details.trimmingCharacters(in: .whitespacesAndNewlines)
            if let accountId {
                try await api.updateAccount(accountId, AccountUpdate(
                    name: trimmed, details: note,
                    balance: balance.isEmpty || balance == startBalance ? nil : balance,
                    statementDay: card ? Int(statementDay) : nil, dueDay: card ? Int(dueDay) : nil,
                    billRounding: card ? rounding : nil))
            } else {
                try await api.newAccount(NewAccount(
                    name: trimmed, type: type, details: note.isEmpty ? nil : note,
                    balance: balance.isEmpty ? "0" : balance,
                    statementDay: card ? Int(statementDay) : nil, dueDay: card ? Int(dueDay) : nil))
            }
        }, done: done) {
            if !form.editing {
                Section {
                    Picker("Type", selection: $type) {
                        ForEach(form.types) { Text($0.name).tag($0.key) }
                    }
                    .pickerStyle(.segmented)
                } footer: {
                    Text(typeNote)
                }
            }
            Section {
                TextField("Name", text: $name)
                TextField("Note", text: $details, axis: .vertical)
            }
            Section {
                AmountRow(title: owed ? "Amount you owe now" : "Balance today", amount: $balance)
            } footer: {
                if form.editing { Text("A new balance is recorded as an adjustment.") }
            }
            if card {
                Section("Bill") {
                    TextField("Statement day", text: $statementDay).keyboardType(.numberPad)
                    TextField("Due day", text: $dueDay).keyboardType(.numberPad)
                    Picker("The bank rounds the bill", selection: $rounding) {
                        Text("Not at all").tag("none")
                        Text("To nearest").tag("nearest")
                        Text("Up").tag("up")
                    }
                }
            }
        }
    }

    private var typeNote: String {
        switch type {
        case "": return "Choose its type. An account keeps its type for good."
        case "assets.cash", "liabilities.cards": return "Part of your budget."
        default: return "Outside your budget: money moving in or out of it says what it was for."
        }
    }
}

/// A new category of one kind (`expense` or `income`, as the Categories tab shows).
struct NewCategorySheet: View {
    let api: Api
    let tab: String
    let done: () -> Void
    var body: some View { CategoryFormSheet(api: api, tab: tab, done: done) }
}

/// The category form: a name, one of finode's icons and a colour (the built-in Uncategorised keeps its own) and a note.
struct CategoryFormSheet: View {
    let api: Api
    let tab: String
    var categoryId: String? = nil
    let done: () -> Void

    var body: some View {
        ActionSheet {
            Loaded(key: "category-form-\(categoryId ?? "")", fresh: true, load: { try await api.categoryForm(categoryId, root: tab) }) { (form: CategoryFormView) in
                CategoryFields(api: api, form: form, tab: tab, categoryId: categoryId, done: done)
            }
        }
    }
}

private struct CategoryFields: View {
    let api: Api
    let form: CategoryFormView
    let tab: String
    let categoryId: String?
    let done: () -> Void
    @State private var name: String
    @State private var details: String
    @State private var icon: String?
    @State private var tint: String?

    init(api: Api, form: CategoryFormView, tab: String, categoryId: String?, done: @escaping () -> Void) {
        self.api = api
        self.form = form
        self.tab = tab
        self.categoryId = categoryId
        self.done = done
        _name = State(initialValue: form.name)
        _details = State(initialValue: form.details ?? "")
        _icon = State(initialValue: form.icon)
        _tint = State(initialValue: form.tint)
    }

    var body: some View {
        let title = categoryId != nil ? "Edit category" : tab == "income" ? "New earning category" : "New spending category"
        ActionForm(title: title, button: categoryId != nil ? "Save changes" : "Add category", check: {
            if name.trimmingCharacters(in: .whitespaces).isEmpty { return "Give it a name" }
            if icon == nil && !form.iconFixed { return "Choose an icon" }
            return nil
        }, save: {
            let trimmed = name.trimmingCharacters(in: .whitespaces)
            let note = details.trimmingCharacters(in: .whitespacesAndNewlines)
            if let categoryId {
                try await api.updateCategory(categoryId, CategoryUpdate(name: trimmed, details: note, icon: form.iconFixed ? nil : icon,
                                                                        tint: tint, sendsTint: !form.iconFixed && tint != form.tint))
            } else if let icon {
                try await api.newCategory(NewCategory(name: trimmed, kind: tab == "income" ? "earning" : "spending", icon: icon,
                                                      tint: tint, details: note.isEmpty ? nil : note))
            }
        }, done: done) {
            Section {
                TextField("Name", text: $name)
                TextField("Note", text: $details, axis: .vertical)
            }
            if !form.iconFixed {
                // The colour (2026-12-13, the owner's choice): the chosen icon in each tint, after Automatic (its own).
                Section("Colour") {
                    let drawn = icon ?? "tag"
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 48), spacing: 10)], spacing: 10) {
                        ForEach([String?.none] + (form.tints ?? Tokens.tintNames).map { Optional($0) }, id: \.self) { each in
                            let on = each == tint
                            Button { tint = each } label: {
                                IconTile(name: drawn, size: 40, tint: each)
                                    .padding(3)
                                    .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous)
                                        .strokeBorder(on ? Tokens.text : .clear, lineWidth: 2))
                                    .overlay(alignment: .bottom) {
                                        if each == nil {
                                            Text("Auto").font(.caption2.weight(.semibold)).foregroundStyle(Tokens.muted)
                                                .padding(.horizontal, 4).background(Tokens.surface, in: Capsule())
                                                .offset(y: 6)
                                        }
                                    }
                            }
                            .buttonStyle(.plain)
                            .accessibilityLabel(each.map { $0.capitalized } ?? "Automatic")
                            .accessibilityAddTraits(on ? .isSelected : [])
                        }
                    }
                    .padding(.vertical, 6)
                }
                ForEach(IconBook.groups, id: \.name) { group in
                    Section(group.name) {
                        LazyVGrid(columns: [GridItem(.adaptive(minimum: 44), spacing: 8)], spacing: 8) {
                            ForEach(group.icons, id: \.self) { each in
                                let on = each == icon
                                Button { icon = each } label: {
                                    FinIcon(name: each, size: 20, color: on ? Tokens.bg : Tokens.text)
                                        .frame(width: 44, height: 44)
                                        .background(on ? Tokens.text : Tokens.surface,
                                                    in: RoundedRectangle(cornerRadius: on ? 22 : 12, style: .continuous))
                                }
                                .buttonStyle(.plain)
                                .accessibilityLabel(each)
                                .accessibilityAddTraits(on ? .isSelected : [])
                            }
                        }
                        .padding(.vertical, 4)
                    }
                }
            }
        }
    }
}

// MARK: - People

/// A bill a linked person sent: accept it into your own books with your own category (and account, if you paid
/// some), or decline it quietly.
struct AcceptBillSheet: View {
    let api: Api
    let books: Books
    let proposal: Proposal
    let done: () -> Void
    @State private var category: String?
    @State private var account: String?
    @State private var declining = false
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        ActionSheet {
            Loaded(key: proposal.id, fresh: true, load: { try await api.proposalForm(proposal.id) }) { (form: ProposalFormView) in
                let p = form.proposal
                ActionForm(title: p.description, button: "Accept", check: {
                    if category == nil { return "Choose what it was spent on" }
                    if !form.accounts.isEmpty && account == nil { return "Choose where you paid from" }
                    return nil
                }, save: {
                    guard let category else { return }
                    try await api.acceptBill(AcceptBill(proposalId: p.id, categoryId: category, accountId: account))
                }, done: done) {
                    Section {
                        Text("From \(p.fromName). Your share is \(money(p.share, books)).")
                        if sign(of: p.paid) != .none { Text("You paid \(money(p.paid, books)) of it.").foregroundStyle(Tokens.muted) }
                    }
                    Section {
                        PickRow(title: "Spent on", groups: form.categories, books: books, selection: $category)
                        if !form.accounts.isEmpty {
                            PickRow(title: "Paid from", groups: form.accounts, books: books, selection: $account)
                        }
                    }
                    Section {
                        Button("Decline", role: .destructive) {
                            declining = true
                            Task {
                                do {
                                    try await api.declineBill(p.id)
                                    done()
                                    dismiss()
                                } catch {}
                                declining = false
                            }
                        }
                        .disabled(declining)
                    } footer: {
                        Text("Nothing is recorded and \(p.fromName) is not told.")
                    }
                }
            }
        }
    }
}

/// Settle up with a person: they pay you back what they owe, or you pay back what you owe; the oldest amounts clear
/// first, and never more than is owed.
struct SettleUpSheet: View {
    let api: Api
    let books: Books
    let person: PersonView
    let done: () -> Void
    @State private var amount = ""
    @State private var account: String?

    /// What is owed inside the budget; outside it is settled from the Add screen.
    private var net: String { person.insideNet ?? person.net }
    private var theyOwe: Bool { sign(of: net) == .incoming }

    var body: some View {
        ActionSheet {
            Loaded(key: "settle-" + person.id, load: { try await api.entryForm().groups.filter { budgetGroups.contains($0.title) } }) { (groups: [PickGroup]) in
                ActionForm(title: "Settle up", button: "Settle up", check: {
                    if amount.isEmpty { return "Enter an amount" }
                    if account == nil { return theyOwe ? "Choose where it came in" : "Choose where it went from" }
                    return nil
                }, save: {
                    guard let account else { return }
                    try await api.settle(person.id, Settle(direction: theyOwe ? "received" : "sent", amount: amount, accountId: account))
                }, done: done) {
                    Section {
                        AmountRow(title: "Amount", amount: $amount)
                        PickRow(title: theyOwe ? "Paid into" : "Paid from", groups: groups, books: books, selection: $account)
                    } footer: {
                        Text((theyOwe ? "\(person.name) pays you back" : "You pay \(person.name) back") + ". All of it is \(money(net, books)).")
                    }
                }
            }
        }
        .onAppear { if amount.isEmpty { amount = startAmount(net) } }
    }
}
