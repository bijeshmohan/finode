import SwiftUI

/// The accounts usually chosen, a tap each, and the whole list behind All: above the number pad while the amount is typed,
/// since an account is what comes next (the owner's choice, 2027-01-02). None is chosen for the person.
struct UsualAccountsBar: View {
    let usual: [PickOption]
    let groups: [PickGroup]
    let onPick: (String) -> Void
    let onAll: () -> Void

    var body: some View {
        ScrollView(.horizontal) {
            HStack(spacing: 4) {
                ForEach(usual) { account in
                    let type = groupOf(account.id, groups) ?? ""
                    Button { onPick(account.id) } label: {
                        HStack(spacing: 6) {
                            Image(systemName: TypeSymbol.name(ofType: type)).foregroundStyle(BudgetColour.of(budgetGroups.contains(type)))
                                .accessibilityHidden(true)
                            Text(account.label).lineLimit(1)
                        }
                    }
                }
            }
        }
        .scrollIndicators(.hidden)
        .scrollBounceBehavior(.basedOnSize, axes: .horizontal)
        .fixedSize(horizontal: false, vertical: true)
        Button("All", action: onAll).accessibilityLabel("All accounts")
    }
}
