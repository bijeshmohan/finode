import SwiftUI

/// Who is signed in, for Settings.
struct Who {
    let email: String?
}

/// Reads the profile again (after a change of name, currency or order in Settings).
struct ReloadProfile { let run: () -> Void }

/// Opens the record form as the + does, from an empty page's button.
struct Record { let run: () -> Void }

/// A tag's page says its tag as it comes on screen, and again once it is renamed there: the page was opened by the old name.
struct TagHere { let run: (String) -> Void }

/// A new entry, and what it starts with (`AddScreen.ask`).
private struct NewEntry: Identifiable {
    let ask: [String: String]
    var id: [String: String] { ask }
}

extension EnvironmentValues {
    @Entry var record = Record {}
    @Entry var tagHere = TagHere { _ in }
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
    @Environment(\.scenePhase) private var phase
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
        // finode can stay open for days: "Today" and "Yesterday" move on when it comes back in front, and at midnight
        // while it is there.
        .task(id: phase == .active) {
            guard phase == .active else { return }
            await moveDay()
            for await _ in NotificationCenter.default.notifications(named: .NSCalendarDayChanged).map({ _ in () }) { await moveDay() }
        }
    }

    private func moveDay() async {
        let day = await api.today()
        if case .loaded(let (books, who)) = load, let now = books.on(day) { load = .loaded((now, who)) }
    }
}

/// Whose books they are and how they write money. A saved session's day may be days old: the phone's own date stands in
/// until the server answers.
private func opened(_ s: SessionRead, _ p: ProfileRead, saved: Bool) -> (Books, Who) {
    let today = saved ? max(s.today, Day(local: Date()).iso) : s.today
    return (Books(today: today, currency: p.defaultCurrency), Who(email: s.email))
}

/// The tabs in the owner's order (2026-12-27: Transactions has its own, and Tags is in the side panel, with Contacts); Home is
/// put off for the first release.
enum AppTab: Hashable {
    // Envelopes (2026-12-17, classic envelopes) in Budgets' place; the case stays `budgets` for the quick action.
    case budgets, accounts, transactions, categories, add

    var name: String {
        switch self {
        case .budgets: "Envelopes"
        case .accounts: "Accounts"
        case .transactions: "Transactions"
        case .categories: "Categories"
        case .add: "Add"
        }
    }

    var symbol: String {
        switch self {
        case .budgets: "envelope"
        // For every kind of account (the owner's choice, 2026-12-28): a card stood for only one.
        case .accounts: "square.stack.3d.up"
        case .transactions: "list.bullet"
        case .categories: "tag"
        case .add: "plus"
        }
    }
}

/// The pages pushed onto a tab's stack.
enum Page: Hashable {
    case settings, sync, twoStep, contacts, todo, toSort
    /// Contacts and Tags as picked from the side panel: main pages, with the ≡ where another page has Back.
    case mainContacts, mainTags
    /// Turning sync on; `new` begins with a new account.
    case signIn(new: Bool)
    case tag(String)
    case entry(String), account(String), category(String), contact(String), envelope(String)

    /// What a new entry has filled in when the + is tapped on this page (the owner's rule, 2027-01-02). The form leaves out
    /// what it does not offer: a closed one, or Credit Dues.
    var fillsIn: [String: String] {
        switch self {
        case .account(let id): ["account": id]
        case .category(let id): ["category": id]
        case .envelope(let id): ["envelope": id]
        case .tag(let name): ["tag": name]
        default: [:]
        }
    }
}

/// Which tab is on screen, and the pages opened over each.
///
/// Contacts and Tags have no tab, and iOS 27 may crash when a hidden one is chosen, so the side panel puts them over the tab
/// on screen, which stays lit. They are gone once another place is chosen.
struct Whereabouts: Equatable {
    var tab = AppTab.budgets
    var paths: [AppTab: [Page]] = [:]

    var place: Place {
        switch paths[tab]?.first {
        case .mainContacts: .contacts
        case .mainTags: .tags
        default: .tab(tab)
        }
    }

    /// Whether a main page is on screen, not one opened from it.
    var onMainPage: Bool {
        let path = paths[tab] ?? []
        return path.isEmpty || path == [.mainContacts] || path == [.mainTags]
    }

    /// What the + fills in here; `tag`: what the tag whose page this is is called now.
    func fillsIn(tag: String?) -> [String: String] {
        guard let page = paths[tab]?.last else { return [:] }
        if case .tag(let name) = page { return Page.tag(tag ?? name).fillsIn }
        return page.fillsIn
    }

