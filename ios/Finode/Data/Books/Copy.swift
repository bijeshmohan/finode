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

/// Where the copy, and what was done on this phone and waits for the server, are kept between launches. Used only by the
/// `Copy` that owns it, one call at a time.
protocol Shelf: Sendable {
    func read() throws -> Stored?
    func waiting() throws -> [Waiting]
    /// Whose books these are.
    func owner() throws -> String?
    func own(_ who: String?) throws
    /// Writes both, or neither: a change of the copy (none: it stays as it is) and all that waits now.
    func write(_ change: Change?, waiting: [Waiting]) throws
    /// Drops the copy. What waits stays: the server does not have it yet.
    func drop() throws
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
    var contacts: ContactsPages { ContactsPages(ledger: ledger) }
    var entries: EntryPages { EntryPages(ledger: ledger, today: today, sorting: sorting) }
    var forms: FormPages { FormPages(ledger: ledger, today: today, lists: lists, contacts: contacts, entries: entries) }
    var dealings: ContactsForms { ContactsForms(ledger: ledger, today: today, contacts: contacts, forms: forms) }
    var export: Export { Export(ledger: ledger, today: today) }
    var books: BookForms { BookForms(ledger: ledger, today: today.iso) }
    /// What the entries that put a balance right are posted against: a new name for it when the books have none yet.
    var openingBalances: String { ledger.openingBalances ?? newId() }
}

