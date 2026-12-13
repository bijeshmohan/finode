import SwiftUI

/// What the + asks first (2026-12-13, the owner's choice): Income, Transfer or Expense, in a sheet, Expense nearest the
/// thumb. A pick opens the Add page in that kind's colour.
struct KindSheet: View {
    let onPick: (Kind) -> Void
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("What are you adding?")
                .font(.title3.weight(.bold))
                .foregroundStyle(Tokens.text)
                .padding(.bottom, 4)
            ForEach([Kind.income, .transfer, .expense]) { kind in
                let paint = kind.paint(dark: scheme == .dark)
                Button { onPick(kind) } label: {
                    HStack(spacing: 14) {
                        Image(systemName: kind.symbol)
                            .font(.body.weight(.semibold))
                            .foregroundStyle(paint.dotInk)
                            .frame(width: 44, height: 44)
                            .background(paint.dot, in: Circle())
                        VStack(alignment: .leading, spacing: 2) {
                            Text(kind.label).font(.headline).foregroundStyle(Tokens.text)
                            Text(kind.hint).font(.footnote).foregroundStyle(Tokens.muted)
                        }
                        Spacer()
                        Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(Tokens.faint)
                    }
                    .padding(12)
                    .background(Tokens.surface2.opacity(0.6), in: RoundedRectangle(cornerRadius: 20, style: .continuous))
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(kind.label)
            }
        }
        .padding(.horizontal, 20)
        .padding(.top, 24)
        .frame(maxHeight: .infinity, alignment: .top)
        .presentationDetents([.height(330)])
        .presentationDragIndicator(.visible)
    }
}

/// finode's own keypad for the amount on the Add page (2026-12-13): the digits, a decimal point and delete, drawn in
/// the page's ink. It keeps the amount to two decimal places, as the field did.
struct Keypad: View {
    @Binding var amount: String
    let paint: KindPaint

    private let keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", ".", "0", "⌫"]

    var body: some View {
        LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 8), count: 3), spacing: 6) {
            ForEach(keys, id: \.self) { key in
                Button { press(key) } label: {
                    Group {
                        if key == "⌫" { Image(systemName: "delete.left") } else { Text(key) }
                    }
                    .font(.system(size: 26, weight: .medium))
                    .foregroundStyle(paint.ink)
                    .frame(maxWidth: .infinity, minHeight: 52)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(key == "⌫" ? "Delete a digit" : key == "." ? "Decimal point" : key)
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
