import XCTest
@testable import Finode

/// shared/examples/worked: each set of books with the backup file the server makes of it. The phone writes the same file, and
/// the books it reads from one are the same books again.
final class BackupTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_798_300_000)

    /// Without what a phone doesn't keep, whatever the order, and amounts as numbers: each as text, to compare.
    private func plain(_ value: Any, _ key: String = "") -> String? {
        if let object = value as? [String: Any] {
            let left: Set = ["book", "external_id", "source_url", "exported_at", "allocations"]
            let parts = object.filter { !left.contains($0.key) }.compactMap { name, held in plain(held, name).map { "\(name)=\($0)" } }
            return "{\(parts.sorted().joined(separator: ", "))}"
        }
        if let list = value as? [Any] {
            let all = list.compactMap { plain($0) }
            return "[\((key == "account_type_order" ? all : all.sorted()).joined(separator: ", "))]"
        }
        if value is NSNull { return nil }
        guard let text = value as? String else { return "\(value)" }
        if key.hasSuffix("amount") || key == "share_value" { return "\(amountValue(text))" }
        return key == "archived_at" ? String(text.prefix(19)) : text // SQLite drops the rest
    }

    /// Part by part, so what differs is said and not the whole file.
    private func same(_ name: String, _ server: [String: Any], _ mine: [String: Any]) {
        for part in Set(server.keys).union(mine.keys) where !["book", "exported_at", "allocations"].contains(part) {
            XCTAssertEqual(server[part].flatMap { plain($0, part) }, mine[part].flatMap { plain($0, part) }, "\(name): \(part)")
        }
    }

    private func object(_ file: Data) throws -> [String: Any] { try XCTUnwrap(JSONSerialization.jsonObject(with: file) as? [String: Any]) }

    /// finode's own accounts and envelopes are made anew: called by their names here.
    private func named(_ rows: Rows, _ file: Data) throws -> [String: Any] {
        let own = rows.accounts.filter { $0.parentId == nil }.map { ($0.id, $0.name) } + rows.envelopes.filter { $0.systemKey != nil }.map { ($0.id, $0.name) }
        let text = own.reduce(String(decoding: file, as: UTF8.self)) { $0.replacingOccurrences(of: $1.0, with: $1.1) }
        return try object(Data(text.utf8))
    }

    private func budget(_ rows: Rows) -> [String] {
        let legs = Dictionary(grouping: rows.legs) { $0.moveId }
        let own = Dictionary(uniqueKeysWithValues: rows.envelopes.filter { $0.systemKey != nil }.map { ($0.id, $0.name) })
        return rows.moves.map { move in
            let parts = (legs[move.id] ?? []).map { "\(own[$0.envelopeId] ?? $0.envelopeId) \(amountValue($0.amount))" }
            return "\(move.transactionId ?? "") \(move.date) \(parts.sorted())"
        }.sorted()
    }

    func testABackupFileIsTheServersAndHoldsTheBooks() throws {
        for name in ["new-contact", "cards", "household", "many"] {
            let example = try workedExample(name)
            let server = try JSONSerialization.data(withJSONObject: XCTUnwrap(example["backup"]))
            let rows = try Tables().with(workedRows(example), without: []).rows
            same(name, try object(server), try object(rows.backup(now: now).file()))
            let again = try Backup.read(server).rows(now: now)
            same(name, try named(rows, server), try named(again, again.backup(now: now).file()))
            XCTAssertEqual(budget(rows), budget(again), name)
            XCTAssertEqual(Set(rows.accounts.compactMap(\.systemKey)), Set(again.accounts.compactMap(\.systemKey)), name)
        }
    }

    func testAFileThatCantBeReadSaysWhy() throws {
        func said(_ file: Data) -> String? {
            do { _ = try Backup.read(file).rows(now: now) } catch { return (error as? Refused)?.message }
            return nil
        }
        func said(_ change: (inout Backup) -> Void) throws -> String? {
            var backup = try Tables().with(workedRows(workedExample("household")), without: []).rows.backup(now: now)
            change(&backup)
            return said(try backup.file())
        }
        for text in ["not json", "{}", #"{"format":"finode-backup","version":10}"#] {
            XCTAssertEqual(said(Data(text.utf8)), "This is not a finode backup file.")
        }
        XCTAssertNil(try said { _ in })
        XCTAssertEqual(try said { $0.version = 11 }, "This backup is from a newer finode. Update the app, then try again.")
        XCTAssertEqual(try said { $0.version = 9 }, "This backup is from an older finode, which this app can't read.")
        XCTAssertEqual(try said { $0.envelopes = [] }, "This backup file is damaged: something in it is missing.")
        XCTAssertEqual(try said { $0.transactions[0].postings.removeLast() }, "This backup file is damaged: an entry in it doesn't add up.")
    }
}
