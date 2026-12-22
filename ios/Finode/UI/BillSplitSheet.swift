import SwiftUI

/// Who shares a bill you paid, and how (2026-12-22, mock-up split-flow/ios.png). You are always in it; tick the others.
/// It says only that: what the bill was paid from is the page's own "Paid from", and what your share was for is said
/// later on the entry's page. Every figure is the server's (the share preview). Done keeps it, ✕ leaves it as it was.
struct BillSplitSheet: View {
    let api: Api
    let books: Books
    let people: [PickOption]
    /// The bill, as typed; empty while there is none.
    let total: String
    let date: String
    let onDone: (BillSplit) -> Void
    @State private var split: BillSplit
    /// Whose box the keypad types into: a person's id, or "" for you.
    @State private var typing = ""
    @State private var preview: ExpensePreview?
    @State private var note: String?
    @Environment(\.dismiss) private var dismiss
    @Environment(\.colorScheme) private var scheme

    init(api: Api, books: Books, people: [PickOption], total: String, date: String, split: BillSplit,
         onDone: @escaping (BillSplit) -> Void) {
        self.api = api
        self.books = books
        self.people = people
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
                ScrollView { list }
                    .scrollBounceBehavior(.basedOnSize)
                summary
                if valued { Keypad(amount: typed, paint: paper) }
            }
            .padding(.horizontal, 16)
            .padding(.bottom, 12)
            .background(Tokens.surface.ignoresSafeArea())
            .navigationTitle(total.isEmpty ? "Split" : "Split \(money(total))")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }.accessibilityLabel("Close")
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
        .sensoryFeedback(.selection, trigger: split.people)
        .task(id: split) { await ask() }
    }

    private var list: some View {
        VStack(spacing: 0) {
            row(id: "", name: "You", on: true)
            ForEach(people, id: \.id) { p in
                Divider().padding(.leading, 50)
                row(id: p.id, name: p.label, on: split.people.contains(p.id))
            }
        }
        .background(Tokens.surface2, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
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
        .padding(.horizontal, 14)
        .frame(minHeight: 52)
    }

    /// The end of a row: what the share comes to, and, when shares are typed, its box.
    @ViewBuilder private func figure(_ id: String, _ name: String) -> some View {
        if let part = part(id), split.method != .exact {
            Text(money(part)).font(.figure(valued ? 14 : 16, weight: valued ? .regular : .semibold))
                .foregroundStyle(valued ? Tokens.muted : Tokens.text)
        }
        if valued {
            let text = id.isEmpty ? split.mine : split.values[id] ?? ""
            Button { typing = id } label: {
                Text(text.isEmpty ? " " : split.method == .exact ? formatMoney(text, books.grouping) : text)
                    .font(.figure(16, weight: .semibold))
                    .foregroundStyle(Tokens.text)
                    .frame(width: 92, height: 36, alignment: .trailing)
                    .padding(.horizontal, 10)
                    .background(Tokens.surface, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
                    .overlay {
                        if typing == id {
                            RoundedRectangle(cornerRadius: 10, style: .continuous).strokeBorder(Tokens.text, lineWidth: 2)
                        }
                    }
            }
            .buttonStyle(.plain)
            .accessibilityLabel(id.isEmpty ? "Your share" : "\(name)'s share")
            .accessibilityValue(text)
        }
    }

    private var summary: some View {
        VStack(spacing: 4) {
            if let preview {
                let names = people.filter { split.people.contains($0.id) }.map(\.label)
                line("Your share", preview.userShare)
                line("\(namesOf(names)) \(names.count == 1 ? "owes" : "owe") you", preview.othersOwe)
            } else if let note {
                Text(note).font(.footnote).foregroundStyle(Tokens.muted).frame(maxWidth: .infinity, alignment: .leading)
            }
        }
        .frame(minHeight: 44, alignment: .top)
        .padding(.horizontal, 4)
    }

    private func line(_ label: String, _ amount: String) -> some View {
        HStack {
            Text(label).font(.subheadline).foregroundStyle(Tokens.muted)
            Spacer()
            Text(money(amount)).font(.figure(15, weight: .semibold)).foregroundStyle(Tokens.text)
        }
    }

    private func part(_ id: String) -> String? {
        preview?.shares.first { id.isEmpty ? $0.isSelf : $0.contactId == id }?.shareAmount
    }

    private func money(_ amount: String) -> String { withCurrency(formatMoney(amount, books.grouping), books.currency) }

    /// The keypad on the sheet's own paper.
    private var paper: KindPaint {
        KindPaint(page: Tokens.surface, ink: Tokens.text, button: Tokens.text, buttonInk: Tokens.surface, dot: Tokens.text,
                  dotInk: Tokens.surface, scheme: scheme)
    }

    private var typed: Binding<String> {
        Binding(get: { typing.isEmpty ? split.mine : split.values[typing] ?? "" },
                set: { if typing.isEmpty { split.mine = $0 } else { split.values[typing] = $0 } })
    }

    private func choose(_ method: SplitMethod) {
        split.use(method)
        typing = ""
    }

    private func tick(_ id: String) {
        split.toggle(id)
        typing = split.people.contains(id) ? id : ""
    }

    /// The shares as the server works them out, once there is enough to ask about.
    private func ask() async {
        preview = nil
        note = nil
        switch billShare(total, split) {
        case .missing(let what):
            if !split.people.isEmpty { note = what }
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
