import SwiftUI

/// What the + asks first (2026-12-13, the owner's choice): Income, Transfer or Expense, in a sheet, Expense nearest the
/// thumb. A pick opens the Add page in that kind's colour.
struct KindSheet: View {
    let onPick: (Kind) -> Void
    @Environment(\.colorScheme) private var scheme
    @Environment(\.dismiss) private var dismiss
    /// The sheet is as tall as its bar and list (measured), so nothing hangs empty below Expense (Bijesh, 2026-12-13).
    @State private var height: CGFloat = 360

    var body: some View {
        NavigationStack {
            List([Kind.income, .transfer, .expense]) { kind in
                let paint = kind.paint(dark: scheme == .dark)
                Button { onPick(kind) } label: {
                    HStack(spacing: 14) {
                        Image(systemName: kind.symbol)
                            .font(.body.weight(.semibold))
                            .foregroundStyle(paint.dotInk)
                            .frame(width: 40, height: 40)
                            .background(paint.dot, in: Circle())
                        VStack(alignment: .leading, spacing: 2) {
                            Text(kind.label).font(.headline).foregroundStyle(Tokens.text)
                            Text(kind.hint).font(.subheadline).foregroundStyle(Tokens.muted)
                        }
                    }
                    .padding(.vertical, 2)
                }
                .accessibilityLabel(kind.label)
                .accessibilityHint(kind.hint)
            }
            .listStyle(.insetGrouped)
            .contentMargins(.top, 8, for: .scrollContent)
            .contentMargins(.bottom, 16, for: .scrollContent)
            .scrollBounceBehavior(.basedOnSize)
            .onScrollGeometryChange(for: CGFloat.self) { $0.contentSize.height + $0.contentInsets.top } action: { _, tall in
                if tall > 0 { height = tall }
            }
            .navigationTitle("Add")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }.accessibilityLabel("Close")
                }
            }
        }
        .presentationDetents([.height(height)])
        .presentationDragIndicator(.hidden)
    }
}

/// finode's own keypad for the amount on the Add page (2026-12-13): the digits, a decimal point and delete, drawn in
/// the page's ink. It keeps the amount to two decimal places, as the field did. Its keys give way where the screen is short.
struct Keypad: View {
    @Binding var amount: String
    let paint: KindPaint

    private let keys = [["1", "2", "3"], ["4", "5", "6"], ["7", "8", "9"], [".", "0", "⌫"]]

    var body: some View {
        VStack(spacing: 6) {
            ForEach(keys, id: \.self) { row in
                HStack(spacing: 8) {
                    ForEach(row, id: \.self) { key in
                        Button { press(key) } label: {
                            Group {
                                if key == "⌫" { Image(systemName: "delete.left") } else { Text(key) }
                            }
                            .font(.title.weight(.medium))
                            .lineLimit(1)
                            .minimumScaleFactor(0.5)
                            .foregroundStyle(paint.ink)
                            .frame(maxWidth: .infinity, minHeight: 36, maxHeight: 52)
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel(key == "⌫" ? "Delete a digit" : key == "." ? "Decimal point" : key)
                    }
                }
            }
        }
        .sensoryFeedback(.selection, trigger: amount)
    }

    private func press(_ key: String) {
        if key == "⌫" {
            if !amount.isEmpty { amount.removeLast() }
            return
        }
        let typed = amount == "0" && key != "." ? key : amount + key
        let clean = cleanAmount(typed, places: 2)
        if clean.count <= 13 { amount = clean }
    }
}