    mutating func go(_ place: Place) {
        switch place {
        case .contacts: paths[tab] = [.mainContacts]
        case .tags: paths[tab] = [.mainTags]
        case .tab(let next):
            leave(tab)
            tab = next
        }
    }

    /// Choosing another tab: back on this one, it shows its own page again.
    mutating func leave(_ tab: AppTab) {
        if let first = paths[tab]?.first, first == .mainContacts || first == .mainTags { paths[tab] = [] }
    }
}

/// The iOS design (Liquid Glass, approved 2026-12-07): the tab bar floats on glass over the content with the four
/// places, and Add sits in its own glass button at the bar's trailing end (the owner's choice: beside the bar, not in
/// it). The bar shrinks while scrolling down. The ≡ on a main page opens the side panel, which lists the tabs, Contacts,
/// Tags and Settings (2026-12-27).
struct Tabs: View {
    let api: Api
    let books: Books
    let who: Who
    @State var at = Whereabouts()
    /// Whether the side panel is open.
    @State var menu = false
    // Bumped after a save, so the lists read the books again.
    @State private var changes = 0
    @StateObject private var online = Online()
    @ObservedObject var quick = QuickActions.shared
    /// The + opens the record form in a sheet over the tabs, as an expense (the owner's choice, 2027-01-02).
    @State private var adding: NewEntry?
    /// What the tag whose page is on screen is called now.
    @State private var tagHere: String?
    /// What was done to the books on this phone (`changes` above only counts the times the pages must be read again).
    @EnvironmentObject private var made: Changes
    @Environment(\.scenePhase) private var phase
    /// Where the books stood when the app was left, which is what the pages still show on coming back.
    @State private var left: String?
    @Environment(\.synced) private var synced
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    /// Whether to ask the server anything now. A phone that does not sync is never "offline".
    private var reaches: Bool { synced && online.connected }

    /// iOS 26 sets a search tab apart in its own circle; iOS 27 keeps a search tab inside the bar (seen on an
    /// iPhone 16, 2026-12-12) and sets apart a prominent one instead.
    private static var addRole: TabRole {
        if #available(iOS 27, *) { return .prominent }
        return .search // no test can run this: the tests run on a newer iOS
    }

