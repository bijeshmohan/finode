import SwiftUI
import UIKit

// The ledger look (frontend/src/styles/tokens.css, the owner's choice): ink on near-white paper, whatever you can act on
// in plain ink, green only for money in, red only for a real negative, figures in a monospaced face so they line up.

private func token(_ light: UInt32, _ dark: UInt32) -> Color {
    func ui(_ hex: UInt32) -> UIColor {
        UIColor(red: CGFloat((hex >> 16) & 0xFF) / 255, green: CGFloat((hex >> 8) & 0xFF) / 255,
                blue: CGFloat(hex & 0xFF) / 255, alpha: 1)
    }
    return Color(UIColor { $0.userInterfaceStyle == .dark ? ui(dark) : ui(light) })
}

enum Tokens {
    static let bg = token(0xF4F5F2, 0x0E0F11)
    static let surface = token(0xFFFFFF, 0x17191C)
    static let surface2 = token(0xE9EBE6, 0x222529)
    static let text = token(0x16181D, 0xECEEE9)
    static let muted = token(0x565B64, 0x9DA2A9)
    static let faint = token(0x71767E, 0x7D828A)
    static let border = token(0xE3E5E0, 0x25282C)
    static let positive = token(0x1B7A4B, 0x5CC28F)
    static let negative = token(0xB4372B, 0xEF8A78)
    static let danger = token(0xB4372B, 0xEF8A78)
}

extension Font {
    /// Amounts that line up.
    static func figure(_ size: CGFloat) -> Font { .system(size: size, design: .monospaced) }
}

/// Who is signed in and how they write money and days: the server's today, the person's one currency.
struct Books {
    let today: String
    let currency: String?
    var grouping: Grouping { Finode.grouping(for: currency) }
}

/// A page's hero: its one card.
struct HeroCard<Content: View>: View {
    @ViewBuilder let content: Content
    var body: some View {
        VStack(alignment: .leading, spacing: 8) { content }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(16)
            .background(Tokens.surface, in: RoundedRectangle(cornerRadius: 14))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(Tokens.border))
    }
}

/// The shared row: name, a quiet second line, the figure at the right.
struct EntryRowView: View {
    let row: TransactionRow
    let books: Books
    var body: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 2) {
                Text(row.title).foregroundStyle(Tokens.text).lineLimit(1)
                Text(row.line.map { $0.joint + $0.text }.joined()).font(.footnote).foregroundStyle(Tokens.muted).lineLimit(1)
            }
            Spacer(minLength: 8)
            Text(signedMoney(row.amount, books.grouping, books.currency, sign(ofKind: row.kind)))
                .font(.figure(15))
                .foregroundStyle(row.kind == "income" ? Tokens.positive : Tokens.text)
        }
        .padding(.vertical, 6)
    }
}

struct LoadError: View {
    let message: String
    let retry: () -> Void
    var body: some View {
        VStack(spacing: 8) {
            Text(message).foregroundStyle(Tokens.muted).multilineTextAlignment(.center)
            Button("Try again", action: retry)
        }
        .padding(24)
    }
}

/// A view's load: nothing yet, the answer, or why not.
enum Load<T> {
    case loading
    case loaded(T)
    case failed(String)
}
