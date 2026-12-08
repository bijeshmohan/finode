import SwiftUI

/// Who is signed in, for the avatar and Settings.
struct Who {
    let email: String?
    let initial: String
}

/// Reads the profile again (after a change of name, currency or order in Settings).
struct ReloadProfile { let run: () -> Void }

extension EnvironmentValues {
    @Entry var reloadProfile = ReloadProfile {}
}

/// Once signed in: who it is and how they write money, then the tabs.
struct SignedIn: View {
    let api: Api
    @State private var load: Load<(Books, Who)> = .loading
    @State private var attempt = 0

    var body: some View {
        Group {
            switch load {
            case .loading: ProgressView()
            case .failed(let message): LoadError(message: message) { attempt += 1 }
            case .loaded(let (books, who)): Tabs(api: api, books: books, who: who)
            }
        }
        .environment(\.reloadProfile, ReloadProfile { attempt += 1 })
        .task(id: attempt) {
            // Read again after a change in Settings without leaving the screen; only the first read shows loading.
            if case .loaded = load {} else { load = .loading }
            do {
                async let session = api.session()
                async let profile = api.profile()
                let (s, p) = (try await session, try await profile)
                let initial = (p.firstName ?? s.email)?.first.map { String($0).uppercased() } ?? "·"
                load = .loaded((Books(today: s.today, currency: p.defaultCurrency), Who(email: s.email, initial: initial)))
            } catch {
                load = .failed(error.localizedDescription)
            }
        }
    }
}

enum AppTab: Hashable { case home, budgets, accounts, categories, add }

/// The pages pushed onto a tab's stack.
enum Page: Hashable {
    case transactions, settings, people, todo, recurring, tags
    case tag(String)
    case entry(String), account(String), category(String), person(String)
}

/// The iOS design (Liquid Glass, approved 2026-12-07): the tab bar floats on glass over the content with the four
/// places, and Add sits in its own glass button at the bar's trailing end (the owner's choice: beside the bar, not in
/// it). The bar shrinks while scrolling down.
private struct Tabs: View {
    let api: Api
    let books: Books
    let who: Who
    @State private var tab = AppTab.home
    // Bumped after a save, so the lists read the books again.
    @State private var changes = 0
    @StateObject private var online = Online()

    var body: some View {
        TabView(selection: $tab) {
            Tab("Home", systemImage: "house", value: AppTab.home) {
                Stack(api: api, books: books, who: who, changes: changes, changed: { changes += 1 }) { open in
                    HomeScreen(api: api, books: books, changes: changes, open: open) { step in
                        switch step {
                        case "account": tab = .accounts
                        case "budget": tab = .budgets
                        default: tab = .add
                        }
                    }
                }
            }
            Tab("Budgets", systemImage: "chart.pie", value: AppTab.budgets) {
                Stack(api: api, books: books, who: who, changes: changes, changed: { changes += 1 }) { _ in
                    BudgetsScreen(api: api, books: books, changes: changes, changed: { changes += 1 })
                }
            }
            Tab("Accounts", systemImage: "creditcard", value: AppTab.accounts) {
                Stack(api: api, books: books, who: who, changes: changes, changed: { changes += 1 }) { _ in
                    AccountsScreen(api: api, books: books, changes: changes, changed: { changes += 1 })
                }
            }
            Tab("Categories", systemImage: "tag", value: AppTab.categories) {
                Stack(api: api, books: books, who: who, changes: changes, changed: { changes += 1 }) { _ in
                    CategoriesScreen(api: api, books: books, changes: changes, changed: { changes += 1 })
                }
            }
            // The search role is what places a tab in its own glass circle at the bar's end; here it holds Add.
            Tab("Add", systemImage: "plus", value: AppTab.add, role: .search) {
                AddScreen(api: api, books: books) {
                    changes += 1
                    tab = .home
                }
            }
        }
        .tabBarMinimizeBehavior(.onScrollDown)
        .safeAreaInset(edge: .top, spacing: 0) {
            if !online.connected { OfflineBar() }
        }
        .onChange(of: online.connected) { _, up in
            if up { changes += 1 } // back online: read the books again
        }
        // Card-bill reminders follow the books: a bill paid since is no longer reminded about.
        .task(id: changes) { await BillReminders.refresh(api: api, books: books) }
    }
}

/// A tab's navigation stack, with the avatar (to Settings) in the toolbar of its first page.
private struct Stack<Root: View>: View {
    let api: Api
    let books: Books
    let who: Who
    let changes: Int
    let changed: () -> Void
    @ViewBuilder let root: (_ open: @escaping (Page) -> Void) -> Root
    @State private var path: [Page] = []

    var body: some View {
        NavigationStack(path: $path) {
            root { path.append($0) }
                .toolbar {
                    ToolbarItem(placement: .topBarTrailing) {
                        Button { path.append(.settings) } label: { Avatar(initial: who.initial) }
                    }
                }
                .navigationDestination(for: Page.self) { page in
                    switch page {
                    case .transactions: TransactionsScreen(api: api, books: books, changes: changes)
                    case .settings: SettingsScreen(api: api, books: books, who: who, changed: changed)
                    case .people: PeopleScreen(api: api, books: books, changes: changes, changed: changed)
                    case .todo: TodoScreen(api: api, books: books, changes: changes)
                    case .recurring: RecurringScreen(api: api, books: books, changes: changes, changed: changed)
                    case .tags: TagsScreen(api: api, books: books, changes: changes, changed: changed)
                    case .tag(let name): TransactionsScreen(api: api, books: books, changes: changes, tag: name)
                    case .entry(let id): EntryScreen(api: api, books: books, id: id, changes: changes, changed: changed)
                    case .account(let id): AccountScreen(api: api, books: books, id: id, changes: changes, changed: changed)
                    case .category(let id): CategoryScreen(api: api, books: books, id: id, changes: changes, changed: changed)
                    case .person(let id): PersonScreen(api: api, books: books, id: id, changes: changes, changed: changed)
                    }
                }
        }
    }
}
