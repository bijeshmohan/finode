import SwiftUI

/// Who is signed in, for the avatar and Settings.
struct Who {
    let email: String?
    /// nil for someone who gave neither a name nor an email.
    let initial: String?
}

/// Reads the profile again (after a change of name, currency or order in Settings).
struct ReloadProfile { let run: () -> Void }

/// Opens the + sheet (which kind to record), from an empty page's button.
struct Record { let run: () -> Void }

extension EnvironmentValues {
    @Entry var record = Record {}
    @Entry var reloadProfile = ReloadProfile {}
    /// Whether someone is signed in, so that the books sync. Without it the books are on this phone alone, or its sign-in
    /// ran out.
    @Entry var synced = false
}

/// The currency of the phone's region, for books that begin here; Settings changes it.
private func regionCurrency(_ api: Api) -> String {
    let known = (try? api.currencies()) ?? []
    return Locale.current.currency.flatMap { here in known.first { $0.code == here.identifier } }?.code ?? "USD"
}

/// The books on this phone, begun here when there are none: whose they are and how they write money, then the tabs.
struct OpenBooks: View {
    let api: Api
    @Environment(\.synced) private var synced
    @State private var load: Load<(Books, Who)> = .loading
    @State private var attempt = 0

    var body: some View {
        Group {
            switch load {
            case .loading: ProgressView()
            case .failed(let message): LoadError(message: message) { attempt += 1 }
            case .loaded(let (books, who)): Tabs(api: api, books: books, who: who).modifier(CrashQuestion(api: api))
            }
        }
        .environment(\.reloadProfile, ReloadProfile { attempt += 1 })
        .task(id: "\(attempt)-\(synced)") {
            // Read again after a change in Settings without leaving the screen; only the first read shows loading.
            // The tabs open at once on what the phone kept from the last run, and take the server's answer when it
            // comes (2026-12-13).
            if case .loaded = load {} else { load = .loading }
            guard await api.open(currency: regionCurrency(api)) else {
                if case .loaded = load { return }
                load = .failed("Your books on this phone don’t open right now. Unlock the phone, then try again.")
                return
            }
            if case .loaded = load {} else {
                if let s = await savedCopy({ try await api.session() }), let p = await savedCopy({ try await api.profile() }) {
                    load = .loaded(opened(s, p, saved: true))
                }
            }
            do {
                async let session = api.sessionOrSaved()
                async let profile = api.profile()
                let ((s, saved), p) = (try await session, try await profile)
                load = .loaded(opened(s, p, saved: saved))
            } catch {
                if case .loaded = load { return }
                load = .failed(error.localizedDescription)
            }
        }
    }
}

/// Whose books they are and how they write money. A saved session's day may be days old: the phone's own date stands in
/// until the server answers.
private func opened(_ s: SessionRead, _ p: ProfileRead, saved: Bool) -> (Books, Who) {
    let initial = (p.firstName ?? s.email)?.first.map { String($0).uppercased() }
    let today = saved ? max(s.today, Day(local: Date()).iso) : s.today
    return (Books(today: today, currency: p.defaultCurrency), Who(email: s.email, initial: initial))
}

/// The tabs in the owner's order (2026-12-23); Home is put off for the first release.
enum AppTab: Hashable { case budgets, accounts, categories, tags, add }

/// The pages pushed onto a tab's stack.
enum Page: Hashable {
    case transactions, settings, sync, people, todo, toSort
    /// Turning sync on; `new` begins with a new account.
    case signIn(new: Bool)
    case tag(String)
    case entry(String), account(String), category(String), person(String), envelope(String)
}