    var body: some View {
        SidePanel(open: $menu, swipes: at.onMainPage) {
            PlacesPanel(current: at.place, go: { place in choose { $0.go(place) } },
                        settings: { choose { $0.paths[$0.tab, default: []].append(.settings) } })
        } page: {
            tabs.modifier(StuckBar(api: api, books: books, stuck: made.stuck, old: synced ? made.old : nil))
        }
        .environment(\.openMenu, OpenMenu { slide(open: true) })
        .sheet(item: $adding) { new in
            AddScreen(api: api, books: books, ask: new.ask) {
                changes += 1
                adding = nil
            }
            // Under the keyboard too, as it comes and goes.
            .presentationBackground(Tokens.bg)
        }
        .environment(\.record, Record { record() })
        .environment(\.tagHere, TagHere { tagHere = $0 })
        // A long press on the icon: the place it names (QuickActions).
        .task(id: quick.pending) {
            guard let action = quick.pending else { return }
            switch action {
            case "add": adding = NewEntry(ask: [:])
            case "budgets": choose { $0.go(.tab(.budgets)) }
            case "transactions": choose { $0.go(.tab(.transactions)); $0.paths[.transactions] = [] }
            default: break
            }
            quick.pending = nil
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
            // no test can run this: the simulator is on its Mac's network, which a test can't take away
            if up, synced { changes += 1 } // back online: read the books again
        }
        .onChange(of: books.today) { changes += 1 } // another day: what was ahead may have come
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
            guard phase == .active else { return left = await api.booksRevision() }
            guard synced, await api.hasBooks() else { return }
            if (try? await api.refreshBooks(since: left)) == true { changes += 1 }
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

    private var tabs: some View {
        TabView(selection: $at.tab) {
            place(.budgets) {
                stack(.budgets) { open in
                    EnvelopesScreen(api: api, books: books, changes: changes, changed: { changes += 1 }, open: open)
                }
            }
            place(.accounts) {
                stack(.accounts) { _ in
                    AccountsScreen(api: api, books: books, changes: changes, changed: { changes += 1 })
                }
            }
            place(.transactions) {
                stack(.transactions) { _ in
                    TransactionsScreen(api: api, books: books, changes: changes)
                }
            }
            place(.categories) {
                stack(.categories) { _ in
                    CategoriesScreen(api: api, changes: changes, changed: { changes += 1 })
                }
            }
            // The role is what places a tab in its own glass circle beside the bar. It never stays selected: tapping it
            // opens the Add page over the tabs.
            Tab(AppTab.add.name, systemImage: AppTab.add.symbol, value: AppTab.add, role: Tabs.addRole) {
                Color.clear
            }
        }
        .onChange(of: at.tab) { before, now in
            guard now == .add else { return at.leave(before) }
            at.tab = before
            record()
        }
        .tabBarMinimizeBehavior(.onScrollDown)
    }

    /// A new entry, with the page on screen filled in.
    private func record() { adding = NewEntry(ask: at.fillsIn(tag: tagHere)) }

    /// A place in the bar: its icon alone (the owner's choice, 2026-12-28), since four names ran into the selection beside
    /// them. The side panel names every place, and so does VoiceOver here.
    private func place<Content: View>(_ tab: AppTab, @ViewBuilder content: () -> Content) -> some TabContent<AppTab> {
        Tab(value: tab, content: content) { Image(systemName: tab.symbol) }
            .accessibilityLabel(Text(tab.name))
    }

    private func stack<Root: View>(_ tab: AppTab, @ViewBuilder root: @escaping (_ open: @escaping (Page) -> Void) -> Root) -> some View {
        Stack(api: api, books: books, who: who, changes: changes, changed: { changes += 1 },
              path: Binding { at.paths[tab] ?? [] } set: { at.paths[tab] = $0 }, root: root)
    }

    /// Goes somewhere from outside the pages: it is there at once, and the panel slides shut over it.
    private func choose(_ change: (inout Whereabouts) -> Void) {
        var atOnce = Transaction()
        atOnce.disablesAnimations = true
        withTransaction(atOnce) { change(&at) }
        slide(open: false)
    }

    private func slide(open: Bool) {
        withAnimation(reduceMotion ? nil : .snappy) { menu = open }
    }
}

/// A tab's navigation stack, with the ≡ (to the side panel) at the top left of its first page.
private struct Stack<Root: View>: View {
    let api: Api
    let books: Books
    let who: Who
    let changes: Int
    let changed: () -> Void
    @Binding var path: [Page]
    @ViewBuilder let root: (_ open: @escaping (Page) -> Void) -> Root

    var body: some View {
        NavigationStack(path: $path) {
            root { path.append($0) }
                .toolbar { ToolbarItem(placement: .topBarLeading) { MenuButton() } }
                .navigationDestination(for: Page.self) { page in
                    switch page {
                    case .settings: SettingsScreen(api: api, books: books, who: who, changes: changes, changed: changed)
                    case .sync: SyncScreen(api: api, who: who)
                    case .twoStep: TwoStepScreen(api: api)
                    case .signIn(let new): SignInScreen(api: api, new: new)
                    case .contacts: ContactsScreen(api: api, books: books, changes: changes, changed: changed)
                    case .mainContacts: ContactsScreen(api: api, books: books, changes: changes, changed: changed).mainPage()
                    case .mainTags: TagsScreen(api: api, changes: changes, changed: changed).mainPage()
                    case .todo: TodoScreen(api: api, books: books, changes: changes)
                    case .toSort: ToSortScreen(api: api, books: books, changes: changes)
                    case .tag(let name): TransactionsScreen(api: api, books: books, changes: changes, tag: name, changed: changed)
                    case .entry(let id): EntryScreen(api: api, books: books, id: id, changes: changes, changed: changed)
                    case .account(let id): AccountScreen(api: api, books: books, id: id, changes: changes, changed: changed)
                    case .category(let id): CategoryScreen(api: api, books: books, id: id, changes: changes, changed: changed)
                    case .contact(let id): ContactScreen(api: api, books: books, id: id, changes: changes, changed: changed)
                    case .envelope(let id): EnvelopeScreen(api: api, books: books, id: id, changes: changes, changed: changed)
                    }
                }
        }
    }
}

private extension View {
    /// A page picked from the side panel: the ≡ in Back's place.
    func mainPage() -> some View {
        navigationBarBackButtonHidden().toolbar { ToolbarItem(placement: .topBarLeading) { MenuButton() } }
    }
}
