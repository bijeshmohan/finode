import Foundation

// An entry's categories or envelopes, split from its own page (UI/Transactions/Sort.swift): what is still to allocate; the server
// checks the rest.

/// One line of a split, as typed.
struct SplitLine: Equatable, Identifiable {
    let id = UUID()
    var category: String?
    var amount: String = ""

    static func == (a: SplitLine, b: SplitLine) -> Bool { a.category == b.category && a.amount == b.amount }
}

private func decimal(_ text: String) -> Decimal { Decimal(string: text, locale: Locale(identifier: "en_US_POSIX")) ?? 0 }

/// The total less what the lines take so far, as a plain decimal ("0" when all of it is allocated; below zero when
/// the lines take more than the total).
func leftToAllocate(_ total: String, _ lines: [SplitLine]) -> String {
    let left = lines.reduce(decimal(total)) { $0 - decimal($1.amount) }
    return left == 0 ? "0" : NSDecimalNumber(decimal: left).stringValue
}
