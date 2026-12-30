import SwiftUI

/// The six digits an authenticator app shows, in six boxes. iOS has no part for this: it is one of its own text fields,
/// laid unseen over the boxes, so pasting, the code offered over the keyboard and VoiceOver work as in any other.
struct CodeField: View {
    static let length = 6
    let label: String
    @Binding var code: String
    /// Whether the page starts in it.
    var start = false
    @FocusState private var typing: Bool
    @ScaledMetric(relativeTo: .title2) private var height = 52

    /// Only the digits of what was typed or pasted, no more than fit.
    static func digits(_ text: String) -> String {
        String(text.filter { $0.isASCII && $0.isNumber }.prefix(length))
    }

    var body: some View {
        HStack(spacing: 8) {
            ForEach(0..<CodeField.length, id: \.self) { place in
                Text(digit(place))
                    .font(.title2.weight(.semibold).monospacedDigit())
                    .minimumScaleFactor(0.5)
                    .frame(maxWidth: .infinity)
                    .frame(height: height)
                    .background(Tokens.surface, in: .rect(cornerRadius: 12))
                    .overlay {
                        let next = typing && place == min(code.count, CodeField.length - 1)
                        RoundedRectangle(cornerRadius: 12).strokeBorder(next ? Tokens.text : Tokens.border, lineWidth: next ? 2 : 1)
                    }
            }
        }
        .accessibilityHidden(true)
        .overlay {
            TextField("", text: $code)
                .textContentType(.oneTimeCode)
                .keyboardType(.numberPad)
                .focused($typing)
                .foregroundStyle(.clear)
                .tint(.clear)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .contentShape(Rectangle())
                .onTapGesture { typing = true }
                .accessibilityLabel(label)
        }
        .onChange(of: code) { _, now in
            let digits = CodeField.digits(now)
            if digits != now { code = digits }
        }
        .onAppear { if start { typing = true } }
    }

    private func digit(_ place: Int) -> String {
        place < code.count ? String(code[code.index(code.startIndex, offsetBy: place)]) : ""
    }
}
