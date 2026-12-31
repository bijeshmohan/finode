import SwiftUI

/// Who shares an entry: the split sheet, or before the first person the way to add them (2026-12-27, mock-ups in project
/// files empty-places/). Whoever is added there is ticked right away.
struct WhoSharesSheet: View {
    let api: Api
    let books: Books
    let contacts: [PickOption]
    /// A bill is split here; an income has a sheet of its own, which the record page opens once there is someone.
    let bill: Bool
    let total: String
    let date: String
    let split: BillSplit
    let added: () -> Void
    let onDone: (BillSplit) -> Void
    @State private var adding = false
    @State private var began = false
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        Group {
            if bill, !contacts.isEmpty {
                BillSplitSheet(api: api, books: books, contacts: contacts, total: total, date: date,
                               split: began ? BillSplit(contacts: contacts.map(\.id)) : split, onDone: onDone)
            } else {
                nobody
            }
        }
        // Over whichever of the two shows, so that the form closes by itself when the split takes the page's place.
        .sheet(isPresented: $adding) {
            ContactFormSheet(api: api, books: books, contact: nil) {
                began = true
                added()
            }
        }
    }

    private var nobody: some View {
        NavigationStack {
            EmptyPage(symbol: "person.2", title: "No contacts yet",
                      text: "Add who you share this with, and finode works out who owes what.") {
                Button("Add contact") { adding = true }.buttonStyle(.inkProminent)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(Tokens.bg.ignoresSafeArea())
            .navigationTitle(total.isEmpty ? "Split" : "Split \(withCurrency(formatMoney(total, books.grouping), books.currency))")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }.accessibilityLabel("Close")
                }
            }
        }
        .presentationDetents([.medium, .large])
    }
}

/// Who shares a bill you paid, and how (2026-12-22, mock-up split-flow/ios.png). You are always in it; tick the others.
/// It says only that: what the bill was paid from and what your share was for are the page's own rows. Every figure is the server's (the share preview). Done keeps it, ✕ leaves it as it was.
struct BillSplitSheet: View {
    let api: Api
    let books: Books
    let contacts: [PickOption]
    /// The bill, as typed; empty while there is none.
    let total: String
    let date: String
    let onDone: (BillSplit) -> Void
    @State private var split: BillSplit
    /// Whose box has the number pad: a person's id, or "" for you.
    @FocusState private var typing: String?
    @State private var preview: ExpensePreview?
    @State private var note: String?
    @Environment(\.dismiss) private var dismiss

    init(api: Api, books: Books, contacts: [PickOption], total: String, date: String, split: BillSplit,
         onDone: @escaping (BillSplit) -> Void) {
        self.api = api
        self.books = books
        self.contacts = contacts
        self.total = total
        self.date = date
        self.onDone = onDone
        _split = State(initialValue: split)
    }

    private var valued: Bool { split.method != .equal }

