import SwiftUI

extension View {
    /// What stands above the keyboard while something is typed: the number pad has no Next or Done of its own. The
    /// glass is only as wide as its keys, at the right: the rows beside it can still be read and tapped. A bar of the
    /// page's own (`safeAreaBar`), not a toolbar at `.keyboard`: iOS 27 leaves that one out over a sheet's first keyboard,
    /// and draws it only once a second field has been typed in.
    func keyboardBar(_ shown: Bool, @ViewBuilder _ keys: () -> some View) -> some View {
        let keys = keys()
        return safeAreaBar(edge: .bottom) {
            if shown {
                HStack(spacing: 0) {
                    Spacer(minLength: 0)
                    HStack(spacing: 0) { keys }
                        .labelStyle(.iconOnly)
                        .buttonStyle(BarKey())
                        .padding(.horizontal, 6)
                        .glassEffect(.regular, in: .capsule)
                }
                .padding(.horizontal, 16)
                .padding(.bottom, 8)
            }
        }
    }
}

/// A key on the bar: the bar is the glass, so the key has none of its own.
private struct BarKey: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.body.weight(.medium))
            .foregroundStyle(Tokens.text)
            .frame(minWidth: 44, minHeight: 44)
            .padding(.horizontal, 4)
            .contentShape(Rectangle())
            .opacity(configuration.isPressed ? 0.4 : 1)
    }
}
