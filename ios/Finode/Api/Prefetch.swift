import Foundation

/// Brings the books on the phone up to date in the background, and the copies of what the server still answers for the
/// start of the app and the widgets (the profile, Home), so everything opens at once. Failures are left alone: it is only
/// a head start.
enum Prefetch {
    static func run(_ api: Api) async {
        async let books = try? api.refreshBooks()
        async let home = try? api.home()
        async let profile = try? api.profile()
        _ = await (books, home, profile)
    }
}
