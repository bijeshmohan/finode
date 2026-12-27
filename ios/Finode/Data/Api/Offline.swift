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
