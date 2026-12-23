import Foundation

/// One row as the server sent it, whole: a column this version of the app does not read is still there for the next.
struct StoredRow: Equatable {
    let table: String
    let key: String
    let body: String
}

struct RowKey: Hashable {
    let table: String
    let key: String
}

/// What the copy must come to: debits less credits per account and what each envelope holds, every date included.
struct SyncTotals {
    var accounts: [String: String] = [:]
    var envelopes: [String: String] = [:]
}

/// A page of the server's change feed, GET /api/sync (docs/developer/reference/sync.md).
struct SyncPage {
    var epoch: String
    var revision: Int
    var reset: Bool
    var more: Bool
    var today: String
    var rows: [StoredRow]
    var deleted: [RowKey]
    var totals: SyncTotals?

    /// Reads the answer keeping each row as it came; nil for something that is not a page of the feed.
    init?(json data: Data) {
        guard let page = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let epoch = page["epoch"] as? String, let revision = page["revision"] as? Int,
              let reset = page["reset"] as? Bool, let more = page["more"] as? Bool, let today = page["today"] as? String,
              let tables = page["rows"] as? [String: [[String: Any]]], let gone = page["deleted"] as? [String: [String]]
        else { return nil }
        var rows: [StoredRow] = []
        for (table, changed) in tables {
            for row in changed {
                guard let stored = StoredRow(table: table, row: row) else { return nil }
                rows.append(stored)
            }
        }
        let totals = (page["totals"] as? [String: [String: String]]).map {
            SyncTotals(accounts: $0["accounts"] ?? [:], envelopes: $0["envelopes"] ?? [:])
        }
        self.init(epoch: epoch, revision: revision, reset: reset, more: more, today: today, rows: rows,
                  deleted: gone.flatMap { table, keys in keys.map { RowKey(table: table, key: $0) } }, totals: totals)
    }

    init(epoch: String, revision: Int, reset: Bool, more: Bool, today: String, rows: [StoredRow], deleted: [RowKey], totals: SyncTotals?) {
        self.epoch = epoch
        self.revision = revision
        self.reset = reset
        self.more = more
        self.today = today
        self.rows = rows
        self.deleted = deleted
        self.totals = totals
    }
}

extension StoredRow {
    /// The feed's key of a row: its id without hyphens; a tag on an entry has both ids, the profile (one) none.
    init?(table: String, row: [String: Any]) {
        func id(_ name: String) -> String? { (row[name] as? String)?.replacingOccurrences(of: "-", with: "") }
        let key: String?
        switch table {
        case "profiles": key = "profile"
        case "transaction_tags": key = id("transaction_id").flatMap { entry in id("tag_id").map { "\(entry):\($0)" } }
        default: key = id("id")
        }
        guard let key, let data = try? JSONSerialization.data(withJSONObject: row, options: [.sortedKeys]),
              let body = String(data: data, encoding: .utf8) else { return nil }
        self.init(table: table, key: key, body: body)
    }
}

/// Where a copy stands: the server's run of revisions, how far into it, and the days (the server's and the phone's) of
/// the last sync.
struct Mark: Equatable {
    let epoch: String
    let revision: Int
    let today: String
    let phoneDay: String
}

struct Stored {
    let mark: Mark
    let rows: [StoredRow]
}

/// Everything one sync changed: written all together or not at all.
struct Change {
    let mark: Mark
    let startOver: Bool
    let rows: [StoredRow]
    let deleted: [RowKey]
}

/// Where the copy is kept between launches. Used only by the `Copy` that owns it, one call at a time.
protocol Shelf: Sendable {
    func read() throws -> Stored?
    func write(_ change: Change) throws
    func clear()
}

/// The pages the phone works out itself.
struct BookPages: Sendable {
    let ledger: Ledger
    let today: CalendarDay
    var accounts: AccountPages { AccountPages(ledger: ledger, today: today) }
    var lists: ListPages { ListPages(ledger: ledger, today: today) }
    var envelopes: EnvelopePages { EnvelopePages(ledger: ledger, today: today) }
    var sorting: SortingPages { SortingPages(ledger: ledger, today: today, envelopePages: envelopes) }
    var people: PeoplePages { PeoplePages(ledger: ledger) }
    var entries: EntryPages { EntryPages(ledger: ledger, today: today, sorting: sorting) }
}

