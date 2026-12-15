import Foundation

// Several accounts on one side of an entry (2026-12-15, the owner's choice): a salary paid into the bank and EPF, a
// bill paid from the bank and a fixed deposit. Chosen with Select in the account picker; each account has its own
// amount (the last one takes the rest) and may post on its own day. The server checks that the sides add up.

/// One account of a side with several, as typed.
struct AccountShare: Equatable, Identifiable {
    let id = UUID()
    var account: String
    /// What was typed for it; the last account's share is always the rest.
    var amount: String = ""
    /// The day this account posts its line, when it is not the entry's own.
    var postsOn: String? = nil

    static func == (a: AccountShare, b: AccountShare) -> Bool {
        a.account == b.account && a.amount == b.amount && a.postsOn == b.postsOn
    }
}

private func number(_ text: String) -> Decimal { Decimal(string: text, locale: Locale(identifier: "en_US_POSIX")) ?? 0 }

private func plain(_ value: Decimal) -> String { NSDecimalNumber(decimal: value).stringValue }

/// What the last account takes: the total less what the others were given ("0" or below when they take it all).
func restOf(_ total: String, _ shares: [AccountShare]) -> String {
    let given = shares.dropLast().reduce(Decimal(0)) { $0 + number($1.amount) }
    return plain(number(total) - given)
}

/// Each account's amount as it is sent: what was typed, the last one the rest.
func shareAmounts(_ total: String, _ shares: [AccountShare]) -> [String] {
    shares.enumerated().map { index, share in index == shares.count - 1 ? restOf(total, shares) : share.amount }
}

/// The rows of an entry whose `side` ("credit" or "debit") holds several accounts and whose other side is one line of
/// the whole amount (`other`: an account, a category, or none for a line that waits to be categorised).
/// `names` gives an account's name for the messages.
func severalDraft(_ total: String, side: String, _ shares: [AccountShare], other: String?, otherCategory: String? = nil,
                  names: (String) -> String) -> Draft {
    if total.isEmpty || number(total) == 0 { return .missing("Enter an amount") }
    for share in shares.dropLast() where number(share.amount) <= 0 {
        return .missing("Say how much goes to \(names(share.account))")
    }
    if number(restOf(total, shares)) <= 0 { return .missing("The accounts take more than the amount") }
    let amounts = shareAmounts(total, shares)
    let mine = zip(shares, amounts).map { share, amount in
        EntryRow(choice: share.account, side: side, amount: amount, postedOn: share.postsOn)
    }
    let theirs = EntryRow(choice: other, side: side == "credit" ? "debit" : "credit", amount: total, categoryId: otherCategory)
    return .ready(side == "credit" ? mine + [theirs] : [theirs] + mine)
}
