import SwiftUI

/// The Add screen: a kind, an amount, where it came from and went, a day, a payee and a note; one Save.
struct AddScreen: View {
    let api: Api
    let books: Books
    /// An entry to change, or none for a new one.
    var editId: String? = nil
    /// A new entry started from somewhere (Pay bill: pay and amount).
    var ask: [String: String] = [:]
    let onSaved: () -> Void
    @State private var form: Load<EntryFormView> = .loading
    @State private var attempt = 0

    var body: some View {
        NavigationStack {
            Group {
                switch form {
                case .loading: ProgressView()
                case .failed(let message): LoadError(message: message) { attempt += 1 }
                case .loaded(let view): editor(view)
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(Tokens.bg)
            .navigationTitle(editId == nil ? "New entry" : "Edit entry")
        }
        .task(id: attempt) {
            do {
                form = .loaded(try await api.entryForm(transactionId: editId, ask: ask))
            } catch {
                form = .failed(error.localizedDescription)
            }
        }
    }
}

extension AddScreen {
    @ViewBuilder fileprivate func editor(_ view: EntryFormView) -> some View {
        if let editId {
            switch editStart(view) {
            case .ready(let kind, let amount, let from, let to, let category, let lines):
                EntryEditor(api: api, books: books, groups: view.groups, editId: editId,
                            start: EntryStart(kind: kind, amount: amount, from: from, to: to, category: category, lines: lines,
                                              date: view.date, payee: view.payee ?? "", note: view.comment ?? "",
                                              tags: (view.tags ?? []).joined(separator: ", ")),
                            onSaved: onSaved)
            case .elsewhere(let why):
                ContentUnavailableView {
                    Label("Edit this entry on the web", systemImage: "globe")
                } description: {
                    Text(why == "person" ? "This entry is done with a person. Change it from their page: undo it there and record it again."
                         : why == "shared" ? "This bill is shared with people. Change it in finode on the web for now."
                         : "This entry has more lines than this screen shows. Change it in finode on the web.")
                }
            }
        } else if case .ready(let kind, let amount, let from, let to, let category, _) = newStart(view) {
            EntryEditor(api: api, books: books, groups: view.groups,
                        start: EntryStart(kind: kind, amount: amount, from: from, to: to, category: category, lines: nil,
                                          date: view.date, payee: view.payee ?? "", note: view.comment ?? "",
                                          tags: (view.tags ?? []).joined(separator: ", ")),
                        onSaved: onSaved)
        } else {
            EntryEditor(api: api, books: books, groups: view.groups, onSaved: onSaved)
        }
    }
}

/// What an edited entry starts as.
private struct EntryStart {
    let kind: Kind
    let amount: String
    let from: String?
    let to: String?
    let category: String?
    let lines: [SplitLine]?
    let date: String
    let payee: String
    let note: String
    let tags: String
}

private enum Picking: String, Identifiable {
    case from, to, category
    var id: String { rawValue }
}

private struct EntryEditor: View {
    let api: Api
    let books: Books
    let groups: [PickGroup]
    var editId: String? = nil
    let onSaved: () -> Void
    private let startDate: String?

    init(api: Api, books: Books, groups: [PickGroup], editId: String? = nil, start: EntryStart? = nil, onSaved: @escaping () -> Void) {
        self.api = api
        self.books = books
        self.groups = groups
        self.editId = editId
        self.onSaved = onSaved
        startDate = start?.date
        if let start {
            _kind = State(initialValue: start.kind)
            _amount = State(initialValue: start.amount)
            _from = State(initialValue: start.from)
            _to = State(initialValue: start.to)
            _category = State(initialValue: start.category)
            _payee = State(initialValue: start.payee)
            _note = State(initialValue: start.note)
            _tags = State(initialValue: start.tags)
            if let lines = start.lines {
                _mode = State(initialValue: "lines")
                _lines = State(initialValue: lines + Array(repeating: SplitLine(), count: max(0, 2 - lines.count)))
            }
        }
    }

    @State private var kind = Kind.expense
    @State private var amount = ""
    @State private var from: String?
    @State private var to: String?
    @State private var category: String?
    @State private var date = Date()
    @State private var payee = ""
    @State private var note = ""
    @State private var tags = ""
    @State private var repeatChoice = RepeatChoice.never
    @State private var picking: Picking?
    @State private var saving = false
    @State private var problem: String?
    // One category, a split across several ("lines"), or a bill shared equally with people ("people").
    @State private var mode = "one"
    @State private var lines = [SplitLine(), SplitLine()]
    @State private var people: [String] = []
    @State private var preview: SharePreview?
    @State private var method = SplitMethod.equal
    @State private var values: [String: String] = [:]
    @State private var mine = ""
    @State private var previewNote: String?

    // Sharing a bill is for a new entry; a shared bill is edited on the web.
    private var peopleGroup: PickGroup? { editId == nil ? groups.first { $0.title == "People" } : nil }
    private var canSplit: Bool { kind == .expense && !bareTo }
    private var canShare: Bool { peopleGroup != nil && (canSplit || (kind == .income && !bareFrom)) }
    private var shown: String {
        if mode == "lines" && canSplit { return "lines" }
        if mode == "people" && canShare { return "people" }
        return "one"
    }
    private var draftShare: ShareDraft {
        shareDraft(kind, amount: amount, from: from, to: to, people: people, method: method, values: values, mine: mine)
    }
    private var previewKey: String {
        guard shown == "people", case .ready(let share) = draftShare else { return "none" }
        return "\(amount)|\(share)"
    }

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
                    mode = "one"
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
                if canSplit || canShare {
                    Picker("How", selection: $mode) {
                        Text("One").tag("one")
                        if canSplit { Text("Split").tag("lines") }
                        if canShare { Text("Share").tag("people") }
                    }
                    .pickerStyle(.segmented)
                }
                if !bareTo && shown != "lines" { choice(toSide(kind).title, to, .to) }
                if bareTo || bareFrom {
                    Text("Stays outside the budget, so it takes no category.").font(.footnote).foregroundStyle(Tokens.muted)
                }
                if let crossing {
                    choice(crossing == spendingGroup ? "Spent on (leaves the budget)" : "Earned as (comes into the budget)",
                           category, .category)
                }
                DatePicker("Date", selection: $date, displayedComponents: .date)
            }
            splitSections
            Section {
                TextField("Payee", text: $payee)
                TextField("Note", text: $note, axis: .vertical)
                TextField("Tags, parted by commas", text: $tags)
                    .textInputAutocapitalization(.never)
                // A new entry can repeat: it is saved as a recurring rule from its day, which records this one too.
                if editId == nil && shown != "people" {
                    Picker("Repeat", selection: $repeatChoice) {
                        ForEach(RepeatChoice.allCases) { Text($0.label).tag($0) }
                    }
                }
            }
            if let problem {
                Text(problem).foregroundStyle(Tokens.danger)
            }
            Button(action: save) {
                Text(saving ? "Saving…" : editId == nil ? "Save" : "Save changes").font(.headline).frame(maxWidth: .infinity).padding(.vertical, 4)
            }
            .buttonStyle(.glassProminent)
            .controlSize(.large)
            .disabled(saving)
            .listRowBackground(Color.clear)
            .listRowInsets(EdgeInsets())
        }
        .scrollContentBackground(.hidden)
        .onAppear { if let day = Day(startDate ?? books.today) { date = day.localDate } }
        .task(id: previewKey) { await askPreview() }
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