/// The phone's own copy of the person's books: kept on a shelf, in memory as a `Ledger`, and brought up to date from the
/// server's change feed by `sync`. Pages are worked out from `pages` with no network. While a sync waits for the server
/// the actor is free, so a page opens meanwhile.
actor Copy {
    typealias Fetch = @Sendable (_ epoch: String?, _ after: Int) async throws -> SyncPage

    /// The books at one revision.
    private struct State {
        let mark: Mark
        let tables: Tables
        let ledger: Ledger
    }

    private struct Place: Equatable {
        let epoch: String
        let revision: Int
    }

    /// A copy younger than this, with nothing saved since, needs no asking.
    private static let fresh: TimeInterval = 30
    /// A server without the feed, or one that is busy: the page is shown from what there is.
    private static let serverCannot: Set<Int> = [404, 408, 429, 500, 502, 503, 504]

    private let shelf: Shelf
    private let phoneDay: @Sendable () -> CalendarDay
    private let clock: @Sendable () -> Date
    private let fetch: Fetch
    private var opened = false
    private var state: State?
    private var running: Task<Void, Error>?

    /// Goes up when the person signs out: a sync still under way then keeps nothing.
    private var owner = 0
    /// The pages of a download that was cut off, to carry on from, and where it began.
    private var arrived: [SyncPage] = []
    private var arrivedFrom: Place?
    /// How often the books were changed from this phone, and how much of that the last sync had seen.
    private var touched = 0
    private var seen = -1
    private var syncedAt = Date.distantPast
    /// The server's own totals disagreed with books just downloaded: its pages are used until the app starts again.
    private var distrusted = false

    init(shelf: Shelf, phoneDay: @escaping @Sendable () -> CalendarDay = { CalendarDay(Day(local: Date()).iso)! },
         clock: @escaping @Sendable () -> Date = { Date() }, fetch: @escaping Fetch) {
        self.shelf = shelf
        self.phoneDay = phoneDay
        self.clock = clock
        self.fetch = fetch
    }

    /// Something was saved on the server from this phone: the next page waits for it to come back.
    func touch() { touched += 1 }

    /// What works the pages out, or nil while the phone has no copy yet. Reads the shelf the first time.
    func pages() -> BookPages? { current().map { BookPages(ledger: $0.ledger, today: today($0.mark)) } }

    /// How far the copy has come; nil while there is none.
    var revision: String? { current().map { "\($0.mark.epoch) \($0.mark.revision)" } }

    private func current() -> State? {
        if !opened {
            opened = true
            // A copy that cannot be read is no copy: the next sync downloads the books again.
            if let stored = try? shelf.read(), let tables = try? Tables().with(stored.rows, without: []) {
                state = State(mark: stored.mark, tables: tables, ledger: Ledger(tables.rows))
            }
        }
        return state
    }

    /// The server's day; once the phone's day has moved on since the last sync, whichever is later.
    private func today(_ mark: Mark) -> CalendarDay {
        let now = phoneDay()
        let told = CalendarDay(mark.today) ?? now
        return now.iso == mark.phoneDay ? told : max(told, now)
    }

    /// Brings the copy up to date unless it just was. A server that cannot be reached, or has no feed, is no failure:
    /// the pages then come from what there is.
    func freshen() async throws {
        do {
            try await sync(force: false)
        } catch let error as ApiError where error.offline || Copy.serverCannot.contains(error.status) {
            return
        }
    }

    /// One sync at a time: another asked for meanwhile waits, then goes only if it is still needed.
    func sync(force: Bool = true) async throws {
        while let running { _ = await running.result }
        let isFresh = state != nil && seen >= touched && clock().timeIntervalSince(syncedAt) < Copy.fresh
        if distrusted || (!force && isFresh) { return }
        let task = Task {
            defer { running = nil }
            try await bringUpToDate()
        }
        running = task
        try await task.value
    }

    private func bringUpToDate() async throws {
        let from = current()
        let whose = owner
        let asked = touched
        // A copy that does not come to the server's totals is thrown away and the books downloaded again.
        var good = try await bring(from, whose)
        if !good, from != nil { good = try await bring(nil, whose) }
        guard whose == owner else { return }
        if !good {
            distrusted = true
            state = nil
            shelf.clear()
        }
        seen = asked
        syncedAt = clock()
    }

    /// Reads what changed since `from` (everything, for none) and keeps it. False when the result is not what the
    /// server says it must be; nothing is kept then, nor once the person has signed out.
    private func bring(_ from: State?, _ whose: Int) async throws -> Bool {
        let began = from.map { Place(epoch: $0.mark.epoch, revision: $0.mark.revision) }
        if arrivedFrom != began { arrived = [] }
        arrivedFrom = began
        while arrived.last?.more ?? true {
            let page = try await fetch(arrived.last?.epoch ?? began?.epoch, arrived.last?.revision ?? began?.revision ?? 0)
            guard whose == owner else { return true }
            // Another run of revisions began in between: what came before belongs to books that are gone.
            arrived = page.reset ? [page] : arrived + [page]
        }
        let pages = arrived
        arrived = []
        let end = pages[pages.count - 1]
        let mark = Mark(epoch: end.epoch, revision: end.revision, today: end.today, phoneDay: phoneDay().iso)
        let change = Copy.change(mark, startOver: from == nil || pages[0].reset, pages)
        let old = change.startOver ? nil : from
        let changed = !change.rows.isEmpty || !change.deleted.isEmpty
        let tables = try (old?.tables ?? Tables()).with(change.rows, without: change.deleted)
        if let totals = end.totals, !tables.come(to: totals) { return false }
        if mark == from?.mark { return true }
        try shelf.write(change)
        if let old, !changed {
            state = State(mark: mark, tables: old.tables, ledger: old.ledger)
        } else {
            state = State(mark: mark, tables: tables, ledger: Ledger(tables.rows))
        }
        return true
    }

    /// The pages as one change: a row that came twice counts as it came last.
    private static func change(_ mark: Mark, startOver: Bool, _ pages: [SyncPage]) -> Change {
        var rows: [RowKey: StoredRow] = [:]
        var deleted: Set<RowKey> = []
        for page in pages {
            for row in page.rows {
                let key = RowKey(table: row.table, key: row.key)
                rows[key] = row
                deleted.remove(key)
            }
            for key in page.deleted {
                rows[key] = nil
                deleted.insert(key)
            }
        }
        return Change(mark: mark, startOver: startOver, rows: Array(rows.values), deleted: Array(deleted))
    }

    /// Signing out: nothing of the person's stays.
    func forget() {
        owner += 1
        opened = true
        state = nil
        arrived = []
        arrivedFrom = nil
        distrusted = false
        touched += 1
        shelf.clear()
    }
}

