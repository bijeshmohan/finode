import SwiftUI

/// How things stand between this phone and the server, for the line under Settings' Sync row and on the Sync page.
func syncLine(synced: Bool, own: Bool, email: String?, waiting: Int, stuck: Int, online: Bool, old: Bool = false) -> String {
    if !synced { return own ? "Your books are only on this phone. Back them up, or turn on sync." : "Paused: sign in again to go on." }
    let state: String
    if old {
        state = "Update finode to go on syncing."
    } else if stuck > 0 {
        state = stuck == 1 ? "1 change needs you." : "\(stuck) changes need you."
    } else if waiting > 0 {
        state = waiting == 1 ? "1 change waits to sync." : "\(waiting) changes wait to sync."
    } else {
        state = online ? "Up to date." : "Up to date when you were last online."
    }
    return email.map { "\(state) Signed in as \($0)." } ?? state
}

/// Sync: what it gives and how to turn it on; once on, who is signed in, Sync now, how they sign in (two-step sign-in,
/// signing out their other devices) and Turn off sync. An app too old for the server says so in place of it all.
struct SyncScreen: View {
    let api: Api
    let who: Who
    @Environment(\.synced) private var synced
    @EnvironmentObject private var made: Changes
    @StateObject private var online = Online()
    /// Whether the books are only this phone's; not known for a moment as the page opens.
    @State private var own: Bool?
    @State private var leaving = false
    /// Whether signing in asks for a code as well; not known with no network.
    @State private var twoStep: Bool?
    @State private var signingOut = false
    @State private var othersOut = false
    /// What went wrong with the rows under "Signing in".
    @State private var refused: String?
    @Environment(\.openURL) private var openURL
    @State private var busy = false
    @State private var problem: String?

    var body: some View {
        List {
            if synced, made.old == nil {
                Section {
                    if let email = who.email { LabeledContent("Signed in as", value: email) }
                    Button(busy ? "Syncing…" : "Sync now") {
                        run { if try await !api.sendWaiting() { throw ApiError(message: "Some changes still wait. finode tries again by itself.") } }
                    }
                } footer: {
                    Text(problem ?? syncLine(synced: true, own: false, email: nil, waiting: made.unsent.count, stuck: made.stuck.count, online: online.connected))
                        .foregroundStyle(problem == nil ? Tokens.muted : Tokens.danger)
                }
                .disabled(busy)
                Section {
                    NavigationLink(value: Page.twoStep) { LabeledContent("Two-step sign-in", value: twoStep.map { $0 ? "On" : "Off" } ?? "") }
                    Button("Sign out other devices") { signingOut = true }
                } header: {
                    Text("Signing in")
                } footer: {
                    if let refused {
                        Text(refused).foregroundStyle(Tokens.danger)
                    } else if othersOut {
                        Text("Your other devices are signed out.")
                    }
                }
                .disabled(busy)
                Section { Button("Turn off sync", role: .destructive) { leaving = true } }.disabled(busy)
            }
        }
        .pageList()
        .whenEmpty(synced && made.old != nil) {
            EmptyPage(symbol: "arrow.down.circle", title: "Update finode to sync",
                      text: "This version is too old for finode’s server. Your books are here, and what you do meanwhile is sent once you have updated.") {
                if let update = made.old?.update { Button("Update") { openURL(update) }.buttonStyle(.inkProminent) }
            }
        }
        .whenEmpty(!synced && own != nil) {
            if own == true {
                EmptyPage(symbol: "arrow.triangle.2.circlepath", title: "Sync your books",
                          text: "Use finode on your other phones and on the web, always with the same books. They are then kept on finode’s server too.") {
                    ways("Create an account", new: true) { NavigationLink("Sign in", value: Page.signIn(new: false)) }
                }
            } else {
                EmptyPage(symbol: "arrow.triangle.2.circlepath", title: "Sync is paused",
                          text: problem ?? "You were signed out. Your books are here, and what you do meanwhile is sent once you sign in again.") {
                    ways("Sign in", new: false) { Button("Turn off sync") { leaving = true } }
                }
            }
        }
        .navigationTitle("Sync")
        .bigTitle()
        .task(id: synced) { own = await api.ownBooks() }
        .task(id: synced) { if synced { twoStep = (try? await api.twoStep()) ?? twoStep } }
        .alert("Sign out other devices?", isPresented: $signingOut) {
            Button("Sign out other devices") {
                run({ refused = $0 }) {
                    othersOut = false
                    try await api.signOutOthers()
                    othersOut = true
                }
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("You stay signed in here. Your other devices are signed out within the hour: a phone keeps its books, and stops syncing until you sign in again. An AI assistant that signed in has to be connected again.")
        }
        .alert("Turn off sync?", isPresented: $leaving) {
            Button("Turn off", role: .destructive) {
                run {
                    try await api.stopSync()
                    own = await api.ownBooks()
                }
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("Your books stay on this phone, and in your account as they are now. What you do on one no longer reaches the other.\(lost)")
        }
    }

    private func ways(_ first: String, new: Bool, @ViewBuilder other: () -> some View) -> some View {
        VStack(spacing: 14) {
            NavigationLink(first, value: Page.signIn(new: new)).buttonStyle(.inkProminent)
            other().buttonStyle(.plain).fontWeight(.semibold)
        }
    }

    private var lost: String {
        switch made.stuck.count {
        case 0: ""
        case 1: " The change that couldn’t be saved is dropped."
        default: " The \(made.stuck.count) changes that couldn’t be saved are dropped."
        }
    }

    private func run(_ work: @escaping @MainActor () async throws -> Void) { run({ problem = $0 }, work) }

    private func run(_ tell: @escaping @MainActor (String?) -> Void, _ work: @escaping @MainActor () async throws -> Void) {
        guard !busy else { return }
        busy = true
        tell(nil)
        Task { @MainActor in
            do { try await work() } catch { tell(error.localizedDescription) }
            busy = false
        }
    }
}
