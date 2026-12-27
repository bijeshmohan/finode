import Foundation
import SQLite3

/// The phone's copy of the books in a SQLite file: the rows as the server sent them, by table and key, and how far the
/// copy has come. One sync is one transaction, so a phone that stops half way still has the books as they were. The file
/// is in the phone's own backup; a damaged one is put aside and the books downloaded again. What was done on this phone waits in the
/// same file, so a sync drops a change in the very transaction that brings its rows.
final class SqliteShelf: Shelf, @unchecked Sendable {
    struct Failure: Error {
        let message: String
        var code: Int32 = SQLITE_ERROR
        /// The file is damaged for good; any other failure (a phone not unlocked yet, no room left) may pass.
        var damaged: Bool { code == SQLITE_CORRUPT || code == SQLITE_NOTADB }
    }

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
            throw Failure(message: "the books' file does not open (\(code))", code: code)
        }
        do {
            try run(opened, "PRAGMA journal_mode = WAL")
            try run(opened, "CREATE TABLE IF NOT EXISTS stored (place TEXT NOT NULL, id TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY (place, id)) WITHOUT ROWID")
            try run(opened, "CREATE TABLE IF NOT EXISTS mark (one INTEGER PRIMARY KEY CHECK (one = 1), epoch TEXT NOT NULL, revision INTEGER NOT NULL, today TEXT NOT NULL, phone_day TEXT NOT NULL)")
            try run(opened, "CREATE TABLE IF NOT EXISTS waiting (place INTEGER PRIMARY KEY, body TEXT NOT NULL)")
            try run(opened, "CREATE TABLE IF NOT EXISTS owner (one INTEGER PRIMARY KEY CHECK (one = 1), who TEXT NOT NULL)")
        } catch {
            sqlite3_close_v2(opened)
            throw error
        }
        db = opened
        return opened
    }

    private func failure(_ db: OpaquePointer) -> Failure { Failure(message: String(cString: sqlite3_errmsg(db)), code: sqlite3_errcode(db)) }

    /// Works on the open file; a damaged one is put aside, since its books may be nowhere else, and started again, empty.
    private func with<T>(_ work: (OpaquePointer) throws -> T) throws -> T {
        lock.lock()
        defer { lock.unlock() }
        do {
            return try work(try open())
        } catch let failure as Failure where failure.damaged {
            putAside()
            return try work(try open())
        }
    }

    /// All of it or nothing.
    private func together(_ work: (OpaquePointer) throws -> Void) throws {
        try with { db in
            try run(db, "BEGIN IMMEDIATE")
            do {
                try work(db)
                try run(db, "COMMIT")
            } catch {
                try? run(db, "ROLLBACK")
                throw error
            }
        }
    }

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
        try with { db in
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
        }
    }

    func waiting() throws -> [Waiting] {
        try with { db in
            var found: [Waiting] = []
            try each(db, "SELECT body FROM waiting ORDER BY place") { row in
                // One this version cannot read must not keep the person from their books.
                if let one = try? Api.decoder.decode(Waiting.self, from: Data(text(row, 0).utf8)) { found.append(one) }
            }
            return found
        }
    }

    func owner() throws -> String? {
        try with { db in
            var who: String?
            try each(db, "SELECT who FROM owner") { who = text($0, 0) }
            return who
        }
    }

    func own(_ who: String?) throws {
        try together { db in
            try run(db, "DELETE FROM owner")
            if let who { try each(db, "INSERT INTO owner (one, who) VALUES (1, ?)", [[who]]) }
        }
    }

    func write(_ change: Change?, waiting: [Waiting]) throws {
        let bodies = try waiting.map { String(decoding: try Api.encoder.encode($0), as: UTF8.self) }
        try together { db in
            if let change { try copy(db, change) }
            try run(db, "DELETE FROM waiting")
            try each(db, "INSERT INTO waiting (place, body) VALUES (CAST(? AS INTEGER), ?)", bodies.enumerated().map { [String($0), $1] })
        }
    }

    private func copy(_ db: OpaquePointer, _ change: Change) throws {
        if change.startOver { try run(db, "DELETE FROM stored") }
        try each(db, "INSERT OR REPLACE INTO stored (place, id, body) VALUES (?, ?, ?)", change.rows.map { [$0.table, $0.key, $0.body] })
        try each(db, "DELETE FROM stored WHERE place = ? AND id = ?", change.deleted.map { [$0.table, $0.key] })
        let mark = change.mark
        try each(db, "INSERT OR REPLACE INTO mark (one, epoch, revision, today, phone_day) VALUES (1, ?, CAST(? AS INTEGER), ?, ?)",
                 [[mark.epoch, String(mark.revision), mark.today, mark.phoneDay]])
    }

    func drop() throws {
        try together { db in
            try run(db, "DELETE FROM stored")
            try run(db, "DELETE FROM mark")
        }
    }

    /// Closes the file and deletes it, with what SQLite keeps beside it.
    func clear() {
        lock.lock()
        defer { lock.unlock() }
        delete()
    }

    private func putAside() {
        sqlite3_close_v2(db)
        db = nil
        for end in ["", "-wal"] {
            let aside = file.path + ".damaged" + end
            try? FileManager.default.removeItem(atPath: aside)
            try? FileManager.default.moveItem(atPath: file.path + end, toPath: aside)
        }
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
