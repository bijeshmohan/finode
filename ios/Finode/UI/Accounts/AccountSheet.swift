import SwiftUI

/// A new account.
struct NewAccountSheet: View {
    let api: Api
    let books: Books
    /// The type it starts on; empty: none yet.
    var type = ""
    let done: () -> Void
    var body: some View { AccountSheet(api: api, books: books, startType: type, done: done) }
}

/// The account form: a new account picks its type (kept for good: it decides the budget); editing keeps it. A name, a
/// note, what is in it or owed today (a change is recorded as an adjustment), and a card's bill days and rounding.
struct AccountSheet: View {
    let api: Api
    let books: Books
    var accountId: String? = nil
    var startType = ""
    let done: () -> Void

    var body: some View {
        ActionSheet {
            Loaded(key: "account-form-\(accountId ?? "")", fresh: true, load: { try await api.accountForm(accountId: accountId) }) { (form: AccountFormView) in
                AccountFields(api: api, books: books, form: form, accountId: accountId, startType: startType, done: done)
            }
        }
    }
}

private struct AccountFields: View {
    let api: Api
    let books: Books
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

    init(api: Api, books: Books, form: AccountFormView, accountId: String?, startType: String, done: @escaping () -> Void) {
        self.api = api
        self.books = books
        self.form = form
        self.accountId = accountId
        self.done = done
        var b = form.balance ?? ""
        if b.contains(".") {
            while b.hasSuffix("0") { b.removeLast() }
            if b.hasSuffix(".") { b.removeLast() }
        }
        startBalance = b
        _type = State(initialValue: form.type ?? startType)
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
                // The two days go together.
                let days = card && (Int(statementDay) != form.statementDay || Int(dueDay) != form.dueDay)
                try await api.updateAccount(accountId, AccountUpdate(
                    name: trimmed == form.name ? nil : trimmed, details: note == (form.details ?? "") ? nil : note,
                    balance: balance.isEmpty || balance == startBalance ? nil : balance,
                    statementDay: days ? Int(statementDay) : nil, dueDay: days ? Int(dueDay) : nil,
                    billRounding: card && rounding != form.billRounding ? rounding : nil))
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
                AmountRow(title: owed ? "Amount you owe now" : "Balance today", amount: $balance, books: books)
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
