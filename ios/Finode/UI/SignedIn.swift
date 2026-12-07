import SwiftUI

/// Once signed in: who it is and how they write money, then the tabs, with "+" always in the bar.
struct SignedIn: View {
    let api: Api
    @State private var books: Load<Books> = .loading
    @State private var attempt = 0

    var body: some View {
        Group {
            switch books {
            case .loading: ProgressView()
            case .failed(let message): LoadError(message: message) { attempt += 1 }
            case .loaded(let books): Tabs(api: api, books: books)
            }
        }
        .task(id: attempt) {
            books = .loading
            do {
                async let session = api.session()
                async let profile = api.profile()
                books = .loaded(Books(today: try await session.today, currency: try await profile.defaultCurrency))
            } catch {
                books = .failed(error.localizedDescription)
            }
        }
    }
}

private enum Tab: Hashable { case home, add, transactions }

private struct Tabs: View {
    let api: Api
    let books: Books
    @State private var tab = Tab.home
    // Bumped after a save, so the lists read the books again.
    @State private var changes = 0

    var body: some View {
        TabView(selection: $tab) {
            HomeScreen(api: api, books: books, changes: changes)
                .tabItem { Label("Home", systemImage: "house") }
                .tag(Tab.home)
            AddScreen(api: api, books: books) {
                changes += 1
                tab = .transactions
            }
            .tabItem { Label("Add", systemImage: "plus.circle.fill") }
            .tag(Tab.add)
            TransactionsScreen(api: api, books: books, changes: changes)
                .tabItem { Label("Transactions", systemImage: "list.bullet") }
                .tag(Tab.transactions)
        }
    }
}