    /// The split's category lines, or who shares the bill and what each share comes to.
    @ViewBuilder private var splitSections: some View {
        if shown == "lines" {
            Section {
                ForEach($lines) { $line in
                    HStack {
                        PickRow(title: "Category", groups: offered(toSide(kind), groups), books: books, selection: $line.category)
                            .buttonStyle(.borderless)
                        TextField("Amount", text: $line.amount)
                            .keyboardType(.decimalPad)
                            .font(.figure(16))
                            .multilineTextAlignment(.trailing)
                            .frame(width: 110)
                            .onChange(of: line.amount) { _, typed in
                                let clean = cleanAmount(typed, places: 2)
                                if clean != typed { line.amount = clean }
                            }
                    }
                }
                .onDelete { offsets in if lines.count > 2 { lines.remove(atOffsets: offsets) } }
                Button("Add a line") { lines.append(SplitLine()) }
            } footer: {
                let left = leftToAllocate(amount, lines)
                Text(left == "0" ? "All allocated" : "Left " + formatMoney(left, books.grouping))
                    .foregroundStyle(left.hasPrefix("-") ? Tokens.danger : Tokens.muted)
            }
        }
        if shown == "people", let peopleGroup {
            Section {
                PeopleRow(options: peopleGroup.options, chosen: $people)
                if kind == .expense {
                    Picker("Shared", selection: $method) {
                        ForEach(SplitMethod.allCases) { Text($0.label).tag($0) }
                    }
                    .pickerStyle(.segmented)
                }
                if kind == .income || method != .equal {
                    let names = Dictionary(uniqueKeysWithValues: peopleGroup.options.map { ($0.id, $0.label) })
                    if kind == .expense { valueRow("You", text: $mine) }
                    ForEach(people, id: \.self) { id in
                        valueRow(names[id] ?? "", text: Binding(get: { values[id] ?? "" }, set: { values[id] = $0 }))
                    }
                }
                if let expense = preview?.expense {
                    ForEach(Array(expense.shares.enumerated()), id: \.offset) { _, line in
                        previewLine(line.isSelf ? "Your share" : line.name, line.shareAmount, strong: line.isSelf)
                    }
                }
                if let income = preview?.income {
                    previewLine("Your income", income.yourIncome, strong: true)
                    ForEach(Array(income.theirs.enumerated()), id: \.offset) { _, part in previewLine(part.name, part.amount, strong: false) }
                }
            } footer: {
                Text(shareFooter)
            }
        }
    }

