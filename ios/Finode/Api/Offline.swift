import Foundation

/// Where the app keeps what it saves for offline use: Application Support, left out of iCloud and device backups.
func offlineFolder(_ name: String) -> URL {
    var folder = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        .appendingPathComponent("finode", isDirectory: true)
    try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    var values = URLResourceValues()
    values.isExcludedFromBackup = true
    try? folder.setResourceValues(values)
    return folder.appendingPathComponent(name)
}

/// The last answer of what the app still reads from the server (GET under /api: the forms, the profile, Home), so it still
/// opens while there is no network; the books themselves are in `Copy`.
/// One file per address; cleared on signing out.
final class ViewCache: @unchecked Sendable {
    private let folder = offlineFolder("views")
    private let lock = NSLock()

    private func file(_ key: String) -> URL {
        // A stable name per address (FNV-1a, 64 bits): the address itself may be longer than a file name may be.
        var hash: UInt64 = 0xcbf2_9ce4_8422_2325
        for byte in key.utf8 {
            hash ^= UInt64(byte)
            hash = hash &* 0x100_0000_01b3
        }
        return folder.appendingPathComponent(String(hash, radix: 16))
    }

    func read(_ key: String) -> Data? {
        lock.lock()
        defer { lock.unlock() }
        return try? Data(contentsOf: file(key))
    }

    func write(_ key: String, _ data: Data) {
        lock.lock()
        defer { lock.unlock() }
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        try? data.write(to: file(key), options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
    }

    /// Drops what the server has not answered since `moment`: pages the phone now works out itself, forms of what is gone.
    func forget(before moment: Date) {
        lock.lock()
        defer { lock.unlock() }
        let kept = (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: [.contentModificationDateKey])) ?? []
        for file in kept {
            if let changed = try? file.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate, changed < moment {
                try? FileManager.default.removeItem(at: file)
            }
        }
    }

    func clear() {
        lock.lock()
        defer { lock.unlock() }
        try? FileManager.default.removeItem(at: folder)
    }
}

/// What was done on this phone and the copy of the books has not come back with yet, oldest first, for the screens to
/// follow. The queue itself is in `Copy`.
@MainActor
final class Changes: ObservableObject {
    @Published private(set) var items: [Waiting] = []
    var unsent: [Waiting] { items.unsent }
    var stuck: [Waiting] { items.stuck }

    /// Called from the books' own actor, in the order things happened.
    nonisolated func show(_ waiting: [Waiting]) {
        DispatchQueue.main.async { MainActor.assumeIsolated { self.items = waiting } }
    }
}

/// An entry with a person on it saved while there was no network (the phone does not record those by itself), waiting to be sent. `id` is its idempotency key: the
/// server records it once however often it is sent. `body` is exactly what the Add screen would have sent. `problem`
/// is the server's reason when it refused the entry: it is not sent again until the person tries again or deletes it.
struct Pending: Codable, Identifiable, Equatable {
    let id: String
    let body: Data
    let title: String
    let amount: String
    let kind: String
    let date: String
    var problem: String? = nil
}

private struct OutboxFile: Codable {
    var owner: String?
    var items: [Pending]
}

/// The entries with people saved while offline, oldest first, kept in a file until the server has them. They are sent in order
/// when the network returns, and whenever the app comes back to the front.
@MainActor
final class Outbox: ObservableObject {
    @Published private(set) var items: [Pending] = []
    private var owner: String?
    private var sending = false
    private let file: URL

    init(file: URL? = nil) {
        self.file = file ?? offlineFolder("outbox.json")
    }

    /// Reads what an earlier run left waiting.
    func load() {
        guard let data = try? Data(contentsOf: file), let saved = try? JSONDecoder().decode(OutboxFile.self, from: data) else { return }
        owner = saved.owner
        items = saved.items
    }

    private func store(_ next: [Pending]) {
        items = next
        if let data = try? JSONEncoder().encode(OutboxFile(owner: owner, items: next)) {
            try? data.write(to: file, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
        }
    }

    func add(body: Data, title: String, amount: String, kind: String, date: String) {
        store(items + [Pending(id: UUID().uuidString, body: body, title: title, amount: amount, kind: kind, date: date)])
    }

    func remove(_ id: String) { store(items.filter { $0.id != id }) }

    /// Sends a refused entry again on the next sync (after the person fixed what was wrong, an account reopened…).
    func retry(_ id: String) {
        store(items.map { var item = $0; if item.id == id { item.problem = nil }; return item })
    }

    /// The person signed in: entries someone else left on this phone are not theirs to send.
    func claim(_ email: String?) {
        guard let email, email != owner else { return }
        let keep = owner == nil ? items : []
        owner = email
        store(keep)
    }

    /// Signing out on purpose leaves nothing behind for the next person.
    func clear() {
        owner = nil
        store([])
    }

    /// Sends what is waiting, oldest first, each with its own key, so a send whose answer was lost is never recorded
    /// twice. Stops at the first failure that is not about the entry itself (no network, signed out, the server busy);
    /// an entry the server refuses keeps its reason. Returns how many the server now has.
    @discardableResult
    func sync(api: Api) async -> Int {
        guard !sending else { return 0 }
        sending = true
        defer { sending = false }
        var sent = 0
        for item in items where item.problem == nil {
            do {
                try await api.send(entry: item.body, key: item.id)
                remove(item.id)
                sent += 1
            } catch let error as ApiError {
                guard (400..<500).contains(error.status), ![401, 408, 429].contains(error.status) else { break }
                store(items.map { var next = $0; if next.id == item.id { next.problem = error.message }; return next })
            } catch {
                break
            }
        }
        return sent
    }
}
