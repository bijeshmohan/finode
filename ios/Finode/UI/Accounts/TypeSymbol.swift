import SwiftUI

/// The budget's colour and the rest's (the owner's choice, 2026-12-14): the blue tile ink for Cash and Credit, the slate
/// (grey) one for Reserve and Loan.
enum BudgetColour {
    static func of(_ inBudget: Bool) -> Color {
        (Tokens.tints[inBudget ? "blue" : "slate"] ?? (Tokens.text, Tokens.muted)).1
    }
}

/// An account type's SF Symbol, bare, in the budget's colour or the rest's. The server names the type by its icon in
/// the shared set (category-icons.json `types`); here each becomes the system's own symbol.
struct TypeSymbol: View {
    let icon: String
    let inBudget: Bool

    static func name(for icon: String) -> String {
        switch icon {
        case "banknote": "banknote"
        case "credit-card": "creditcard"
        case "trending-up": "chart.line.uptrend.xyaxis"
        case "landmark": "building.columns"
        default: "circle.dashed"
        }
    }

    /// The same by the type's name, as an account's page says it ("Reserve").
    static func name(ofType type: String) -> String {
        switch type {
        case "Credit": "creditcard"
        case "Reserve": "chart.line.uptrend.xyaxis"
        case "Loan": "building.columns"
        default: "banknote"
        }
    }

    var body: some View {
        Image(systemName: TypeSymbol.name(for: icon))
            .foregroundStyle(BudgetColour.of(inBudget))
            .accessibilityHidden(true)
    }
}
