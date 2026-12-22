import Foundation

/// The tags typed in one box, parted by commas: trimmed, empty ones dropped, each once (the server cleans them too).
func tagsOf(_ text: String) -> [String] {
    var seen = Set<String>()
    return text.split(separator: ",", omittingEmptySubsequences: false)
        .map { $0.trimmingCharacters(in: .whitespaces) }
        .filter { !$0.isEmpty && seen.insert($0.lowercased()).inserted }
}
