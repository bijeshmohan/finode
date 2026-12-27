import Foundation

/// What the phone and the account have in their books, when both have some.
struct TwoBooks: Equatable, Sendable {
    let phone: BooksSize
    let account: BooksSize
}

/// A shelf that only passes the server's books on: they are read whole before anything on the phone is changed.
private final class Passing: Shelf, @unchecked Sendable {
    private(set) var stored: Stored?
    func read() throws -> Stored? { nil }
    func waiting() throws -> [Waiting] { [] }
    func owner() throws -> String? { nil }
    func own(_ who: String?) throws {}
    func write(_ change: Change?, waiting: [Waiting]) throws {
        if let change { stored = Stored(mark: change.mark, rows: change.rows) }
    }
    func drop() throws { stored = nil }
    func clear() { stored = nil }
}

/// Turning sync on: someone signed in, and the phone's books and the account's are to become the same ones. Nothing on the
/// phone changes until the account's books have been read whole, so whatever fails leaves it as it was.
actor Joining {
    private let who: String?
    private let phone: Copy
    private let fetch: Copy.Fetch
    /// Puts a backup file's books in the account, `instead` of what it has (which takes the password) or only in an empty one.
    private let restore: @Sendable (_ file: Data, _ instead: Bool) async throws -> Void
    private var shelf = Passing()
    private var theirs: Copy?

    init(who: String?, phone: Copy, fetch: @escaping Copy.Fetch, restore: @escaping @Sendable (Data, Bool) async throws -> Void) {
        self.who = who
        self.phone = phone
        self.fetch = fetch
        self.restore = restore
    }

    /// Makes them the same, or answers how much is in each when the person has to pick one (`keep`).
    func begin() async throws -> TwoBooks? {
        let here = await phone.pages() != nil
        if let who, await phone.owner == who { return nil } // signing in again: what waits is sent
        let account = try await read()
        let mine = await phone.size, there = await account.size
        guard let there else {
            if here { try await hand(instead: false) } else { try await take() }
            return nil
        }
        guard let mine, await phone.likeness != account.likeness else {
            try await take()
            return nil
        }
        return TwoBooks(phone: mine, account: there)
    }

    /// The books that `keep` would leave behind, as a backup file.
    func leftBehind(phones: Bool) async throws -> Data {
        guard let file = try await (phones ? theirs : phone)?.backup() else { throw ApiError(message: "Something went wrong.") }
        return file
    }

    /// Goes on with one of the two: the phone's books take the place of the account's, or the other way round.
    func keep(phones: Bool) async throws {
        if phones { try await hand(instead: true) } else { try await take() }
    }

    private func read() async throws -> Copy {
        shelf = Passing()
        let copy = Copy(shelf: shelf, fetch: fetch, send: { _ in throw CancellationError() })
        try await copy.sync()
        guard await copy.pages() != nil else { throw ApiError(message: "finode couldn't read your account's books. Please try again.") }
        theirs = copy
        return copy
    }

    /// Gives the account the phone's books and reads them back: from then on both go by the server's names.
    private func hand(instead: Bool) async throws {
        guard let file = try await phone.backup() else { throw ApiError(message: "Something went wrong.") }
        try await restore(file, instead)
        _ = try await read()
        try await take()
    }

    private func take() async throws {
        guard let books = shelf.stored else { throw ApiError(message: "Something went wrong.") }
        try await phone.take(books, of: who)
    }
}
