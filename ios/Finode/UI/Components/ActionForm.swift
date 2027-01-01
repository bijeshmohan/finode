import SwiftUI

// What every sheet that changes something is made of. Every rule stays on the server: a sheet sends what was typed and
// shows the server's refusal in its own words.

/// A sheet's form: its fields, the server's refusal, and one full-width Liquid Glass button at the end.
struct ActionForm<Content: View>: View {
    let title: String
    let button: String
    /// What is still missing, checked before anything is sent.
    let check: () -> String?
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
            .buttonStyle(.inkProminent)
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

/// An amount as it is typed: digits and one point, no more decimals than the currency has.
struct AmountRow: View {
    let title: String
    @Binding var amount: String
    let books: Books

    var body: some View {
        TextField(title, text: $amount)
            .font(.figure(.title3))
            .keyboardType(amountPad(books.places))
            .onChange(of: amount) { _, typed in
                let clean = cleanAmount(typed, places: books.places)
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

/// The number pad for an amount: without a point where the currency has no decimals.
func amountPad(_ places: Int) -> UIKeyboardType { places == 0 ? .numberPad : .decimalPad }

/// An amount as a sheet starts it: the figure without its sign, or empty for nothing.
func startAmount(_ value: String, places: Int) -> String {
    let clean = cleanAmount(value.replacingOccurrences(of: "-", with: "").replacingOccurrences(of: minus, with: ""), places: places)
    return clean.contains(where: { ("1"..."9").contains($0) }) ? clean : ""
}
