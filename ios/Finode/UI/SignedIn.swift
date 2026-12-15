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
    @Entry var tabBarHold: TabBarHold? = nil
}

/// Whether the tab bar is held open because a page is being scrolled up (`tabBarFollowsScroll`). One object for the
/// whole app, so pages tell it without redrawing anything: only the tabs read `held`, so only they follow a change.
@Observable final class TabBarHold {
    private(set) var held = false

    func set(_ up: Bool) {
        guard held != up else { return }
        withAnimation(.smooth(duration: 0.3)) { held = up }
    }
}

/// The tab bar grows back as soon as a page is scrolled up, not only once it reaches the top (the owner's ask,
/// 2026-12-15). The system's `.onScrollDown` shrinks the bar on the way down but brings it back only at the top, and
/// iOS offers no way to change that for a tab bar (`toolbarMinimizationRestoration` is for navigation bars only). So a
/// page tells the tabs which way it moves, and while it moves up the tabs set the bar to `.never`, which opens it.
///
/// Smoothly (2026-12-15, the owner found the first tries jumpy, with frames lost): only the person's own scrolling
/// counts (a finger on the page or the glide after it), never the page settling by itself, as it does when the bar's
/// size changes the page's insets; a direction counts only after a short run that way, so a finger's tremble never
/// flips the bar back and forth. What it keeps while a page scrolls lives in a plain object, never in view state, so
/// following the scroll never redraws the page: the second try kept it in `@State` and redrew the whole list on every
/// frame of a scroll, which is what lost the frames.
private struct FollowsScroll: ViewModifier {
    @Environment(\.tabBarHold) private var hold
    @State private var track = Track()

    /// What is kept while the page scrolls; changing it redraws nothing.
    private final class Track {
        /// Whether the person is moving the page: dragging it, or its glide after a flick.
        var driven = false
        /// How far the page has moved in one direction without turning back (up is negative).
        var run: CGFloat = 0
    }

    /// How far a page must move one way before the bar follows: past a tremble, well short of a deliberate scroll.
    private static let enough: CGFloat = 24

    /// Where the page is, and whether that is inside its content: a bounce past either end moves the offset back
    /// on its own, which is no scroll of the person's.
    private struct Spot: Equatable {
        let y: CGFloat
        let inside: Bool
    }

    func body(content: Content) -> some View {
        content
            .onScrollPhaseChange { _, phase in
                track.driven = phase == .interacting || phase == .decelerating
                if !track.driven { track.run = 0 }
            }
            .onScrollGeometryChange(for: Spot.self) { geometry in
                let y = geometry.contentOffset.y + geometry.contentInsets.top
                let end = geometry.contentSize.height + geometry.contentInsets.top + geometry.contentInsets.bottom
                    - geometry.containerSize.height
                return Spot(y: y, inside: y >= 0 && y <= max(end, 0))
            } action: { before, now in
                guard let hold, track.driven, before.inside, now.inside else { return }
                let moved = now.y - before.y
                guard moved != 0 else { return }
                // A turn starts a new run.
                track.run = (track.run < 0) == (moved < 0) ? track.run + moved : moved
                if abs(track.run) >= Self.enough { hold.set(track.run < 0) }
            }
    }
}

extension View {
    /// Opens the tab bar as soon as this scrolling page moves up (`FollowsScroll`).
    func tabBarFollowsScroll() -> some View { modifier(FollowsScroll()) }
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
            // The tabs open at once on what the phone kept from the last run, and take the server's answer when it
            // comes (2026-12-13).
            if case .loaded = load {} else {
                load = .loading
                if let s = await savedCopy({ try await api.session() }), let p = await savedCopy({ try await api.profile() }) {
                    load = .loaded(signedIn(s, p, saved: true))
                }
            }
            do {
                async let session = api.sessionOrSaved()
                async let profile = api.profile()
                let ((s, saved), p) = (try await session, try await profile)
                api.outbox.claim(s.email)
                load = .loaded(signedIn(s, p, saved: saved))
            } catch {
                if case .loaded = load { return }
                load = .failed(error.localizedDescription)
            }
        }
    }
}