    var body: some View {
        NavigationStack {
            VStack(spacing: 12) {
                Picker("How it is split", selection: Binding(get: { split.method }, set: { choose($0) })) {
                    ForEach(SplitMethod.allCases) { Text($0.label).tag($0) }
                }
                .pickerStyle(.segmented)
                .padding(.horizontal, 16)
                list
                summary.padding(.horizontal, 20)
            }
            .padding(.bottom, 12)
            .background(Tokens.bg.ignoresSafeArea())
            .navigationTitle(total.isEmpty ? "Split" : "Split \(money(total))")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }.accessibilityLabel("Close")
                }
                // The number pad has no key of its own to put it away.
                ToolbarItemGroup(placement: .keyboard) {
                    Spacer()
                    Button("Hide keyboard", systemImage: "keyboard.chevron.compact.down") { typing = nil }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") {
                        onDone(split)
                        dismiss()
                    }
                    .buttonStyle(.inkProminent)
                }
            }
        }
        .presentationDetents(valued ? [.large] : [.medium, .large])
        .sensoryFeedback(.selection, trigger: split.contacts)
        .task(id: split) { await ask() }
    }

    private var list: some View {
        List {
            row(id: "", name: "You", on: true)
                .listRowBackground(Tokens.surface)
            ForEach(contacts, id: \.id) { p in row(id: p.id, name: p.label, on: split.contacts.contains(p.id)) }
                .listRowBackground(Tokens.surface)
        }
        .listStyle(.insetGrouped)
        .scrollContentBackground(.hidden)
        .contentMargins(.vertical, 0, for: .scrollContent)
        .scrollBounceBehavior(.basedOnSize)
    }

    private func row(id: String, name: String, on: Bool) -> some View {
        HStack(spacing: 12) {
            Button { tick(id) } label: {
                HStack(spacing: 12) {
                    Image(systemName: on ? "checkmark.circle.fill" : "circle")
                        .font(.title3)
                        .foregroundStyle(id.isEmpty ? Tokens.muted : on ? Tokens.tints["blue"]?.1 ?? Tokens.text : Tokens.faint)
                    Text(name).font(.body).foregroundStyle(Tokens.text).lineLimit(1)
                    Spacer(minLength: 4)
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .allowsHitTesting(!id.isEmpty)
            .accessibilityAddTraits(on ? .isSelected : [])
            if on { figure(id, name) }
        }
    }

    /// The end of a row: what the share comes to, and, when shares are typed, its box.
    @ViewBuilder private func figure(_ id: String, _ name: String) -> some View {
        if let part = part(id), split.method != .exact {
            Text(money(part)).font(.figure(valued ? .footnote : .callout, weight: valued ? .regular : .semibold))
                .foregroundStyle(valued ? Tokens.muted : Tokens.text)
        }
        if valued {
            let text = Binding(get: { id.isEmpty ? split.mine : split.values[id] ?? "" },
                               set: { if id.isEmpty { split.mine = $0 } else { split.values[id] = $0 } })
            AmountField(amount: text, books: books, label: id.isEmpty ? "Your share" : "\(name)'s share",
                        places: split.method == .exact ? nil : 2, placeholder: "0")
                .font(.figure(.callout, weight: .semibold))
                .multilineTextAlignment(.trailing)
                .focused($typing, equals: id)
                .frame(width: 92, height: 36)
                .padding(.horizontal, 10)
                .background(Tokens.surface2, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
        }
    }

    private var summary: some View {
        VStack(spacing: 4) {
            if let preview {
                let names = contacts.filter { split.contacts.contains($0.id) }.map(\.label)
                line("Your share", preview.userShare)
                line("\(namesOf(names)) \(names.count == 1 ? "owes" : "owe") you", preview.othersOwe)
            } else if let note {
                Text(note).font(.footnote).foregroundStyle(Tokens.muted).frame(maxWidth: .infinity, alignment: .leading)
            }
        }
        .frame(minHeight: 44, alignment: .top)
    }

    private func line(_ label: String, _ amount: String) -> some View {
        HStack {
            Text(label).font(.subheadline).foregroundStyle(Tokens.muted)
            Spacer()
            Text(money(amount)).font(.figure(.subheadline, weight: .semibold)).foregroundStyle(Tokens.text)
        }
    }

    private func part(_ id: String) -> String? {
        preview?.shares.first { id.isEmpty ? $0.isSelf : $0.contactId == id }?.shareAmount
    }

    private func money(_ amount: String) -> String { withCurrency(formatMoney(amount, books.grouping), books.currency) }

    private func choose(_ method: SplitMethod) {
        split.use(method)
        typing = nil
    }

    private func tick(_ id: String) {
        split.toggle(id)
        typing = valued && split.contacts.contains(id) ? id : nil
    }

    /// The shares, once there is enough to ask about.
    private func ask() async {
        preview = nil
        note = nil
        switch billShare(total, split) {
        case .missing(let what):
            if !split.contacts.isEmpty { note = what }
        case .ready(let share):
            if valued { try? await Task.sleep(for: .milliseconds(300)) }
            if Task.isCancelled { return }
            do {
                preview = try await api.sharePreview(SharePreviewAsk(total: total, date: date, payee: "", share: share)).expense
            } catch {
                if !Task.isCancelled { note = error.localizedDescription }
            }
        }
    }
}
