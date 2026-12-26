import SwiftUI

/// What the + asks first (2026-12-13, the owner's choice): Income, Transfer or Expense, in a sheet, Expense nearest the
/// thumb. A pick opens the Add page of that kind.
struct KindSheet: View {
    let onPick: (Kind) -> Void
    @Environment(\.dismiss) private var dismiss
    /// The sheet is as tall as its bar and list (measured), so nothing hangs empty below Expense (Bijesh, 2026-12-13).
    @State private var height: CGFloat = 360

    var body: some View {
        NavigationStack {
            List([Kind.income, .transfer, .expense]) { kind in
                Button { onPick(kind) } label: {
                    HStack(spacing: 14) {
                        KindDot(kind: kind, size: 40)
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
