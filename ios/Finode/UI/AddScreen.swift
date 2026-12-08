import SwiftUI

/// The Add screen: a kind, an amount, where it came from and went, a day, a payee and a note; one Save.
struct AddScreen: View {
    let api: Api
    let books: Books
    let onSaved: () -> Void
    @State private var form: Load<EntryFormView> = .loading
    @State private var attempt = 0

    var body: some View {
        NavigationStack {
            Group {
                switch form {
                case .loading: ProgressView()
                case .failed(let message): LoadError(message: message) { attempt += 1 }
                case .loaded(let view): EntryEditor(api: api, books: books, groups: view.groups, onSaved: onSaved)
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(Tokens.bg)
            .navigationTitle("New entry")
        }
        .task(id: attempt) {
            do {
                form = .loaded(try await api.entryForm())
            } catch {
                form = .failed(error.localizedDescription)
            }
        }
    }
}

private enum Picking: String, Identifiable {
    case from, to, category
    var id: String { rawValue }
}

private struct EntryEditor: View {
    let api: Api
    let books: Books
    let groups: [PickGroup]
    let onSaved: () -> Void

    @State private var kind = Kind.expense
    @State private var amount = ""
    @State private var from: String?
    @State private var to: String?
    @State private var category: String?
    @State private var date = Date()
    @State private var payee = ""
    @State private var note = ""
    @State private var picking: Picking?
    @State private var saving = false
    @State private var problem: String?

    private var crossing: String? { crossingCategoryGroup(kind, from: from, to: to, groups) }
    private var bareTo: Bool { kind == .expense && noCategory(kind, account: from, groups) }
    private var bareFrom: Bool { kind == .income && noCategory(kind, account: to, groups) }

    var body: some View {
        Form {
            Section {
                Picker("Kind", selection: $kind) {
                    ForEach(Kind.allCases) { Text($0.label).tag($0) }
                }
                .pickerStyle(.segmented)
                .onChange(of: kind) { _, k in
                    from = keep(from, fromSide(k))
                    to = keep(to, toSide(k))
                    category = nil
                }
                HStack {
                    if books.currency == "INR" { Text("₹").font(.figure(24)).foregroundStyle(Tokens.muted) }
                    TextField("Amount", text: $amount)
                        .font(.figure(24))
                        .keyboardType(.decimalPad)
                        .onChange(of: amount) { _, typed in
                            let clean = cleanAmount(typed, places: 2)
                            if clean != typed { amount = clean }
                        }
                }
            }
            Section {
                if !bareFrom { choice(fromSide(kind).title, from, .from) }
                if !bareTo { choice(toSide(kind).title, to, .to) }
                if bareTo || bareFrom {
                    Text("Stays outside the budget, so it takes no category.").font(.footnote).foregroundStyle(Tokens.muted)
                }
                if let crossing {
                    choice(crossing == spendingGroup ? "Spent on (leaves the budget)" : "Earned as (comes into the budget)",
                           category, .category)
                }
                DatePicker("Date", selection: $date, displayedComponents: .date)
            }
            Section {
                TextField("Payee", text: $payee)
                TextField("Note", text: $note, axis: .vertical)
            }
            if let problem {
                Text(problem).foregroundStyle(Tokens.danger)
            }
            Button(action: save) {
                Text(saving ? "Saving…" : "Save").font(.headline).frame(maxWidth: .infinity).padding(.vertical, 4)
            }
            .buttonStyle(.glassProminent)
            .controlSize(.large)
            .disabled(saving)
            .listRowBackground(Color.clear)
            .listRowInsets(EdgeInsets())
        }
        .scrollContentBackground(.hidden)
        .onAppear { if let day = Day(books.today) { date = day.localDate } }
        .sheet(item: $picking) { which in
            PickerSheet(groups: shown(which), books: books) { id in
                switch which {
                case .from: from = id; category = nil
                case .to: to = id; category = nil
                case .category: category = id
                }
                picking = nil
            }
        }
    }

    /// A choice stays only while the kind still offers it.
    private func keep(_ choice: String?, _ spec: SideSpec) -> String? {
        guard let choice, offered(spec, groups).contains(where: { g in g.options.contains { $0.id == choice } }) else { return nil }
        return choice
    }

    private func shown(_ which: Picking) -> [PickGroup] {
        switch which {
        case .from: return offered(fromSide(kind), groups)
        case .to: return offered(toSide(kind), groups)
        case .category: return groups.filter { $0.title == crossing }
        }
    }

    private func choice(_ title: String, _ id: String?, _ which: Picking) -> some View {
        Button { picking = which } label: {
            HStack {
                Text(title).foregroundStyle(Tokens.muted)
                Spacer()
                Text(optionOf(id, groups)?.label ?? "Choose").foregroundStyle(id == nil ? Tokens.faint : Tokens.text)
            }
        }
    }

    private func save() {
        switch draft(kind, amount: amount, from: from, to: to, category: category, groups) {
        case .missing(let what):
            problem = what
        case .ready(let rows):
            problem = nil
            saving = true
            let form = EntryForm(
                kind: kind.rawValue,
                date: Day(local: date).iso,
                payee: payee.trimmingCharacters(in: .whitespaces).isEmpty ? nil : payee.trimmingCharacters(in: .whitespaces),
                comment: note.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                    ? nil : note.trimmingCharacters(in: .whitespacesAndNewlines),
                rows: rows)
            Task {
                do {
                    _ = try await api.save(form)
                    amount = ""; payee = ""; note = ""; category = nil
                    onSaved()
                } catch {
                    problem = error.localizedDescription
                }
                saving = false
            }
        }
    }
}

/// The groups of a side, in a sheet: accounts by type with their balances, or categories.
private struct PickerSheet: View {
    let groups: [PickGroup]
    let books: Books
    let onPick: (String) -> Void

    var body: some View {
        NavigationStack {
            List {
                if groups.isEmpty {
                    Text("Nothing to choose yet: add one in finode first.").foregroundStyle(Tokens.muted)
                }
                ForEach(groups, id: \.title) { group in
                    Section(group.title) {
                        ForEach(group.options) { option in
                            Button { onPick(option.id) } label: {
                                HStack {
                                    Text(option.label).foregroundStyle(Tokens.text)
                                    Spacer()
                                    if let balance = option.balance {
                                        Text(formatMoney(balance, books.grouping)).font(.figure(14)).foregroundStyle(Tokens.muted)
                                    }
                                }
                            }
                        }
                    }
                }
            }
            .navigationTitle("Choose")
            .navigationBarTitleDisplayMode(.inline)
        }
        .presentationDetents([.medium, .large])
    }
}
