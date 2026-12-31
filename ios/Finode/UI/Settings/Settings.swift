import SwiftUI
import UniformTypeIdentifiers

/// The four account types by their stored keys, as the person sees them.
let typeLabels: [String: String] = [
    "assets.cash": "Cash", "liabilities.cards": "Credit", "assets.investment": "Reserve", "liabilities.loan": "Loan",
]
let defaultTypeOrder = ["assets.cash", "liabilities.cards", "assets.investment", "liabilities.loan"]

/// The look chosen in Settings, kept on this phone (as the web keeps it per browser): automatic follows the phone.
enum Appearance: String, CaseIterable, Identifiable {
    case auto, light, dark
    var id: String { rawValue }
    var label: String { self == .auto ? "Automatic" : rawValue.capitalized }
    var style: UIUserInterfaceStyle { self == .light ? .light : self == .dark ? .dark : .unspecified }

    /// Sets the look on every window of the app; `.unspecified` follows the phone's light or dark.
    @MainActor
    func apply() {
        for case let scene as UIWindowScene in UIApplication.shared.connectedScenes {
            for window in scene.windows { window.overrideUserInterfaceStyle = style }
        }
    }
}

/// A file ready for the share sheet.
private struct Outgoing: Identifiable {
    let url: URL
    let sent: () -> Void
    var id: URL { url }
}

/// A file chosen to import or restore, with what it would do.
private struct Incoming: Identifiable {
    let restore: Bool
    let name: String
    let data: Data
    let summary: [String]
    let errors: [String]
    var id: String { name }
}

/// When the person last made a backup file on this phone.
enum LastBackup {
    static let key = "lastBackup"

    /// "27 December", with the year when it is another one.
    static func line(_ day: String) -> String {
        guard let date = Day(day) else { return "Not yet" }
        let month = monthNames[date.month - 1]
        return "Last on \(date.day) \(month)" + (date.year == Day(local: Date()).year ? "" : " \(date.year)")
    }
}

/// Settings: sync, preferences (currency, look, order of account types), your data (backup, restore, import, export), the
/// person (their name), the app lock, reminders and crash reports, and, once signed in, what
/// stays on the web (AI assistants, erase, delete my account), which opens over the app. All but what is on the web works
/// with no account and no network.
struct SettingsScreen: View {
    let api: Api
    let books: Books
    let who: Who
    let changes: Int
    let changed: () -> Void
    @AppStorage("appLock") private var lockOn = false
    @AppStorage(BillReminders.key) private var remindersOn = false
    @AppStorage(CrashReports.key) private var crashReportsOn = false
    @AppStorage("appearance") private var appearance = Appearance.auto
    @AppStorage(LastBackup.key) private var backedUp = ""
    @Environment(\.reloadProfile) private var reloadProfile
    @Environment(\.synced) private var synced
    @State private var web: WebPage?
    @State private var reread = 0
    @State private var outgoing: Outgoing?
    @State private var incoming: Incoming?
    @State private var choosing = false
    @State private var restoring = false
    @State private var problem: String?
    @State private var busy = false
    @StateObject private var online = Online()
    @EnvironmentObject private var made: Changes

