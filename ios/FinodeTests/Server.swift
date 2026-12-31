import Foundation
// The whole-app tests run in a process of their own and are built with this file and the app's data, not with the app.
#if !WHOLE_APP
@testable import Finode
#endif

func workedExample(_ name: String) throws -> [String: Any] {
    let file = URL(fileURLWithPath: #filePath)
        .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
        .appendingPathComponent("shared/examples/worked/\(name).json")
    return try JSONSerialization.jsonObject(with: Data(contentsOf: file)) as! [String: Any]
}

func workedRows(_ example: [String: Any]) -> [StoredRow] {
    (example["rows"] as! [String: [[String: Any]]]).flatMap { table, rows in rows.map { StoredRow(table: table, row: $0)! } }
}

/// A shelf that is only memory: written whole or not at all, like the file.
final class MemoryShelf: Shelf, @unchecked Sendable {
    struct Shut: Error {}
    var stored: Stored?
    var kept: [Waiting] = []
    var who: String?
    var shut = false
    func read() -> Stored? { stored }
    func waiting() throws -> [Waiting] {
        if shut { throw Shut() }
        return kept
    }
    func owner() -> String? { who }
    func own(_ who: String?) { self.who = who }
    func drop() { stored = nil }
    func clear() { (stored, kept, who) = (nil, [], nil) }
    func write(_ change: Change?, waiting: [Waiting]) {
        kept = waiting
        guard let change else { return }
        var rows: [RowKey: StoredRow] = [:]
        for row in (change.startOver ? [] : stored!.rows) + change.rows { rows[RowKey(table: row.table, key: row.key)] = row }
        for key in change.deleted { rows[key] = nil }
        stored = Stored(mark: change.mark, rows: Array(rows.values))
    }
}

/// The server's side of the feed over a worked example's rows, as docs/developer/reference/sync.md describes it.
final class Server: @unchecked Sendable {
    var epoch = "one"
    var asked = 0
    var failAt = -1
    var lying = false
    var day = CalendarDay("2026-09-10")!
    /// The day it says it is.
    var today = "2026-09-10"
    var now = Date(timeIntervalSince1970: 0)
    private var latest = 0
    private var rows: [RowKey: (revision: Int, row: StoredRow?)] = [:]

    init(_ example: String = "household") throws { workedRows(try workedExample(example)).forEach(put) }

    /// The books as they were stored somewhere.
    init(_ books: Stored) { books.rows.forEach(put) }

    func put(_ row: StoredRow) {
        latest += 1
        rows[RowKey(table: row.table, key: row.key)] = (latest, row)
    }

    func delete(_ row: StoredRow) {
        latest += 1
        rows[RowKey(table: row.table, key: row.key)] = (latest, nil)
    }

    func all(_ table: String) -> [StoredRow] { rows.values.compactMap(\.row).filter { $0.table == table }.sorted { $0.key < $1.key } }

    static func values(_ row: StoredRow) -> [String: Any] {
        try! JSONSerialization.jsonObject(with: Data(row.body.utf8)) as! [String: Any]
    }

    private func sums(_ table: String, _ of: String) -> [String: String] {
        var found: [String: Decimal] = [:]
        for row in all(table).map(Server.values) {
            let amount = amountValue(row["amount"] as! String)
            found[row[of] as! String, default: 0] += row["side"] as? String == "credit" ? -amount : amount
        }
        return found.mapValues(amountText)
    }

    func answer(_ epoch: String?, _ after: Int) throws -> SyncPage {
        asked += 1
        if asked - 1 == failAt { throw ApiError(message: "no network", offline: true) }
        let reset = epoch != nil && epoch != self.epoch
        let from = epoch == nil || reset ? 0 : after
        let due = rows.filter { $0.value.revision > from }.sorted { $0.value.revision < $1.value.revision }
        let some = due.prefix(40)
        let more = due.count > some.count
        let totals = lying ? SyncTotals(accounts: ["nobody": "1.00"], envelopes: [:])
            : SyncTotals(accounts: sums("postings", "account_id"), envelopes: sums("legs", "envelope_id"))
        return SyncPage(epoch: self.epoch, revision: some.last?.value.revision ?? from, reset: reset, more: more,
                        today: today, rows: some.compactMap(\.value.row),
                        deleted: some.filter { $0.value.row == nil }.map(\.key), totals: more ? nil : totals)
    }

    func copy(_ shelf: Shelf, before: @escaping @Sendable () async -> Void = {}) -> Copy {
        Copy(shelf: shelf, phoneDay: { self.day }, clock: { self.now }, fetch: { epoch, after in
            await before()
            return try self.answer(epoch, after)
        }, send: { try self.take($0) })
    }

    // MARK: The changes phones send

    /// What was made, by key: each once.
    var receipts: [String: Int] = [:]

    func books() -> Rows { try! Tables().with(rows.values.compactMap(\.row), without: []).rows }

    /// The latest revision of the entry and what hangs on it; nil when it is not there.
    private func revision(of id: String) -> Int? {
        let key = id.replacingOccurrences(of: "-", with: "")
        guard rows[RowKey(table: "transactions", key: key)]?.row != nil else { return nil }
        let books = books()
        let moves = Set(books.moves.filter { $0.transactionId == id }.map(\.id))
        let on: [String] = books.lines.filter { $0.transactionId == id }.map(\.id) + Array(moves) + books.legs.filter { moves.contains($0.moveId) }.map(\.id)
        let keys = Set(on.map { $0.replacingOccurrences(of: "-", with: "") } + [key])
        return rows.filter { keys.contains($0.key.key) || $0.key.key.hasPrefix(key + ":") }.map(\.value.revision).max()
    }

    /// What something later stands in the place of, by key.
    var overtaken: Set<String> = []
    private func overtaken(_ change: SyncSend) -> SyncSent {
        overtaken.insert(change.key)
        return SyncSent(status: "done")
    }

    /// When each entry was last changed (a moment as text sorts), and whether it was deleted.
    private var edits: [String: (made: String, deleted: Bool)] = [:]

    /// Makes a change as anyone may, through the web or a phone.
    func make(_ action: Action, at made: String = Changing.stamp(Date(timeIntervalSince1970: 1_788_000_000))) throws {
        let before = books()
        let after = try before.with(action, now: Date(timeIntervalSince1970: 1_789_000_000 + Double(latest)), today: "2026-09-10")
        if action.basedOn != nil || edits[action.id] != nil {
            var deleted = false
            if case .delete = action { deleted = true }
            edits[action.id] = (max(made, edits[action.id]?.made ?? ""), deleted)
        }
        if let was = Server.row(before.profile), let now = Server.row(after.profile), was != now { put(now) }
        differ("accounts", before.accounts, after.accounts)
        differ("envelopes", before.envelopes, after.envelopes)
        differ("tags", before.tags, after.tags)
        differ("transactions", before.entries, after.entries)
        differ("postings", before.lines, after.lines)
        differ("transaction_tags", before.entryTags, after.entryTags)
        differ("moves", before.moves, after.moves)
        differ("legs", before.legs, after.legs)
        differ("contacts", before.contacts, after.contacts)
        differ("dealings", before.dealings, after.dealings)
        differ("obligations", before.obligations, after.obligations)
        differ("settlements", before.settlements, after.settlements)
        differ("splits", before.splits, after.splits)
        differ("shares", before.shares, after.shares)
    }

    private static func row(_ profile: KeptProfile) -> StoredRow? {
        StoredRow(table: "profiles", row: try! JSONSerialization.jsonObject(with: Api.encoder.encode(profile)) as! [String: Any])
    }

    private func differ<Kept: Encodable>(_ table: String, _ before: [Kept], _ after: [Kept]) {
        func stored(_ all: [Kept]) -> [String: StoredRow] {
            Dictionary(uniqueKeysWithValues: all.map { one in
                let row = StoredRow(table: table, row: try! JSONSerialization.jsonObject(with: Api.encoder.encode(one)) as! [String: Any])!
                return (row.key, row)
            })
        }
        let (old, new) = (stored(before), stored(after))
        for (key, row) in old where new[key] == nil { delete(row) }
        for (key, row) in new where old[key] != row { put(row) }
    }

    private func isThere(_ action: BooksAction) -> Bool {
        let books = books()
        switch action {
        case .settings: return true
        case .renameTag(let tag, _), .deleteTag(let tag): return books.tags.contains { $0.name == tag }
        default: return books.accounts.contains { $0.id == action.id } || books.envelopes.contains { $0.id == action.id }
        }
    }

    func take(_ change: SyncSend) throws -> SyncSent {
        if change.epoch != epoch { return SyncSent(status: "reset") }
        if let made = receipts[change.key] { return SyncSent(status: "done", revision: made) }
        var action = change.action
        if let based = action.basedOn {
            let last = edits[action.id] ?? ("", false)
            if let now = revision(of: action.id) {
                if now > based, last.made > change.made { return overtaken(change) }
            } else {
                guard case .change(let id, _, let form) = action, last.deleted, change.made > last.made else { return overtaken(change) }
                action = .record(id: id, form: form)
            }
        }
        if case .books(let action) = action, !action.adds, !isThere(action) { return overtaken(change) }
        if case .contacts(let action) = action, !action.adds, action.basedOn == nil, !books().contacts.contains(where: { $0.id == action.id }) {
            return overtaken(change)
        }
        let before = latest
        do { try make(action, at: change.made) } catch let refusal as Refused { return SyncSent(status: "refused", reason: refusal.message) }
        receipts[change.key] = latest
        return SyncSent(status: "done", revision: latest, before: before)
    }
}
