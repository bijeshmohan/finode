import SwiftUI

/// What the + asks first (2026-12-13, the owner's choice): Income, Transfer or Expense, in a sheet, Expense nearest the
/// thumb. A pick opens the Add page in that kind's colour.
struct KindSheet: View {
    let onPick: (Kind) -> Void
    @Environment(\.colorScheme) private var scheme
    @Environment(\.dismiss) private var dismiss
    /// The sheet is as tall as what it holds (measured), so nothing hangs empty below Expense (Bijesh, 2026-12-13).
    @State private var height: CGFloat = 360

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            // As the mock-up: a short title and the round glass Close, the way iOS 26 sheets head themselves.
            HStack {
                Text("Add")
                    .font(.title3.weight(.bold))
                    .foregroundStyle(Tokens.text)
                    .accessibilityAddTraits(.isHeader)
                Spacer()
                Button { dismiss() } label: {
                    Image(systemName: "xmark")
                        .font(.body.weight(.semibold))
                        .foregroundStyle(Tokens.text)
                        .frame(width: 36, height: 36)
                }
                .buttonStyle(.plain)
                .glassEffect(.regular.interactive(), in: Circle())
                .accessibilityLabel("Close")
            }
            .padding(.bottom, 6)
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
                            Text(kind.hint).font(.subheadline).foregroundStyle(Tokens.muted)
                        }
                        Spacer(minLength: 8)
                    }
                    .padding(.horizontal, 14)
                    .padding(.vertical, 12)
                    .background(Tokens.surface2.opacity(0.6), in: RoundedRectangle(cornerRadius: 22, style: .continuous))
                    .contentShape(RoundedRectangle(cornerRadius: 22, style: .continuous))
                }
                .buttonStyle(.plain)
                .accessibilityLabel(kind.label)
                .accessibilityHint(kind.hint)
            }
        }
        .padding(.horizontal, 20)
        .padding(.top, 20)
        .padding(.bottom, 20)
        .fixedSize(horizontal: false, vertical: true)
        .onGeometryChange(for: CGFloat.self) { proxy in proxy.size.height } action: { height = $0 }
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
                            .font(.system(size: 26, weight: .medium))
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
