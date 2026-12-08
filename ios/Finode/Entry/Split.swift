import Foundation

// An expense split across several categories: one line out of the account, one line per category. The only sum the
// app works out itself is what is still to allocate (as the web app's lib/split.ts); the server checks the rest.

/// One category line of a split, as typed.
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

func splitDraft(_ total: String, from: String?, _ lines: [SplitLine]) -> Draft {
    if total.isEmpty || decimal(total) == 0 { return .missing("Enter an amount") }
    guard let from else { return .missing("Choose where it was paid from") }
    let used = lines.filter { !$0.amount.isEmpty && decimal($0.amount) != 0 }
    if used.count < 2 { return .missing("Give at least two categories an amount") }
    if used.contains(where: { $0.category == nil }) { return .missing("Choose a category for each line") }
    let left = decimal(leftToAllocate(total, lines))
    if left > 0 { return .missing("Allocate the rest of the amount") }
    if left < 0 { return .missing("The lines add up to more than the amount") }
    return .ready([EntryRow(choice: from, side: "credit", amount: total)]
        + used.map { EntryRow(choice: $0.category, side: "debit", amount: $0.amount) })
}