/// The iOS design (Liquid Glass, approved 2026-12-07): the tab bar floats on glass over the content with the four
/// places, and Add sits in its own glass button at the bar's trailing end (the owner's choice: beside the bar, not in
/// it). The bar shrinks while scrolling down.
private struct Tabs: View {
    let api: Api
    let books: Books
    let who: Who
    @State private var tab = AppTab.budgets
    // Bumped after a save, so the lists read the books again.
    @State private var changes = 0
    @StateObject private var online = Online()
    @ObservedObject private var quick = QuickActions.shared
    /// Set by the Transactions quick action: Accounts' stack opens Transactions.
    @State private var accountsOpens: Page?
    /// The + asks which kind first (2026-12-13); the pick opens the record form in a sheet over the tabs.
    @State private var askingKind = false
    @State private var picked: Kind?
    @State private var adding: Kind?
    /// What was done to the books on this phone (`changes` above only counts the times the pages must be read again).
    @EnvironmentObject private var made: Changes
    @Environment(\.scenePhase) private var phase
    @Environment(\.synced) private var synced
    /// Whether to ask the server anything now. A phone that does not sync is never "offline".
    private var reaches: Bool { synced && online.connected }

    /// iOS 26 sets a search tab apart in its own circle; iOS 27 keeps a search tab inside the bar (seen on an
    /// iPhone 16, 2026-12-12) and sets apart a prominent one instead.
    private static var addRole: TabRole {
        if #available(iOS 27, *) { return .prominent }
        return .search
    }

    var body: some View {
        TabView(selection: $tab) {
            // Envelopes (2026-12-17, classic envelopes) in Budgets' place; the type stays `budgets` for the quick action.
            Tab("Envelopes", systemImage: "envelope", value: AppTab.budgets) {
                Stack(api: api, books: books, who: who, changes: changes, changed: { changes += 1 }) { open in
                    EnvelopesScreen(api: api, books: books, changes: changes, changed: { changes += 1 }, open: open)
                }
            }
            Tab("Accounts", systemImage: "creditcard", value: AppTab.accounts) {
                Stack(api: api, books: books, who: who, changes: changes, changed: { changes += 1 }, opens: $accountsOpens) { _ in
                    AccountsScreen(api: api, books: books, changes: changes, changed: { changes += 1 })
                }
            }
            Tab("Categories", systemImage: "tag", value: AppTab.categories) {
                Stack(api: api, books: books, who: who, changes: changes, changed: { changes += 1 }) { _ in
                    CategoriesScreen(api: api, changes: changes, changed: { changes += 1 })
                }
            }
            // SF Symbols' own # ("number").
            Tab("Tags", systemImage: "number", value: AppTab.tags) {
                Stack(api: api, books: books, who: who, changes: changes, changed: { changes += 1 }) { _ in
                    TagsScreen(api: api, changes: changes, changed: { changes += 1 })
                }
            }
            // The role is what places a tab in its own glass circle beside the bar. It never stays selected: tapping it
            // asks which kind, and the Add page opens over the tabs.
            Tab("Add", systemImage: "plus", value: AppTab.add, role: Tabs.addRole) {
                Color.clear
            }
        }
        .onChange(of: tab) { before, now in
            guard now == .add else { return }
            tab = before
            askingKind = true
        }
        .sheet(isPresented: $askingKind, onDismiss: {
            // Opened once the sheet has gone: one presentation at a time.
            if let kind = picked {
                picked = nil
                adding = kind
            }
        }) {
            KindSheet { kind in
                picked = kind
                askingKind = false
            }
        }
        .sheet(item: $adding) { kind in
            AddScreen(api: api, books: books, startKind: kind) {
                changes += 1
                adding = nil
            }
            // Under the keyboard too, as it comes and goes.
            .presentationBackground(Tokens.bg)
        }
        .environment(\.record, Record { askingKind = true })
        .tabBarMinimizeBehavior(.onScrollDown)
        // A long press on the icon: the place it names (QuickActions).
        .task(id: quick.pending) {
            guard let action = quick.pending else { return }
            switch action {
            case "add": adding = .expense // the long-press shortcut goes straight to Expense, as holding + does
            case "budgets": tab = .budgets
            case "transactions":
                tab = .accounts
                accountsOpens = .transactions
            default: break
            }
            quick.pending = nil
        }
        .safeAreaInset(edge: .top, spacing: 0) {
            if synced && !online.connected {
                OfflineBar(waiting: made.unsent.count)
            } else if !made.stuck.isEmpty {
                StuckBar(api: api, books: books, stuck: made.stuck)
            }
        }
        // What is done on the phone goes to the server right away, and again after a while if it could not. Each sending is
        // its own task, so that doing the next thing does not cut off this one.
        .task(id: "\(reaches)-\(phase == .active)-\(made.unsent.count)") {
            guard reaches, phase == .active, !made.unsent.isEmpty else { return }
            for wait in [0, 15, 60, 300] {
                try? await Task.sleep(for: .seconds(wait))
                if Task.isCancelled { return }
                let sending = Task { try await api.sendWaiting() }
                if (try? await sending.value) == true { return }
            }
        }
        // Stuck, decided on, or all sent: the pages (and the widgets) read the books again.
        .onChange(of: made.stuck.count) { changes += 1 }
        .onChange(of: made.unsent.isEmpty) { _, all in if all { changes += 1 } }
        .onChange(of: online.connected) { _, up in
            if up, synced { changes += 1 } // back online: read the books again
        }
        .onChange(of: synced) { changes += 1 } // sync was turned on or off: the pages show the books there are now
        // Online (at the start, back online, or back in front): bring the books on the phone up to date, what was
        // done here first.
        .task(id: "\(reaches)-\(phase == .active)") {
            guard reaches, phase == .active else { return }
            await Prefetch.run(api)
            await api.forgetOldCopies()
        }
        // Back on screen: what was recorded elsewhere meanwhile (the web, an assistant) comes in.
        .task(id: phase == .active) {
            guard phase == .active, synced, await api.hasBooks() else { return }
            if (try? await api.refreshBooks()) == true { changes += 1 }
        }
        // Card-bill reminders follow the books: a bill paid since is no longer reminded about.
        // So do the home screen widgets (WidgetFeed), here and whenever the app comes back to the front.
        .task(id: "\(changes)-\(phase == .active)") {
            // The books changed: the phone's copy comes up to date, so a page opened next shows the change at once
            // (the pages on screen read it themselves).
            if changes > 0, synced { await Prefetch.run(api) }
            await BillReminders.refresh(api: api, books: books)
            if phase == .active { await WidgetFeed.refresh(api: api, books: books) }
        }
    }
}

