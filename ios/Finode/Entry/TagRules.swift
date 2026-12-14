import Foundation

/// A tag's name as the server keeps it (backend/finode/tags.py, the owner's rules of 2026-12-14): 1 to 30 lower-case
/// letters, digits and hyphens, starting with a letter, never ending with a hyphen or holding two together. A space
/// typed in one becomes a hyphen. The server checks every tag again.
enum TagRules {
    static let maxLength = 30
    static let maxPerEntry = 10

    /// What was typed, in a tag's one form: no #, lower case, spaces made hyphens.
    static func clean(_ text: String) -> String {
        var name = text.trimmingCharacters(in: .whitespaces)
        while name.hasPrefix("#") { name.removeFirst() }
        return name.trimmingCharacters(in: .whitespaces).lowercased()
            .split(omittingEmptySubsequences: true, whereSeparator: { $0.isWhitespace })
            .joined(separator: "-")
    }

    /// Why the typed text cannot be a tag yet, in one line, or nil when it can (or nothing was typed).
    static func problem(_ text: String) -> String? {
        let name = clean(text)
        if name.isEmpty { return nil }
        let letters = Set("abcdefghijklmnopqrstuvwxyz")
        let digits = Set("0123456789")
        guard let first = name.first, letters.contains(first) else { return "A tag starts with a letter" }
        if name.contains(where: { !letters.contains($0) && !digits.contains($0) && $0 != "-" }) {
            return "Only letters, digits and hyphens"
        }
        if name.contains("--") { return "No two hyphens together" }
        if name.hasSuffix("-") { return "A tag can't end with a hyphen" }
        if name.count > maxLength { return "Up to \(maxLength) letters" }
        return nil
    }

    static func isTag(_ text: String) -> Bool { !clean(text).isEmpty && problem(text) == nil }
}