    var body: some View {
        Loaded(key: "\(reread)-\(changes)-\(synced)", load: { (try await api.profile(), await api.ownBooks()) }) { (p: ProfileRead, own: Bool) in
            List {
                // No heading of its own: the first card starts right under the title, as on every page.
                Section {
                    NavigationLink(value: Page.sync) { LabeledContent("Sync", value: synced ? (made.old == nil ? "On" : "Paused") : own ? "Off" : "Paused") }
                } footer: {
                    Text(syncLine(synced: synced, own: own, email: who.email, waiting: made.unsent.count, stuck: made.stuck.count, online: online.connected, old: made.old != nil))
                }
                Section {
                    NavigationLink {
                        CurrencyList(api: api, current: p.defaultCurrency) { saved() }
                    } label: {
                        LabeledContent("Currency", value: p.defaultCurrency ?? "")
                    }
                    Picker("Appearance", selection: $appearance) {
                        ForEach(Appearance.allCases) { Text($0.label).tag($0) }
                    }
                    .pickerStyle(.navigationLink)
                    NavigationLink("Order of account types") {
                        TypeOrderList(api: api, start: p.accountTypeOrder.isEmpty ? defaultTypeOrder : p.accountTypeOrder) {
                            saved()
                        }
                    }
                } header: {
                    Text("Preferences")
                } footer: {
                    Text("Changing the currency relabels every amount; nothing is converted.")
                }
                Section {
                    Button { share { try await api.backup() } then: { backedUp = Day(local: Date()).iso } } label: {
                        SettingLine(name: "Back up", line: LastBackup.line(backedUp))
                    }
                    Button("Restore a backup") { choose(restore: true) }
                    // Another program's file is read by the server.
                    if synced {
                        Button("Import") { choose(restore: false) }
                    } else {
                        NavigationLink(value: Page.sync) { SettingLine(name: "Import", line: "Needs sync") }
                    }
                    NavigationLink("Export") {
                        ExportList { kind in share { try await api.export(kind) } }
                    }
                } header: {
                    Text("Your data")
                } footer: {
                    Text(problem ?? "A backup is a file. Keep it in iCloud Drive or anywhere you like. Restore and import need empty books.")
                        .foregroundStyle(problem == nil ? Tokens.muted : Tokens.danger)
                }
                .disabled(busy)
                Section("You") {
                    NavigationLink {
                        NameForm(api: api, profile: p) { saved() }
                    } label: {
                        let name = [p.firstName, p.lastName].compactMap { $0 }.joined(separator: " ")
                        LabeledContent("Name", value: name.isEmpty ? "Add" : name)
                    }
                }
                if AppLock.available {
                    Section {
                        Toggle("Lock finode", isOn: $lockOn).switchGreen()
                    } footer: {
                        Text("Ask for \(AppLock.method) when finode opens, and when you come back after a minute away.")
                    }
                }
                Section {
                    Toggle("Card bill reminders", isOn: $remindersOn).switchGreen()
                        .onChange(of: remindersOn) { _, on in
                            Task {
                                if on, !(await BillReminders.ask()) { remindersOn = false }
                                await BillReminders.refresh(api: api, books: books)
                            }
                        }
                } footer: {
                    Text("A reminder at 9 in the morning on the two days before a card bill is due and on the day, and the morning after if it is overdue.")
                }
                Section {
                    Toggle("Send crash reports", isOn: $crashReportsOn).switchGreen()
                        .onChange(of: crashReportsOn) { _, on in CrashReports.shared.choose(on) }
                } footer: {
                    Text("If finode crashes, tells us which part of the code failed, with the app’s version and the phone’s model. Never what you entered, or who you are.")
                }
                if synced {
                    Section {
                        Button("AI assistants") { web = WebPage(url: api.web("/profile/assistants")) }
                        Button("Delete your account", role: .destructive) {
                            web = WebPage(url: api.web("/profile/data", row: "delete-account"))
                        }
                    } header: {
                        Text("On the web")
                    } footer: {
                        Text("These open finode on the web, where you are asked to sign in. You can also erase your books there and keep your account.")
                    }
                }
                Section("About") {
                    Button("Help") { web = WebPage(url: api.web("/help")) }
                    Button("Privacy policy") { web = WebPage(url: api.web("/privacy")) }
                    LabeledContent("Version", value: appVersion)
                }
            }
            .pageList()
        }
        .navigationTitle("Settings")
        .bigTitle()
        .sheet(item: $web, onDismiss: { Task { await api.leaveIfDeleted() } }) { WebSheet(page: $0).ignoresSafeArea() }
        .sheet(item: $outgoing) { file in ShareSheet(items: [file.url], sent: file.sent) }
        .sheet(item: $incoming) { file in
            IncomingSheet(api: api, file: file) {
                incoming = nil
                saved()
            }
        }
        .fileImporter(isPresented: $choosing, allowedContentTypes: [.item]) { result in
            // no test can run this: the file is chosen on iOS's own page, which is another app's
            if case .success(let url) = result { check(url, restore: restoring) }
        }
    }

    private func saved() {
        reread += 1
        reloadProfile.run()
        changed()
    }

    /// Makes a file and offers the system's share sheet for it; `then` once it was sent or kept somewhere.
    private func share(_ make: @escaping () async throws -> (name: String, file: Data), then: @escaping () -> Void = {}) {
        busy = true
        problem = nil
        Task {
            do {
                let (name, data) = try await make()
                let url = FileManager.default.temporaryDirectory.appendingPathComponent(name)
                try data.write(to: url)
                outgoing = Outgoing(url: url, sent: then)
            } catch {
                problem = error.localizedDescription
            }
            busy = false
        }
    }

