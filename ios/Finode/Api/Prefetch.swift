import Foundation

/// Brings the books on the phone up to date in the background, and keeps a copy of what the server still answers (the Add
/// screen's choices, Home, the profile), so everything opens at once (2026-12-13: the apps should feel instant). While the
/// phone has no books (a server without the change feed), every page is read and kept as a copy instead. Failures are left
/// alone: it is only a head start.
@MainActor
final class Prefetch {
    static let shared = Prefetch()

    /// Every page is read again at most this often; the main pages whenever the books change.
    private let every: TimeInterval = 15 * 60
    private var lastEverything: Date?
    private var running = false

    /// Signing out: the next person's pages are all read at once.
    func forget() { lastEverything = nil }

    /// `everything`: the main pages and every account, category, person and recent entry behind them; else the main
    /// pages only (after a change). The pages behind are read at most every 15 minutes, one run at a time.
    func run(_ api: Api, everything: Bool) async {
        // The main pages, the Add screen's choices first: what a person opens first.
        async let books = quietly { try await api.refreshBooks() }
        async let form = quietly { try await api.entryForm() }
        async let home = quietly { try await api.home() }
        async let profile = quietly { try await api.profile() }
        _ = await (books, form, home, profile)
        if await api.hasBooks() { return }

        async let list = quietly { try await api.transactions() }
        async let budget = quietly { try await api.envelopes() }
        async let accounts = quietly { try await api.accounts() }
        async let spending = quietly { try await api.categories(tab: "expense") }
        async let earning = quietly { try await api.categories(tab: "income") }
        async let people = quietly { try await api.people() }
        let main = await (list, budget, accounts, spending, earning, people)

        guard everything, !running else { return }
        if let last = lastEverything, Date().timeIntervalSince(last) < every { return }
        running = true
        defer { running = false }
        lastEverything = Date()

        // Then each page behind them, a few at a time so the server is never flooded.
        var reads: [@Sendable () async -> Void] = []
        let accountIds = (main.2?.kinds ?? []).flatMap { $0.cards.map(\.id) }
        let categoryIds = ((main.3?.rows ?? []) + (main.4?.rows ?? [])).map(\.id)
        let personIds = (main.5?.rows ?? []).map(\.id)
        for id in accountIds { reads.append { _ = try? await api.account(id) } }
        for id in categoryIds { reads.append { _ = try? await api.category(id) } }
        for id in personIds { reads.append { _ = try? await api.person(id) } }
        for id in ((main.1?.short ?? []) + (main.1?.rows ?? [])).map(\.envelopeId) { reads.append { _ = try? await api.envelope(id) } }
        reads.append { _ = try? await api.todo() }
        reads.append { _ = try? await api.comingUp() }
        reads.append { _ = try? await api.tags() }
        // An entry hardly changes once saved: only those the phone has no copy of yet (opening one reads it again).
        for id in (main.0?.rows ?? []).map(\.id) {
            if await savedCopy({ try await api.entry(id) }) == nil { reads.append { _ = try? await api.entry(id) } }
        }
        await withTaskGroup(of: Void.self) { group in
            var next = reads.makeIterator()
            for _ in 0..<4 { if let read = next.next() { group.addTask(operation: read) } }
            while await group.next() != nil {
                if let read = next.next() { group.addTask(operation: read) }
            }
        }
    }
}

/// A read whose failure is left alone.
private func quietly<T>(_ read: () async throws -> T) async -> T? { try? await read() }