/// A tab's navigation stack, with the avatar (to Settings) in the toolbar of its first page.
private struct Stack<Root: View>: View {
    let api: Api
    let books: Books
    let who: Who
    let changes: Int
    let changed: () -> Void
    /// A page to open over the root from outside (a quick action), taken once.
    var opens: Binding<Page?> = .constant(nil)
    @ViewBuilder let root: (_ open: @escaping (Page) -> Void) -> Root
    @State private var path: [Page] = []

    var body: some View {
        NavigationStack(path: $path) {
            root { path.append($0) }
                .task(id: opens.wrappedValue) {
                    guard let page = opens.wrappedValue else { return }
                    path = [page]
                    opens.wrappedValue = nil
                }
                .toolbar {
                    ToolbarItem(placement: .topBarTrailing) {
                        Button { path.append(.settings) } label: { Avatar(initial: who.initial) }
                    }
                }
                .navigationDestination(for: Page.self) { page in
                    switch page {
                    case .transactions: TransactionsScreen(api: api, books: books, changes: changes)
                    case .settings: SettingsScreen(api: api, books: books, who: who, changes: changes, changed: changed)
                    case .sync: SyncScreen(api: api, who: who)
                    case .signIn(let new): SignInScreen(api: api, new: new)
                    case .people: PeopleScreen(api: api, books: books, changes: changes, changed: changed)
                    case .todo: TodoScreen(api: api, books: books, changes: changes)
                    case .toSort: ToSortScreen(api: api, books: books, changes: changes)
                    case .tag(let name): TransactionsScreen(api: api, books: books, changes: changes, tag: name, changed: changed)
                    case .entry(let id): EntryScreen(api: api, books: books, id: id, changes: changes, changed: changed)
                    case .account(let id): AccountScreen(api: api, books: books, id: id, changes: changes, changed: changed)
                    case .category(let id): CategoryScreen(api: api, books: books, id: id, changes: changes, changed: changed)
                    case .person(let id): PersonScreen(api: api, books: books, id: id, changes: changes, changed: changed)
                    case .envelope(let id): EnvelopeScreen(api: api, books: books, id: id, changes: changes, changed: changed)
                    }
                }
        }
    }
}