    /// The phone's own page for choosing a file, which a whole-app test can't use: it says which one it means.
    private func choose(restore: Bool) {
        restoring = restore
        #if DEBUG
        if let file = ProcessInfo.processInfo.environment["FINODE_TEST_FILE"] { return check(URL(fileURLWithPath: file), restore: restore) }
        #endif
        choosing = true // no test can run this: it opens iOS's own page for a file
    }

    /// Reads the chosen file and asks what importing or restoring it would do.
    private func check(_ url: URL, restore: Bool) {
        busy = true
        problem = nil
        Task {
            do {
                let scoped = url.startAccessingSecurityScopedResource()
                defer { if scoped { url.stopAccessingSecurityScopedResource() } }
                let data = try Data(contentsOf: url)
                let name = url.lastPathComponent
                if restore {
                    let s = try await api.restoreFile(name: name, file: data, dryRun: true)
                    incoming = Incoming(restore: true, name: name, data: data, summary: [
                        "\(s.accounts) accounts, \(s.categories) categories, \(s.contacts) contacts",
                        "\(s.transactions) entries, \(s.tags) tags" + (s.dateFrom.map { ", from \($0)" } ?? ""),
                    ] + (s.recurringLeftOut > 0 ? ["\(s.recurringLeftOut) recurring left out: finode no longer keeps them"] : []), errors: s.errors)
                } else {
                    let s = try await api.importFile(name: name, file: data, dryRun: true)
                    var lines = ["\(s.transactions) entries" + (s.dateFrom != nil && s.dateTo != nil ? ", \(s.dateFrom!) to \(s.dateTo!)" : "")]
                    if !s.newAccounts.isEmpty { lines.append("New accounts: " + s.newAccounts.joined(separator: ", ")) }
                    if !s.newCategories.isEmpty { lines.append("New categories: " + s.newCategories.joined(separator: ", ")) }
                    incoming = Incoming(restore: false, name: name, data: data, summary: lines + s.warnings, errors: s.errors)
                }
            } catch {
                problem = error.localizedDescription
            }
            busy = false
        }
    }
}

/// A setting with a quiet line under its name.
private struct SettingLine: View {
    let name: String
    let line: String
    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(name).foregroundStyle(Tokens.text)
            Text(line).font(.footnote).foregroundStyle(Tokens.muted)
        }
    }
}

/// The two files other programs read.
private struct ExportList: View {
    let export: (_ kind: String) -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        List {
            Button { go("csv") } label: { SettingLine(name: "Spreadsheet", line: "A CSV file") }
            Button { go("ledger") } label: { SettingLine(name: "Ledger file", line: "For ledger and hledger") }
        }
        .contentMargins(.top, titleGap, for: .scrollContent)
        .navigationTitle("Export")
    }

    private func go(_ kind: String) {
        dismiss()
        export(kind)
    }
}

private struct NameForm: View {
    let api: Api
    let saved: () -> Void
    @State private var first: String
    @State private var last: String
    @State private var problem: String?
    @Environment(\.dismiss) private var dismiss

    init(api: Api, profile: ProfileRead, saved: @escaping () -> Void) {
        self.api = api
        self.saved = saved
        _first = State(initialValue: profile.firstName ?? "")
        _last = State(initialValue: profile.lastName ?? "")
    }

    var body: some View {
        Form {
            TextField("First name", text: $first).textContentType(.givenName)
            TextField("Last name", text: $last).textContentType(.familyName)
            if let problem { Text(problem).foregroundStyle(Tokens.danger) }
            Button("Save") {
                Task {
                    do {
                        _ = try await api.updateProfile(ProfileUpdate(
                            firstName: String(first.trimmingCharacters(in: .whitespaces).prefix(40)),
                            lastName: String(last.trimmingCharacters(in: .whitespaces).prefix(40))))
                        saved()
                        dismiss()
                    } catch {
                        problem = error.localizedDescription
                    }
                }
            }
            .frame(maxWidth: .infinity)
        }
        .contentMargins(.top, titleGap, for: .scrollContent)
        .navigationTitle("Your name")
    }
}