    private var shareFooter: String {
        if preview?.expense != nil { return "You paid all of it; the others owe you their shares." }
        if preview?.income != nil { return "You received all of it; you owe the others their parts." }
        if let previewNote { return previewNote }
        if case .missing(let what) = draftShare, !people.isEmpty { return what }
        if kind == .income { return "Share an income you received with the people you choose." }
        return method == .equal ? "Share the bill equally with the people you choose." : method.hint
    }

    private func valueRow(_ name: String, text: Binding<String>) -> some View {
        HStack {
            Text(name)
            Spacer()
            TextField(kind == .income ? "Amount" : method == .percentage ? "%" : method == .shares ? "Shares" : "Amount", text: text)
                .keyboardType(.decimalPad)
                .font(.figure(16))
                .multilineTextAlignment(.trailing)
                .frame(width: 110)
                .onChange(of: text.wrappedValue) { _, typed in
                    let clean = cleanAmount(typed, places: 2)
                    if clean != typed { text.wrappedValue = clean }
                }
        }
    }

    private func previewLine(_ label: String, _ amount: String, strong: Bool) -> some View {
        HStack {
            Text(label).foregroundStyle(strong ? Tokens.text : Tokens.muted)
            Spacer()
            Text(formatMoney(amount, books.grouping)).font(.figure(15))
        }
    }

    /// What sharing the bill or income would do, as the server works it out, once there is enough to ask about.
    private func askPreview() async {
        preview = nil
        previewNote = nil
        guard shown == "people", case .ready(let share) = draftShare else { return }
        try? await Task.sleep(for: .milliseconds(400))
        if Task.isCancelled { return }
        let ask = SharePreviewAsk(total: amount, date: Day(local: date).iso, payee: payee.trimmingCharacters(in: .whitespaces), share: share)
        do {
            preview = try await api.sharePreview(ask)
        } catch {
            if !Task.isCancelled { previewNote = error.localizedDescription }
        }
    }

    private func saveShared() {
        let share: Share
        switch draftShare {
        case .missing(let what): problem = what; return
        case .ready(let ready): share = ready
        }
        problem = nil
        saving = true
        let payeeText = payee.trimmingCharacters(in: .whitespaces)
        let noteText = note.trimmingCharacters(in: .whitespacesAndNewlines)
        let form = EntryForm(kind: kind.rawValue, date: Day(local: date).iso, payee: payeeText.isEmpty ? nil : payeeText,
                             comment: noteText.isEmpty ? nil : noteText, tags: tagsOf(tags), total: amount, share: share)
        Task {
            do {
                _ = try await api.save(form)
                amount = ""; payee = ""; note = ""; tags = ""; people = []; values = [:]; mine = ""
                onSaved()
            } catch {
                problem = error.localizedDescription
            }
            saving = false
        }
    }

    private func save() {
        if shown == "people" { return saveShared() }
        let ready = shown == "lines" ? splitDraft(amount, from: from, lines)
            : draft(kind, amount: amount, from: from, to: to, category: category, groups)
        switch ready {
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
                rows: rows,
                tags: tagsOf(tags))
            let frequency = repeatChoice.frequency
            Task {
                do {
                    if let editId {
                        _ = try await api.update(editId, form)
                    } else if let frequency {
                        try await api.saveRecurring(RecurringForm(
                            payee: form.payee ?? "", comment: form.comment ?? "", tags: form.tags, rows: rows,
                            frequency: frequency, startDate: form.date))
                    } else {
                        _ = try await api.save(form)
                    }
                    amount = ""; payee = ""; note = ""; tags = ""; repeatChoice = .never; category = nil; lines = [SplitLine(), SplitLine()]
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
struct PickerSheet: View {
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

/// Who shares a bill: the person's own list, each ticked on or off.
private struct PeopleRow: View {
    let options: [PickOption]
    @Binding var chosen: [String]
    @State private var open = false

    var body: some View {
        let names = options.filter { chosen.contains($0.id) }.map(\.label).joined(separator: ", ")
        Button { open = true } label: {
            HStack {
                Text("Shared with").foregroundStyle(Tokens.muted)
                Spacer()
                Text(names.isEmpty ? "Choose" : names).foregroundStyle(names.isEmpty ? Tokens.faint : Tokens.text).lineLimit(1)
            }
        }
        .sheet(isPresented: $open) {
            NavigationStack {
                List(options) { option in
                    let on = chosen.contains(option.id)
                    Button {
                        if on { chosen.removeAll { $0 == option.id } } else { chosen.append(option.id) }
                    } label: {
                        HStack {
                            Image(systemName: on ? "checkmark.circle.fill" : "circle").foregroundStyle(on ? Tokens.text : Tokens.faint)
                            Text(option.label).foregroundStyle(Tokens.text)
                        }
                    }
                }
                .navigationTitle("Shared with")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .confirmationAction) {
                        Button { open = false } label: { Image(systemName: "checkmark") }
                            .buttonStyle(.glassProminent)
                            .accessibilityLabel("Done")
                    }
                }
            }
            .presentationDetents([.medium, .large])
        }
    }
}