/// Who is signed in and how they write money. A saved session's day may be days old: the phone's own date stands in
/// until the server answers.
private func signedIn(_ s: SessionRead, _ p: ProfileRead, saved: Bool) -> (Books, Who) {
    let initial = (p.firstName ?? s.email)?.first.map { String($0).uppercased() } ?? "·"
    let today = saved ? max(s.today, Day(local: Date()).iso) : s.today
    return (Books(today: today, currency: p.defaultCurrency), Who(email: s.email, initial: initial))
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
    @ObservedObject private var quick = QuickActions.shared
    /// Set by the Transactions quick action: Home's stack opens Transactions.
    @State private var homeOpens: Page?
    /// The + asks which kind first (2026-12-13); the pick opens the Add page over everything, in that kind's colour.
    @State private var askingKind = false
    @State private var picked: Kind?
    @State private var adding: Kind?
    /// Set while a page scrolls up: the tab bar stays open (`FollowsScroll`).
    @State private var barHold = TabBarHold()
    @EnvironmentObject private var outbox: Outbox
    @Environment(\.scenePhase) private var phase

    /// iOS 26 sets a search tab apart in its own circle; iOS 27 keeps a search tab inside the bar (seen on an
    /// iPhone 16, 2026-12-12) and sets apart a prominent one instead.
    private static var addRole: TabRole {
        if #available(iOS 27, *) { return .prominent }
        return .search
    }

    var body: some View {
        TabView(selection: $tab) {
            Tab("Home", systemImage: "house", value: AppTab.home) {
                Stack(api: api, books: books, who: who, changes: changes, changed: { changes += 1 }, opens: $homeOpens) { open in
                    HomeScreen(api: api, books: books, changes: changes, open: open) { step in
                        switch step {
                        case "account": tab = .accounts
                        case "budget": tab = .budgets
                        default: askingKind = true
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
        .fullScreenCover(item: $adding) { kind in
            AddScreen(api: api, books: books, startKind: kind) {
                changes += 1
                adding = nil
            }
        }
        .tabBarMinimizeBehavior(barHold.held ? .never : .onScrollDown)
        .environment(\.tabBarHold, barHold)
        // A new tab starts as the system has it: shrinking on the way down.
        .onChange(of: tab) { _, _ in barHold.set(false) }
        // A long press on the icon: the place it names (QuickActions).
        .task(id: quick.pending) {
            guard let action = quick.pending else { return }
            switch action {
            case "add": adding = .expense // the long-press shortcut goes straight to Expense, as holding + does
            case "budgets": tab = .budgets
            case "transactions":
                tab = .home
                homeOpens = .transactions
            default: break
            }
            quick.pending = nil
        }
        .safeAreaInset(edge: .top, spacing: 0) {
            if !online.connected { OfflineBar(waiting: outbox.items.count) }
        }
        .onChange(of: online.connected) { _, up in
            if up { changes += 1 } // back online: read the books again
        }
        // Online (at the start, back online, or back in front): send what was saved offline, then keep a copy of the
        // main screens and the Add screen's choices, so they open the next time there is no network.
        .task(id: "\(online.connected)-\(phase == .active)") {
            guard online.connected, phase == .active else { return }
            await outbox.sync(api: api)
            await Prefetch.shared.run(api, everything: true)
        }
        // An entry the server now has: the lists read the books again.
        .onChange(of: outbox.items.count) { before, now in
            if now < before { changes += 1 }
        }
        // Card-bill reminders follow the books: a bill paid since is no longer reminded about.
        // So do the home screen widgets (WidgetFeed), here and whenever the app comes back to the front.
        .task(id: "\(changes)-\(phase == .active)") {
            // The books changed: the main pages' copies on the phone are read again, so a page opened next shows
            // the change at once (the pages on screen read it themselves).
            if changes > 0 { await Prefetch.shared.run(api, everything: false) }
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
        // No › at the end of a row that opens something, anywhere in the app (the owner's choice, 2026-12-14).
        .navigationLinkIndicatorVisibility(.hidden)
    }
}