/// The phone's own copy of the person's books: kept on a shelf, in memory as a `Ledger`, and brought up to date from the
/// server's change feed by `sync`. Pages are worked out from `pages` with no network. What the person does is made here
/// first (`make`) and waits its turn to be sent; until the server's rows come back with it, it is made again on top of
/// whatever arrives. While a sync waits for the server the actor is free, so a page opens meanwhile.
actor Copy {
    typealias Fetch = @Sendable (_ epoch: String?, _ after: Int) async throws -> SyncPage

    typealias Send = @Sendable (SyncSend) async throws -> SyncSent

    /// The server's books at one revision, and as the pages show them: with what waits made on top.
    private final class State {
        private(set) var mark: Mark
        let tables: Tables
        let waiting: [Waiting]
        private(set) lazy var shown: Rows = tables.rows.with(waiting)
        private(set) lazy var ledger = Ledger(shown)

        init(_ mark: Mark, _ tables: Tables, _ waiting: [Waiting]) {
            self.mark = mark
            self.tables = tables
            self.waiting = waiting
        }

        /// The same books, further on: nothing in them changed.
        func moved(to mark: Mark) { self.mark = mark }
    }

    private struct Place: Equatable {
        let epoch: String
        let revision: Int
    }

    /// A copy younger than this, with nothing saved since, needs no asking.
    private static let fresh: TimeInterval = 30
    /// A server without the feed, one that is busy, or one that takes only newer apps (426): the page is shown from what
    /// there is.
    private static let serverCannot: Set<Int> = [404, 405, 408, 426, 429, 500, 502, 503, 504]
    /// What the server answers to a change it cannot make sense of (a date out of range, a tag it does not take).
    private static let unreadable: Set<Int> = [400, 413, 422]

    private let shelf: Shelf
    private let phoneDay: @Sendable () -> CalendarDay
    private let clock: @Sendable () -> Date
    private let fetch: Fetch
    private let send: Send
    private let told: @Sendable ([Waiting]) -> Void
    private var opened = false
    private var state: State?
    private var running: Task<Void, Error>?

    /// What was done on this phone and the copy has not come back with yet, oldest first.
    private(set) var waiting: [Waiting] = [] {
        didSet { if waiting != oldValue { told(waiting) } }
    }
    /// What the server answered to each change made here, since the app started.
    private var made: [String: SyncSent] = [:]

    /// Goes up when the person signs out: a sync still under way then keeps nothing.
    private var visit = 0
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
         clock: @escaping @Sendable () -> Date = { Date() }, told: @escaping @Sendable ([Waiting]) -> Void = { _ in },
         fetch: @escaping Fetch, send: @escaping Send) {
        self.shelf = shelf
        self.phoneDay = phoneDay
        self.clock = clock
        self.told = told
        self.fetch = fetch
        self.send = send
    }

    /// Something was saved on the server from this phone: the next page waits for it to come back.
    func touch() { touched += 1 }

    /// What works the pages out, or nil while the phone has no copy yet. Reads the shelf the first time.
    func pages() -> BookPages? { current().map { BookPages(ledger: $0.ledger, today: today($0.mark)) } }

    /// How far the copy has come; nil while there is none.
    var revision: String? { current().map { "\($0.mark.epoch) \($0.mark.revision)" } }

    private func current() -> State? {
        if !opened {
            // A file that does not open now (the phone was not unlocked since it started) may open later: what waits in
            // it must not be taken for nothing and written over, so until then the phone has no books.
            guard let kept = try? shelf.waiting().settledByServer else { return nil }
            opened = true
            waiting = kept
            // A copy that cannot be read is no copy: the next sync downloads the books again.
            if let stored = try? shelf.read(), let tables = try? Tables().with(stored.rows, without: []) {
                state = State(stored.mark, tables, kept)
            }
        }
        return state
    }

    /// Whether the books are this phone's own: nothing is sent, and nothing waits.
    var own: Bool { current()?.mark.isOwn ?? false }

    /// Starts books that only this phone has. False when it has some already, or can't open what it has: books that can't
    /// be read are never written over, since they may be nowhere else.
    func begin(currency: String) throws -> Bool {
        guard current() == nil, opened, let kept = try? shelf.read() == nil, kept else { return false }
        try start(Rows.new(currency: currency))
        return true
    }

    /// Everything in the books, as a backup file; nil when the phone has none.
    func backup() throws -> Data? { try current()?.shown.backup(now: clock()).file() }

    /// Opens a backup file's books on this phone, in place of its own while those are still empty. False when they are not,
    /// or the server has the books. Throws `Refused` when the file is not a backup, or is damaged.
    func restore(_ file: Data) throws -> Bool {
        let now = current()
        if !opened { return false }
        if let now, !now.mark.isOwn || now.shown.begun { return false }
        try start(Backup.read(file).rows(now: clock()))
        return true
    }

    private func start(_ rows: Rows) throws {
        let day = phoneDay().iso
        try keepOwn(rows, from: State(Mark(epoch: Mark.own, revision: 0, today: day, phoneDay: day), Tables(), []))
    }

    /// Whose books these are, as the server knows them; nil for the phone's own.
    var owner: String? { own ? nil : (try? shelf.owner()) ?? nil }

    /// How much the person has put in the books; nil for nothing yet, or no books.
    var size: BooksSize? { current()?.shown.size }

    /// What the books say, for two copies to be told apart (`Rows.likeness`).
    var likeness: Likeness? { current()?.shown.likeness }

    /// Puts the server's books of `who`, as they were just downloaded, in place of the phone's.
    func take(_ books: Stored, of who: String?) throws {
        let tables = try Tables().with(books.rows, without: [])
        try shelf.write(Change(mark: books.mark, startOver: true, rows: books.rows, deleted: []), waiting: [])
        try shelf.own(who)
        leave()
        opened = true
        state = State(books.mark, tables, [])
    }

    /// Keeps the books on this phone alone from now on, as they are shown: the server's stay as they are. False when the
    /// phone has none yet.
    func part() throws -> Bool {
        guard let from = current() else { return false }
        if from.mark.isOwn { return true }
        try start(from.shown)
        leave()
        try shelf.own(nil)
        return true
    }

    /// What a sync under way still brings, and what was sent before, no longer counts.
    private func leave() {
        visit += 1
        arrived = []
        arrivedFrom = nil
        made = [:]
        waiting = []
        distrusted = false
        touched += 1
    }

    /// What a backup file holds, for the person to see before they open it. Throws `Refused` when the file is not a backup,
    /// or is damaged.
    func inBackup(_ file: Data) throws -> RestoreSummary {
        let rows = try Backup.read(file).rows(now: clock())
        let roots = Set(rows.accounts.filter { $0.parentId == nil && Ledger.isCategoryRoot($0.name) }.map(\.id))
        return RestoreSummary(
            errors: [], accounts: rows.size?.accounts ?? 0, categories: rows.accounts.filter { $0.parentId.map(roots.contains) == true }.count,
            contacts: rows.contacts.count, transactions: rows.entries.count, recurringLeftOut: 0, tags: rows.tags.count,
            dateFrom: rows.entries.map(\.date).min())
    }

    /// Keeps the phone's own books as they are now: only the rows that changed are written.
    private func keepOwn(_ rows: Rows, from: State) throws {
        let (changed, gone) = try from.tables.changes(to: rows)
        let old = from.mark
        let mark = Mark(epoch: old.epoch, revision: old.revision + 1, today: old.today, phoneDay: old.phoneDay)
        let tables = try from.tables.with(changed, without: gone)
        try shelf.write(Change(mark: mark, startOver: old.revision == 0, rows: changed, deleted: gone), waiting: [])
        state = State(mark, tables, [])
    }

    /// The server's day; once the phone's day has moved on since the last sync, whichever is later.
    private func today(_ mark: Mark) -> CalendarDay {
        let now = phoneDay()
        if mark.isOwn { return now }
        let told = CalendarDay(mark.today) ?? now
        return now.iso == mark.phoneDay ? told : max(told, now)
    }

    /// What the pages show of an entry now, for `make` to know what a form opened on: the revision, and what was done
    /// here since to it and to what it may be on (an envelope merged, a tag renamed). Taken before the entry is read, so it
    /// can only be too old, never too new.
    func seen(_ entryId: String) -> String? {
        guard let mark = current()?.mark else { return nil }
        let live = waiting.live
        let here = live.filter { $0.action.id == entryId }.map(\.key).joined(separator: ",")
        let around = live.filter { if case .books = $0.action { return true } else { return false } }.map(\.key).joined(separator: ",")
        return "\(mark.epoch) \(mark.revision) \(here) \(around)"
    }

    /// The pages and what they show of one entry, both of the same moment.
    func look(at entryId: String) -> (pages: BookPages, seen: String)? {
        guard let pages = pages(), let seen = seen(entryId) else { return nil }
        return (pages, seen)
    }

    /// The revision that what the person saw stands for. What came in from elsewhere while they typed does not count: they
    /// have not seen it. Their own changes do.
    private func basis(_ seen: String) -> Int {
        let parts = seen.components(separatedBy: " ")
        guard parts.count == 4, parts[0] == state?.mark.epoch, let revision = Int(parts[1]) else { return 0 }
        let own = parts[2].components(separatedBy: ",").compactMap { made[$0]?.revision }.reduce(revision, max)
        return parts[3].components(separatedBy: ",").compactMap { made[$0] }.reduce(own) { at, one in
            guard let before = one.before, let upTo = one.revision, before <= at, at < upTo else { return at }
            return upTo
        }
    }

    /// Does something to the books here and now, all of it or nothing, and keeps it to be sent. `seen` is what the person
    /// was looking at when they began. What was stuck on the same entry goes: they did this looking at what the server
    /// has. False while the phone has no books; throws `Refused` when the rules say no.
    func make(_ actions: [Action], seen: String? = nil) throws -> Bool {
        guard let from = current() else { return false }
        let today = today(from.mark).iso
        let now = clock()
        let added = actions.enumerated().map { i, action in
            Waiting(key: newId(), action: action.basedOn == nil ? action : action.based(on: basis(seen ?? self.seen(action.id) ?? "")),
                    made: now.addingTimeInterval(Double(i) / 1000), today: today)
        }
        let rows = try added.reduce(from.shown) { try $0.with($1.action, now: $1.made, today: today) }
        if from.mark.isOwn {
            try keepOwn(rows, from: from)
            return true
        }
        try wait(actions.reduce(waiting) { $0.without($1.id) } + added)
        return true
    }

    /// The person's choice on a change that is stuck: send it again.
    func again(_ key: String) throws {
        guard current() != nil else { return }
        try wait(waiting.again(key, now: clock()))
    }

    /// Their other choice: what they did is dropped, and what the server has stays.
    func giveUp(_ key: String) throws {
        guard let stuck = waiting.first(where: { $0.key == key && $0.stuck != nil }) else { return }
        try wait(waiting.without(stuck.action.id))
    }

    /// Keeps what waits now and shows the books with it.
    private func wait(_ next: [Waiting]) throws {
        if next == waiting { return }
        try shelf.write(nil, waiting: next)
        state = state.map { State($0.mark, $0.tables, next) }
        waiting = next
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

    /// Sends what waits, then reads what changed. One sync at a time: another asked for meanwhile waits, then goes only if
    /// it is still needed.
    func sync(force: Bool = true) async throws {
        while let running { _ = await running.result }
        let isFresh = current() != nil && seen >= touched && clock().timeIntervalSince(syncedAt) < Copy.fresh && waiting.unsent.isEmpty
        if distrusted || !opened || own || (!force && isFresh) { return }
        let task = Task {
            defer { running = nil }
            try await bringUpToDate()
        }
        running = task
        try await task.value
    }

    private func bringUpToDate() async throws {
        let whose = visit
        let asked = touched
        try await sendWaiting(whose)
        guard whose == visit else { return }
        let from = current()
        // A copy that does not come to the server's totals is thrown away and the books downloaded again.
        var good = try await bring(from, whose)
        if !good, from != nil { good = try await bring(nil, whose) }
        guard whose == visit else { return }
        if !good {
            distrusted = true
            state = nil
            try shelf.drop()
        }
        seen = asked
        syncedAt = clock()
    }

    /// Sends what waits, oldest first, each until it is answered: one whose answer was lost is sent again as it was.
    private func sendWaiting(_ whose: Int) async throws {
        while whose == visit, let epoch = current()?.mark.epoch, let next = waiting.unsent.first {
            let answer: SyncSent
            do {
                answer = try await send(SyncSend(epoch: epoch, key: next.key, action: next.action, made: Changing.stamp(next.made)))
            } catch let error as ApiError where Copy.unreadable.contains(error.status) {
                // Only a form the server cannot read is the change's own fault; the rest waits for a better moment.
                answer = SyncSent(status: "refused", reason: error.message)
            }
            if answer.status == "reset" { return } // the books started anew: reading them says so too
            guard whose == visit, let mark = state?.mark else { return }
            let before = waiting
            if answer.status == "done" { made[next.key] = answer }
            try wait(before.answered(next.key, answer).after(mark))
            if waiting == before { return }
        }
    }

    /// Reads what changed since `from` (everything, for none) and keeps it. False when the result is not what the
    /// server says it must be; nothing is kept then, nor once the person has signed out.
    private func bring(_ from: State?, _ whose: Int) async throws -> Bool {
        let began = from.map { Place(epoch: $0.mark.epoch, revision: $0.mark.revision) }
        if arrivedFrom != began { arrived = [] }
        arrivedFrom = began
        while arrived.last?.more ?? true {
            let page = try await fetch(arrived.last?.epoch ?? began?.epoch, arrived.last?.revision ?? began?.revision ?? 0)
            guard whose == visit else { return true }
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
        let startedAnew = from.map { $0.mark.epoch != mark.epoch } ?? false
        let left = waiting.after(mark, startedAnew: startedAnew)
        try shelf.write(change, waiting: left)
        if old != nil, !changed, left == waiting, let state {
            state.moved(to: mark)
        } else {
            state = State(mark, tables, left)
            waiting = left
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
        visit += 1
        opened = true
        state = nil
        waiting = []
        arrived = []
        arrivedFrom = nil
        distrusted = false
        touched += 1
        shelf.clear()
    }

    /// Says whose the books are, where a sign-in from before they were kept did not.
    func belong(to who: String?) {
        guard let who else { return }
        do {
            if try shelf.owner() == nil { try shelf.own(who) }
        } catch {} // the file does not open now: asked again at the next change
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

    /// What makes these books into `rows`: the rows that are new or changed, and the ones that are gone.
    func changes(to rows: Rows) throws -> (changed: [StoredRow], gone: [RowKey]) {
        var changed: [StoredRow] = [], gone: [RowKey] = []
        func compare<Row: KeptRow>(_ table: String, _ before: [String: Row], _ now: [Row]) throws {
            var left = Set(before.keys)
            for row in now {
                let key = row.key
                left.remove(key)
                if before[key] == row { continue }
                changed.append(StoredRow(table: table, key: key, body: String(decoding: try Api.encoder.encode(row), as: UTF8.self)))
            }
            gone += left.map { RowKey(table: table, key: $0) }
        }
        try compare("profiles", profiles, [rows.profile])
        try compare("accounts", accounts, rows.accounts)
        try compare("transactions", entries, rows.entries)
        try compare("postings", lines, rows.lines)
        try compare("tags", tags, rows.tags)
        try compare("transaction_tags", entryTags, rows.entryTags)
        try compare("legs", legs, rows.legs)
        try compare("envelopes", envelopes, rows.envelopes)
        try compare("moves", moves, rows.moves)
        try compare("contacts", contacts, rows.contacts)
        try compare("dealings", dealings, rows.dealings)
        try compare("obligations", obligations, rows.obligations)
        try compare("settlements", settlements, rows.settlements)
        try compare("splits", splits, rows.splits)
        try compare("shares", shares, rows.shares)
        return (changed, gone)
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
