import Foundation

/// Brings the books on the phone up to date in the background, and the copy of who is signed in, so everything opens at
/// once. Failures are left alone: it is only a head start.
enum Prefetch {
    static func run(_ api: Api) async {
        async let books = try? api.refreshBooks()
        async let session = try? api.session()
        _ = await (books, session)
    }
}
