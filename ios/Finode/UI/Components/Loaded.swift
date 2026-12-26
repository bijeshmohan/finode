import SwiftUI

/// Reads a view (again whenever `key` changes) and shows it. The copy the phone kept of it shows at once, and the
/// server's answer replaces it when it comes (2026-12-13: pages open instantly); placeholder shapes only when the phone
/// has no copy yet, the error with Try again only when there is nothing to show. `fresh` waits for the server: for a
/// form whose fields start from what it reads.
struct Loaded<T, Content: View>: View {
    let key: String
    var fresh = false
    /// What the page is about ("account"), when it can have been deleted meanwhile.
    var gone: String? = nil
    let load: () async throws -> T
    @ViewBuilder let content: (T) -> Content
    @State private var state: Load<T> = .loading
    @State private var attempt = 0
    /// The server says there is no such thing.
    @State private var missing = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        Group {
            switch state {
            case .loading: Placeholder().transition(.opacity)
            case .failed(let message):
                if let gone, missing {
                    GoneError(what: gone).transition(.opacity)
                } else {
                    LoadError(message: message) { attempt += 1 }.transition(.opacity)
                }
            case .loaded(let value): content(value).transition(.arrive)
            }
        }
        .animation(reduceMotion ? nil : .easeOut(duration: 0.35), value: state.phase)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Tokens.bg)
        .task(id: "\(key)-\(attempt)") {
            let opened = await openSaved(state, fresh: fresh, load)
            // A read another has replaced says nothing: a list scrolled on meanwhile would shrink back.
            if Task.isCancelled { return }
            state = opened
            do {
                let value = try await load()
                if !Task.isCancelled { state = .loaded(value) }
            } catch {
                if Task.isCancelled { return }
                // What is showing stays (the phone's copy, offline); the error only where there is nothing.
                if case .loaded = state { return }
                missing = [404, 422].contains((error as? ApiError)?.status)
                state = .failed(error.localizedDescription)
            }
        }
    }
}

/// What a page shows while the server is asked: the phone's copy of the same read when it has one, else what already
/// shows when it is the same page read again (after a change), else the placeholder.
@MainActor
func openSaved<T>(_ current: Load<T>, fresh: Bool, _ load: () async throws -> T) async -> Load<T> {
    if !fresh, let copy = await savedCopy(load) { return .loaded(copy) }
    if case .loaded = current { return current }
    return .loading
}

/// The end of a list with more to come: the next part comes by itself as this nears the screen, with nothing to tap (the
/// owner's choice, 2026-12-24, replacing "Show more"). A button only when that failed. Give it an `id` with how many
/// rows are listed, so that each part ends in a new one, which appears only when the person gets there.
struct LoadsMore: View {
    let failed: Bool
    let retry: () -> Void
    let more: () -> Void

    /// The row whose appearing asks for the next part, some way before the end, so that the scroll rarely meets it.
    static func early<Row: Identifiable>(_ rows: [Row]) -> Row.ID? { rows.dropLast(10).last?.id }

    var body: some View {
        Group {
            if failed {
                VStack(spacing: 8) {
                    Text("Couldn’t load the rest.").font(.footnote).foregroundStyle(Tokens.muted)
                    Button("Try again", action: retry)
                }
            } else {
                ProgressView().accessibilityLabel("Loading").onAppear(perform: more)
            }
        }
        .frame(maxWidth: .infinity)
        .onPaper()
    }
}