private struct CurrencyList: View {
    let api: Api
    let current: String?
    let saved: () -> Void
    @State private var problem: String?
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        Loaded(key: "currencies", load: { try api.currencies() }) { (list: [CurrencyRead]) in
            List {
                ForEach(list) { c in
                    Button {
                        guard c.code != current else { return }
                        Task {
                            do {
                                _ = try await api.updateProfile(ProfileUpdate(defaultCurrency: c.code))
                                saved()
                                dismiss()
                            } catch {
                                problem = error.localizedDescription
                            }
                        }
                    } label: {
                        HStack {
                            Text("\(c.code) · \(c.name)").foregroundStyle(Tokens.text)
                            Spacer()
                            if c.code == current { Image(systemName: "checkmark") }
                        }
                    }
                }
            }
        }
        .contentMargins(.top, titleGap, for: .scrollContent)
        .navigationTitle("Currency")
        // Not in the list: the one tapped can be far down it.
        .alert("Couldn't change the currency", isPresented: Binding(get: { problem != nil }, set: { if !$0 { problem = nil } })) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(problem ?? "")
        }
    }
}

/// The four types in the person's order, dragged into place; each move is saved at once, as on the web.
private struct TypeOrderList: View {
    let api: Api
    let saved: () -> Void
    @State private var order: [String]
    @State private var problem: String?

    init(api: Api, start: [String], saved: @escaping () -> Void) {
        self.api = api
        self.saved = saved
        _order = State(initialValue: start)
    }

    var body: some View {
        List {
            Section {
                ForEach(order, id: \.self) { key in
                    HStack(spacing: 12) {
                        IconTile(name: key)
                        Text(typeLabels[key] ?? key)
                    }
                }
                .onMove { from, to in
                    let before = order
                    order.move(fromOffsets: from, toOffset: to)
                    let next = order
                    Task {
                        do {
                            _ = try await api.updateProfile(ProfileUpdate(accountTypeOrder: next))
                            problem = nil
                            saved()
                        } catch {
                            order = before
                            problem = error.localizedDescription
                        }
                    }
                }
            } footer: {
                Text(problem ?? "Accounts and the pickers list the types in this order.")
                    .foregroundStyle(problem == nil ? Tokens.muted : Tokens.danger)
            }
        }
        .environment(\.editMode, .constant(.active))
        .contentMargins(.top, titleGap, for: .scrollContent)
        .navigationTitle("Order of account types")
    }
}

/// What an import or a restore would do, then the go-ahead; errors mean nothing can be saved.
private struct IncomingSheet: View {
    let api: Api
    let file: Incoming
    let saved: () -> Void
    @State private var busy = false
    @State private var problem: String?
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            List {
                if file.errors.isEmpty {
                    Section { ForEach(file.summary, id: \.self) { Text($0) } }
                    if let problem { Text(problem).foregroundStyle(Tokens.danger) }
                    Button(busy ? "Saving…" : file.restore ? "Restore" : "Import") { go() }
                        .disabled(busy)
                        .frame(maxWidth: .infinity)
                } else {
                    Section("This file can't be \(file.restore ? "restored" : "imported")") {
                        ForEach(file.errors, id: \.self) { Text($0).foregroundStyle(Tokens.danger) }
                    }
                }
            }
            .navigationTitle(file.restore ? "Restore" : "Import")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
        }
    }

    private func go() {
        busy = true
        Task {
            do {
                if file.restore {
                    let s = try await api.restoreFile(name: file.name, file: file.data, dryRun: false)
                    if let first = s.errors.first { throw ApiError(message: first) }
                    saved()
                } else {
                    let s = try await api.importFile(name: file.name, file: file.data, dryRun: false)
                    if let first = s.errors.first { throw ApiError(message: first) }
                    saved()
                }
            } catch {
                problem = error.localizedDescription
            }
            busy = false
        }
    }
}

/// The system share sheet (Files, Drive, Mail…) for a file finode wrote.
struct ShareSheet: UIViewControllerRepresentable {
    let items: [Any]
    /// The person sent it, or kept it somewhere.
    let sent: () -> Void
    func makeUIViewController(context: Context) -> UIActivityViewController {
        let sheet = UIActivityViewController(activityItems: items, applicationActivities: nil)
        sheet.completionWithItemsHandler = { _, done, _, _ in if done { sent() } }
        return sheet
    }
    func updateUIViewController(_ controller: UIActivityViewController, context: Context) {}
}
