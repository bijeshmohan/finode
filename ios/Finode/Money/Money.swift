import Foundation

// Amounts in the app's words, worked on the string so no digit is lost to floating point. The cases live in
// shared/examples/format_cases.json; the server, the web app and the Android app answer them the same way.

let minus = "\u{2212}" // a true minus sign lines up with "+" and reads better than a hyphen

private let symbols = ["INR": "₹"]

enum Grouping { case indian, western }

/// Lakhs and crores for rupees; thousands for everything else.
func grouping(for currency: String?) -> Grouping { currency == "INR" ? .indian : .western }

func groupDigits(_ whole: String, _ grouping: Grouping) -> String {
    guard whole.count > 3 else { return whole }
    var head = Array(whole.dropLast(3))
    let last = String(whole.suffix(3))
    let size = grouping == .indian ? 2 : 3
    var parts: [String] = []
    while !head.isEmpty {
        let take = min(size, head.count)
        parts.insert(String(head.suffix(take)), at: 0)
        head.removeLast(take)
    }
    return (parts + [last]).joined(separator: ",")
}

private func isDigits(_ s: Substring) -> Bool { s.allSatisfy { $0 >= "0" && $0 <= "9" } }

/// A decimal as plain digits: "1E-7" is "0.0000001", "+5" is "5". Nil for anything that is not a decimal number.
func plainDecimal(_ text: String) -> String? {
    var rest = Substring(text)
    var negative = false
    if let first = rest.first, first == "+" || first == "-" {
        negative = first == "-"
        rest = rest.dropFirst()
    }
    var exponent = 0
    if let e = rest.firstIndex(where: { $0 == "e" || $0 == "E" }) {
        var exp = rest[rest.index(after: e)...]
        var expNegative = false
        if let sign = exp.first, sign == "+" || sign == "-" {
            expNegative = sign == "-"
            exp = exp.dropFirst()
        }
        guard !exp.isEmpty, isDigits(exp), let value = Int(exp) else { return nil }
        exponent = expNegative ? -value : value
        rest = rest[..<e]
    }
    let pieces = rest.split(separator: ".", maxSplits: 1, omittingEmptySubsequences: false)
    let whole = pieces.first ?? ""
    let fraction = pieces.count > 1 ? pieces[1] : ""
    guard isDigits(whole), isDigits(fraction), !(whole.isEmpty && fraction.isEmpty) else { return nil }
    let digits = String(whole) + String(fraction)
    let point = whole.count + exponent
    let padded = point < 0
        ? String(repeating: "0", count: -point) + digits
        : digits + String(repeating: "0", count: max(0, point - digits.count))
    let at = max(point, 0)
    let integer = String(padded.prefix(at))
    return (negative ? "-" : "") + (integer.isEmpty ? "0" : integer) + "." + String(padded.dropFirst(at))
}

/// Grouped digits and at least two decimals; padding zeros beyond two are dropped (100.00000000 is 100.00,
/// 0.01250000 is 0.0125). A value that is not a decimal number comes back as it is.
func formatMoney(_ value: String, _ grouping: Grouping) -> String {
    guard let plain = plainDecimal(value.trimmingCharacters(in: .whitespaces)) else { return value }
    let negative = plain.hasPrefix("-")
    let body = negative ? String(plain.dropFirst()) : plain
    let parts = body.split(separator: ".", maxSplits: 1, omittingEmptySubsequences: false)
    var whole = String(parts[0])
    while whole.count > 1 && whole.hasPrefix("0") { whole.removeFirst() }
    if whole.isEmpty { whole = "0" }
    var decimals = parts.count > 1 ? String(parts[1]) : ""
    while decimals.hasSuffix("0") { decimals.removeLast() }
    // Decimals only when the amount has a fraction, then at least two (the owner's choice, 2026-12-12).
    if decimals.isEmpty { return (negative ? minus : "") + groupDigits(whole, grouping) }
    while decimals.count < 2 { decimals += "0" }
    return (negative ? minus : "") + groupDigits(whole, grouping) + "." + decimals
}

/// The currency beside an amount: its symbol in front where it has one (₹1,200, − ₹5), else its code after (−5 USD).
func withCurrency(_ text: String, _ code: String?) -> String {
    guard let code else { return text }
    guard let symbol = symbols[code] else { return "\(text) \(code)" }
    if text.hasPrefix(minus) { return minus + signGap + symbol + text.dropFirst(minus.count) }
    return symbol + text
}