/// The rows the pages read, by table and key. The other tables are kept on the shelf as they came.
struct Tables {
    private var profiles: [String: KeptProfile] = [:]
    private var accounts: [String: KeptAccount] = [:]
    private var entries: [String: KeptEntry] = [:]
    private var lines: [String: KeptLine] = [:]
    private var tags: [String: KeptTag] = [:]
    private var entryTags: [String: KeptEntryTag] = [:]
    private var legs: [String: KeptLeg] = [:]
    private var envelopes: [String: KeptEnvelope] = [:]
    private var moves: [String: KeptMove] = [:]
    private var contacts: [String: KeptContact] = [:]
    private var dealings: [String: KeptDealing] = [:]
    private var obligations: [String: KeptObligation] = [:]
    private var settlements: [String: KeptSettlement] = [:]
    private var splits: [String: KeptSplit] = [:]
    private var shares: [String: KeptShare] = [:]

    var rows: Rows {
        Rows(profile: profiles.values.first ?? KeptProfile(), accounts: Array(accounts.values), entries: Array(entries.values),
             lines: Array(lines.values), tags: Array(tags.values), entryTags: Array(entryTags.values),
             envelopes: Array(envelopes.values), moves: Array(moves.values), legs: Array(legs.values),
             contacts: Array(contacts.values), dealings: Array(dealings.values), obligations: Array(obligations.values),
             settlements: Array(settlements.values), splits: Array(splits.values), shares: Array(shares.values))
    }

    func with(_ changed: [StoredRow], without gone: [RowKey]) throws -> Tables {
        var next = self
        let rows = Dictionary(grouping: changed, by: \.table)
        let deleted = Dictionary(grouping: gone, by: \.table)
        func take<Row: Decodable>(_ table: String, _ kept: WritableKeyPath<Tables, [String: Row]>) throws {
            for key in deleted[table] ?? [] { next[keyPath: kept][key.key] = nil }
            guard let rows = rows[table] else { return }
            // Read as one list: a reader for each row would take many times as long on the first start.
            let read = try Api.decoder.decode([Row].self, from: Data(("[" + rows.map(\.body).joined(separator: ",") + "]").utf8))
            for (stored, row) in zip(rows, read) { next[keyPath: kept][stored.key] = row }
        }
        try take("profiles", \.profiles)
        try take("accounts", \.accounts)
        try take("transactions", \.entries)
        try take("postings", \.lines)
        try take("tags", \.tags)
        try take("transaction_tags", \.entryTags)
        try take("legs", \.legs)
        try take("envelopes", \.envelopes)
        try take("moves", \.moves)
        try take("contacts", \.contacts)
        try take("dealings", \.dealings)
        try take("obligations", \.obligations)
        try take("settlements", \.settlements)
        try take("splits", \.splits)
        try take("shares", \.shares)
        return next
    }

    /// Whether every account and envelope comes to what the server says, to the last paisa.
    func come(to totals: SyncTotals) -> Bool {
        var held: [String: Decimal] = [:]
        for line in lines.values {
            let amount = amountValue(line.amount)
            held[line.accountId, default: 0] += line.side == "debit" ? amount : -amount
        }
        var filled: [String: Decimal] = [:]
        for leg in legs.values { filled[leg.envelopeId, default: 0] += amountValue(leg.amount) }
        func same(_ ours: [String: Decimal], _ theirs: [String: String]) -> Bool {
            Set(ours.keys).union(theirs.keys).allSatisfy { (ours[$0] ?? 0) == amountValue(theirs[$0] ?? "0") }
        }
        return same(held, totals.accounts) && same(filled, totals.envelopes)
    }
}
