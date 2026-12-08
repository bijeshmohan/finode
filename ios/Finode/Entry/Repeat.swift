import Foundation

/// How often a new entry repeats: never (a single entry) or a recurring rule's frequency, from the entry's own day.
enum RepeatChoice: String, CaseIterable, Identifiable {
    case never, daily, weekly, monthly, yearly
    var id: String { rawValue }
    var frequency: String? { self == .never ? nil : rawValue }
    var label: String {
        switch self {
        case .never: "Never"
        case .daily: "Every day"
        case .weekly: "Every week"
        case .monthly: "Every month"
        case .yearly: "Every year"
        }
    }
}

/// The tags typed in one box, parted by commas: trimmed, empty ones dropped, each once (the server cleans them too).
func tagsOf(_ text: String) -> [String] {
    var seen = Set<String>()
    return text.split(separator: ",", omittingEmptySubsequences: false)
        .map { $0.trimmingCharacters(in: .whitespaces) }
        .filter { !$0.isEmpty && seen.insert($0.lowercased()).inserted }
}

/// The token of an invite link as sent ("https://…/invite/<token>"), or what was pasted if it is the token alone.
func inviteToken(_ pasted: String) -> String? {
    let text = pasted.trimmingCharacters(in: .whitespacesAndNewlines)
    if text.isEmpty { return nil }
    var token = text
    if let range = text.range(of: "/invite/") { token = String(text[range.upperBound...]) }
    token = String(token.split(separator: "?", omittingEmptySubsequences: false).first ?? "")
    token = String(token.split(separator: "#", omittingEmptySubsequences: false).first ?? "")
    while token.hasSuffix("/") { token.removeLast() }
    if token.isEmpty || token.contains("/") || token.contains(" ") { return nil }
    return token
}