/// An amount in the little room over a bar (`PeriodBars`): "₹186.50", "₹7,250", and from a lakh (100,000) up its first
/// digits, "₹1.92L". A currency with no sign of its own goes unsaid.
func shortAmount(_ value: String, _ code: String?) -> String {
    guard let exact = Decimal(string: value, locale: Locale(identifier: "en_US_POSIX")) else { return value }
    let how = grouping(for: code)
    func rounded(_ number: Decimal, _ places: Int) -> String {
        var (from, to) = (number, Decimal())
        NSDecimalRound(&to, &from, places, .plain)
        return formatMoney(NSDecimalNumber(decimal: to).description(withLocale: Locale(identifier: "en_US_POSIX")), how)
    }
    let size = abs(exact)
    var text = size < 1000 ? formatMoney("\(size)", how) : rounded(size, 0)
    if size >= 100_000 {
        let units: [(Decimal, String)] = how == .indian ? [(10_000_000, "Cr"), (100_000, "L")]
            : [(1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")]
        let (unit, letter) = units.first { size >= $0.0 }!
        text = rounded(size / unit, 2)
        if text.contains("."), text.hasSuffix("0") { text.removeLast() }
        text += letter
    }
    // The sign stands before the currency, as on an account's card.
    let symbol = code.flatMap { symbols[$0] }
    return (exact < 0 ? minus + (symbol == nil ? "" : signGap) : "") + (symbol ?? "") + text
}

/// What stands between a sign and the ₹: a narrow space that never breaks a line. The ₹ has two bars of its own, and a
/// sign against them reads as a third (the owner's choice, 2026-12-29).
let signGap = "\u{202F}"

/// The sign an amount shows: "+" for money that came in, "−" below zero, none for the rest.
enum Sign: String {
    case incoming = "+"
    case outgoing = "\u{2212}"
    case none = ""
}

/// The sign of an entry by its kind: only income has one (the owner's choice, 2026-12-29: most entries are spending, so
/// a minus on each says nothing).
func sign(ofKind kind: String) -> Sign { kind == "income" ? .incoming : .none }

/// Which side of zero a value is on: "+" above, "−" below, none at zero. What a balance shows is `balanceSign`.
func sign(of value: String) -> Sign {
    let text = formatMoney(value, .western)
    if !text.contains(where: { "123456789".contains($0) }) { return .none }
    return text.hasPrefix(minus) ? .outgoing : .incoming
}

/// The sign a balance shows: none, held or owed, since its page or heading says which; "−" once an account is below
/// zero, "+" once more was paid on a card or a loan than was `owed` (the owner's choice, 2026-12-29).
func balanceSign(_ balance: String, owed: Bool = false) -> Sign {
    guard sign(of: balance) == .outgoing else { return .none }
    return owed ? .incoming : .outgoing
}

/// An amount with its sign, if any, in front of the currency (+ ₹1,200, − ₹500, ₹0; +5 USD).
func signedMoney(_ value: String, _ grouping: Grouping, _ code: String?, _ sign: Sign) -> String {
    var text = formatMoney(value, grouping)
    if text.hasPrefix(minus) { text.removeFirst() }
    let shown = withCurrency(text, code)
    if sign == .none { return shown }
    return sign.rawValue + (shown.first?.isNumber == false ? signGap : "") + shown
}

/// Only what makes an amount as it is typed: digits and one decimal point, no more decimals than `places`, no zeros
/// in front. The server checks again.
func cleanAmount(_ text: String, places: Int) -> String {
    var out = ""
    var dot = false
    var fraction = 0
    for ch in text {
        if ch >= "0" && ch <= "9" {
            if dot {
                if fraction >= places { continue }
                fraction += 1
            }
            out.append(ch)
        } else if ch == "." && !dot {
            dot = true // with no decimals (yen), what follows the point is dropped
            if places > 0 {
                if out.isEmpty { out = "0" }
                out.append(".")
            }
        }
    }
    while out.count > 1 && out.hasPrefix("0") && !out.hasPrefix("0.") { out.removeFirst() }
    return out
}
