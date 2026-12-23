import Foundation
import SQLite3

/// The phone's copy of the books in a SQLite file: the rows as the server sent them, by table and key, and how far the
/// copy has come. One sync is one transaction, so a phone that stops half way still has the books as they were. The file
/// is left out of backups; one that cannot be read is dropped and the books downloaded again.
final class SqliteShelf: Shelf, @unchecked Sendable {
    struct Failure: Error { let message: String }

    private let file: URL
    private let lock = NSLock()
    private var db: OpaquePointer?

    init(file: URL) { self.file = file }

    deinit { sqlite3_close_v2(db) }

    private func open() throws -> OpaquePointer {
        if let db { return db }
        try FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        var opening: OpaquePointer?
        let code = sqlite3_open_v2(file.path, &opening, SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE | SQLITE_OPEN_FULLMUTEX, nil)
        guard code == SQLITE_OK, let opened = opening else {
            sqlite3_close_v2(opening)
            throw Failure(message: "the books' file does not open (\(code))")
        }
        do {
            try run(opened, "PRAGMA journal_mode = WAL")
            try run(opened, "CREATE TABLE IF NOT EXISTS stored (place TEXT NOT NULL, id TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY (place, id)) WITHOUT ROWID")
            try run(opened, "CREATE TABLE IF NOT EXISTS mark (one INTEGER PRIMARY KEY CHECK (one = 1), epoch TEXT NOT NULL, revision INTEGER NOT NULL, today TEXT NOT NULL, phone_day TEXT NOT NULL)")
        } catch {
            sqlite3_close_v2(opened)
            throw error
        }
        db = opened
        return opened
    }

    private func failure(_ db: OpaquePointer) -> Failure { Failure(message: String(cString: sqlite3_errmsg(db))) }

    private func run(_ db: OpaquePointer, _ sql: String) throws {
        guard sqlite3_exec(db, sql, nil, nil, nil) == SQLITE_OK else { throw failure(db) }
    }

    /// Runs a statement once for each set of values, handing over every row it answers with.
    private func each(_ db: OpaquePointer, _ sql: String, _ sets: [[String]] = [[]], row: (OpaquePointer) -> Void = { _ in }) throws {
        var statement: OpaquePointer?
        guard sqlite3_prepare_v2(db, sql, -1, &statement, nil) == SQLITE_OK, let statement else { throw failure(db) }
        defer { sqlite3_finalize(statement) }
        // SQLite takes its own copy of each text (SQLITE_TRANSIENT).
        let copied = unsafeBitCast(-1, to: sqlite3_destructor_type.self)
        for values in sets {
            for (i, value) in values.enumerated() {
                guard sqlite3_bind_text(statement, Int32(i + 1), value, -1, copied) == SQLITE_OK else { throw failure(db) }
            }
            var code = sqlite3_step(statement)
            while code == SQLITE_ROW {
                row(statement)
                code = sqlite3_step(statement)
            }
            guard code == SQLITE_DONE, sqlite3_reset(statement) == SQLITE_OK else { throw failure(db) }
        }
    }

    private func text(_ row: OpaquePointer, _ column: Int32) -> String {
        sqlite3_column_text(row, column).map { String(cString: $0) } ?? ""
    }

    func read() throws -> Stored? {
        lock.lock()
        defer { lock.unlock() }
        do {
            let db = try open()
            var mark: Mark?
            try each(db, "SELECT epoch, revision, today, phone_day FROM mark") { row in
                mark = Mark(epoch: text(row, 0), revision: Int(sqlite3_column_int64(row, 1)), today: text(row, 2), phoneDay: text(row, 3))
            }
            guard let mark else { return nil }
            var rows: [StoredRow] = []
            try each(db, "SELECT place, id, body FROM stored") { row in
                rows.append(StoredRow(table: text(row, 0), key: text(row, 1), body: text(row, 2)))
            }
            return Stored(mark: mark, rows: rows)
        } catch {
            delete()
            throw error
        }
    }

    func write(_ change: Change) throws {
        lock.lock()
        defer { lock.unlock() }
        let db = try open()
        try run(db, "BEGIN IMMEDIATE")
        do {
            if change.startOver { try run(db, "DELETE FROM stored") }
            try each(db, "INSERT OR REPLACE INTO stored (place, id, body) VALUES (?, ?, ?)", change.rows.map { [$0.table, $0.key, $0.body] })
            try each(db, "DELETE FROM stored WHERE place = ? AND id = ?", change.deleted.map { [$0.table, $0.key] })
            let mark = change.mark
            try each(db, "INSERT OR REPLACE INTO mark (one, epoch, revision, today, phone_day) VALUES (1, ?, CAST(? AS INTEGER), ?, ?)",
                     [[mark.epoch, String(mark.revision), mark.today, mark.phoneDay]])
            try run(db, "COMMIT")
        } catch {
            try? run(db, "ROLLBACK")
            throw error
        }
    }

    /// Closes the file and deletes it, with what SQLite keeps beside it.
    func clear() {
        lock.lock()
        defer { lock.unlock() }
        delete()
    }

    private func delete() {
        sqlite3_close_v2(db)
        db = nil
        for end in ["", "-wal", "-shm", "-journal"] {
            try? FileManager.default.removeItem(atPath: file.path + end)
        }
    }
}
