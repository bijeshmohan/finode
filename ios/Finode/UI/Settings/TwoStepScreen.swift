import SwiftUI

/// Two-step sign-in: the key goes into an authenticator app (the phone's own Passwords, or another by copying it), and the
/// first code from it turns it on. Once on, a code turns it off.
struct TwoStepScreen: View {
    let api: Api
    @Environment(\.dismiss) private var dismiss
    @Environment(\.openURL) private var openURL
    @State private var on: Bool?
    @State private var key: TwoStepSetup?
    @State private var code = ""
    @State private var copied = false
    @State private var busy = false
    @State private var problem: String?
    /// The page itself could not be read.
    @State private var failed: String?
    @State private var attempt = 0

    var body: some View {
        Group {
            if let failed {
                LoadError(message: failed) { attempt += 1 }
            } else if let on {
                Form {
                    if !on, let key { keySection(key) }
                    codeSections(on)
                }
                .pageList()
                .scrollDismissesKeyboard(.interactively)
            } else {
                ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity).background(Tokens.bg)
            }
        }
        .navigationTitle("Two-step sign-in")
        .bigTitle()
        // Coming back from the authenticator app keeps the key it was given.
        .task(id: attempt) { if on == nil { await read() } }
    }

    private func keySection(_ key: TwoStepSetup) -> some View {
        Section {
            // `apple-otpauth` is the phone's own Passwords, whichever app the person uses for codes otherwise.
            Button("Add to Passwords") { if let link = URL(string: "apple-\(key.uri)") { openURL(link) } }
            Button {
                UIPasteboard.general.setItems([[UIPasteboard.typeAutomatic: key.secret]],
                                              options: [.localOnly: true, .expirationDate: Date(timeIntervalSinceNow: 120)])
                copied = true
            } label: {
                HStack {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(copied ? "Key copied" : "Copy the key")
                        Text(spaced(key.secret)).font(.footnote.monospaced()).foregroundStyle(Tokens.muted)
                    }
                    Spacer()
                    Image(systemName: copied ? "checkmark" : "doc.on.doc").foregroundStyle(Tokens.muted).accessibilityHidden(true)
                }
            }
            .accessibilityLabel(copied ? "Key copied" : "Copy the key")
        } header: {
            Text("After your password, finode asks for a code only your authenticator app shows.").font(.body).textCase(nil)
        }
    }

    @ViewBuilder private func codeSections(_ on: Bool) -> some View {
        Section {
            CodeField(label: "The code it shows", code: $code).onPaper()
        } header: {
            if on {
                Text("It is on: signing in asks for a code from your authenticator app. To turn it off, type the code.").font(.body).textCase(nil)
            } else {
                Text("The code it shows")
            }
        }
        Section {
            Button { turn(on) } label: {
                Text(on ? "Turn off" : "Turn on").font(.headline).frame(maxWidth: .infinity).padding(.vertical, 4)
            }
            .buttonStyle(.inkProminent)
            .controlSize(.large)
            .disabled(busy || code.count < CodeField.length)
            .onPaper()
        } header: {
            if let problem { Text(problem).font(.body).foregroundStyle(Tokens.danger).textCase(nil) }
        } footer: {
            if !on {
                Text("Your other devices are asked to sign in again. Keep the app when you change phones: without it, only the person who runs this finode can let you back in.")
                    .padding(.top, 8)
            }
        }
    }

    /// In fours, as people read a key aloud or type it.
    private func spaced(_ secret: String) -> String {
        stride(from: 0, to: secret.count, by: 4).map { String(secret.dropFirst($0).prefix(4)) }.joined(separator: " ")
    }

    private func read() async {
        failed = nil
        do {
            let now = try await api.twoStep()
            if !now { key = try await api.startTwoStep() }
            on = now
        } catch is CancellationError {
        } catch {
            failed = error.localizedDescription
        }
    }

    private func turn(_ on: Bool) {
        guard !busy else { return }
        busy = true
        problem = nil
        Task { @MainActor in
            do {
                let now = try await api.turnTwoStep(factorId: on ? nil : key?.factorId, code: code)
                if now != on { dismiss() } else { problem = "It could not be turned off just now. Try again in a moment." }
            } catch {
                problem = error.localizedDescription
                // The key was left too long: a new one, which the authenticator app has to be given again.
                if (error as? ApiError)?.code == "start-again", let new = try? await api.startTwoStep() {
                    key = new
                    copied = false
                }
            }
            code = ""
            busy = false
        }
    }
}
