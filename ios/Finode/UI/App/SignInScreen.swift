import SwiftUI

private let minPassword = 8

/// Saves a backup of the books that are not kept in the phone's Files app, before anything is changed.
func putAside(_ file: Data, as name: String, in folder: URL) throws {
    do {
        try file.write(to: folder.appendingPathComponent(name), options: .atomic)
    } catch {
        throw ApiError(message: "finode couldn’t save the backup on this phone, so nothing was changed. Free some space, then try again.")
    }
}

/// Turns sync on: sign in, or (where this server allows it) sign up, with an invite code or with a code emailed to the
/// person. The server checks everything again. When the phone and the account both have books, the person picks.
struct SignInScreen: View {
    let api: Api
    @Environment(\.dismiss) private var dismiss
    @State private var options = AuthOptions(signupEnabled: false, testNotice: false)
    @State private var signingUp: Bool
    @State private var email = ""
    @State private var password = ""
    @State private var confirm = ""
    @State private var invite = ""
    @State private var accept = false
    /// A code was emailed, and is asked for before anything else.
    @State private var confirming = false
    @State private var code = ""
    /// The password was right, and the person's authenticator app is asked for a code (two-step sign-in).
    @State private var secondStep = false
    @State private var stuck = false
    @State private var busy = false
    @State private var error: String?
    @State private var note: String?
    @State private var web: WebPage?
    /// What the phone and the account have, until the person picks one.
    @State private var both: TwoBooks?

    init(api: Api, new: Bool) {
        self.api = api
        _signingUp = State(initialValue: new)
    }

    var body: some View {
        // iOS's own form, as Settings has: the fields are one group, the words around them its headings and notes.
        Form {
            if secondStep { secondStepSections } else if confirming { codeSections } else { formSections }
            Section {
                Button("Privacy policy") { web = WebPage(url: api.web("/privacy")) }
                Button("Help") { web = WebPage(url: api.web("/help")) }
            }
        }
        .pageList()
        .scrollDismissesKeyboard(.interactively)
        .navigationTitle(secondStep ? "Enter your code" : signingUp ? "Create an account" : "Sign in")
        .bigTitle()
        .alert("Your account already has books", isPresented: Binding(get: { both != nil }, set: { if !$0 { both = nil } }), presenting: both) { _ in
            Button("Use my account’s") { keep(phones: false) }.keyboardShortcut(.defaultAction)
            Button("Use this phone’s") { keep(phones: true) }
            Button("Cancel", role: .cancel) { Task { await api.keepNeither() } }
        } message: {
            Text("This phone has \(said($0.phone)). Your account has \(said($0.account)). finode saves a backup of the ones you don’t keep in the Files app.")
        }
        .sheet(item: $web) { WebSheet(page: $0).ignoresSafeArea() }
        .task { options = await api.options() }
    }

    private var isOpen: Bool { options.signupOpen == true }

    private func said(_ size: BooksSize) -> String {
        (size.accounts == 1 ? "1 account" : "\(size.accounts) accounts") + " and "
            + (size.entries == 1 ? "1 transaction" : "\(size.entries.formatted()) transactions")
    }

    /// Goes on with the books the person picked, once a backup of the others is safe on the phone.
    private func keep(phones: Bool) {
        run {
            let (name, file) = try await api.leftBehind(phones: phones)
            try putAside(file, as: name, in: .documentsDirectory)
            try await api.keep(phones: phones)
            dismiss()
        }
    }

    @ViewBuilder private var messages: some View {
        if let note { Text(note).font(.body).foregroundStyle(Tokens.text).textCase(nil) }
        if let error { Text(error).font(.body).foregroundStyle(Tokens.danger).textCase(nil) }
    }

    @ViewBuilder private var formSections: some View {
        Section {
            TextField("Email", text: $email)
                .textContentType(signingUp ? .emailAddress : .username)
                .keyboardType(.emailAddress)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
            SecureField(signingUp ? "Password (\(minPassword) characters or more)" : "Password", text: $password)
                .textContentType(signingUp ? .newPassword : .password)
                .onSubmit { if !signingUp { submit() } }
            if signingUp {
                SecureField("Confirm password", text: $confirm).textContentType(.newPassword)
                if !isOpen {
                    TextField("Invite code", text: $invite)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                }
            }
        } footer: {
            if signingUp && !isOpen { Text("You need an invite code.") }
        }
        if signingUp && options.testNotice {
            Section {
                Text("\(Text("This is a test. ").bold())This is a test version run by a person, not a company. Your data is stored on a server I can technically access, but I won't look at it unless you ask me to help with a problem. Data may be reset. Nothing here is financial advice.")
                    .font(.subheadline)
                Toggle("I understand this is a test and have read the notice above.", isOn: $accept).switchGreen()
                    .font(.subheadline)
            }
        }
        Section {
            Button(action: submit) {
                Text(buttonTitle).font(.headline).frame(maxWidth: .infinity).padding(.vertical, 4)
            }
            .buttonStyle(.inkProminent)
            .controlSize(.large)
            .disabled(busy || email.trimmingCharacters(in: .whitespaces).isEmpty || password.isEmpty)
            .onPaper()
        } header: {
            messages
        }
        Section {
            if options.signupEnabled || signingUp {
                Button(signingUp ? "I already have an account" : "Create an account") {
                    signingUp.toggle()
                    error = nil
                    note = nil
                }
            }
            // The reset link is emailed and opens finode on the web, so a forgotten password is handled there.
            if options.resetEnabled && !signingUp {
                Button("Forgotten your password?") { web = WebPage(url: api.web("/forgot")) }
            }
        }
    }

    /// Two-step sign-in: what the authenticator app shows.
    @ViewBuilder private var secondStepSections: some View {
        CodeSection(label: "Code", code: $code, start: true) {
            Text("Open your authenticator app and type the code for finode.").font(.body)
        }
        Section {
            Button(action: giveCode) {
                Text(busy ? "Signing in…" : "Sign in").font(.headline).frame(maxWidth: .infinity).padding(.vertical, 4)
            }
            .buttonStyle(.inkProminent)
            .controlSize(.large)
            .disabled(busy || code.count < CodeField.length)
            .onPaper()
        } header: {
            messages
        }
        Section {
            if !stuck { Button("I can’t get a code") { stuck = true } }
            Button("Back") { startOver() }
        } footer: {
            if stuck { Text("Without the app, only the person who runs this finode can let you in, once they know it is you.") }
        }
        .disabled(busy)
    }

    /// The last step of an open sign-up.
    @ViewBuilder private var codeSections: some View {
        Section {
            TextField("Code", text: $code)
                .textContentType(.oneTimeCode)
                .keyboardType(.numberPad)
        } header: {
            Text("Enter the code we emailed to \(email.trimmingCharacters(in: .whitespaces)).").textCase(nil)
        } footer: {
            Text("No email? Look in spam. If you already have an account, sign in instead.")
        }
        Section {
            Button(action: confirmCode) {
                Text(busy ? "One moment…" : "Confirm").font(.headline).frame(maxWidth: .infinity).padding(.vertical, 4)
            }
            .buttonStyle(.inkProminent)
            .controlSize(.large)
            .disabled(busy || code.trimmingCharacters(in: .whitespaces).isEmpty)
            .onPaper()
        } header: {
            messages
        }
        Section {
            Button("Send a new code", action: sendCode)
            Button("Back") {
                confirming = false
                error = nil
                note = nil
            }
        }
        .disabled(busy)
    }

    private var buttonTitle: String {
        switch (busy, signingUp) {
        case (true, true): return "Creating your account…"
        case (true, false): return "Signing in…"
        case (false, true): return "Create account"
        case (false, false): return "Sign in"
        }
    }

    private var problem: String? {
        guard signingUp else { return nil }
        if !email.contains("@") { return "Enter a valid email address." }
        if password.count < minPassword { return "Use at least \(minPassword) characters for the password." }
        if password != confirm { return "The passwords do not match." }
        if options.testNotice && !accept { return "Please read the notice and tick the box to continue." }
        return nil
    }

    private func submit() {
        guard !busy else { return }
        if let problem { error = problem; return }
        busy = true
        error = nil
        note = nil
        Task {
            do {
                if signingUp {
                    let form = SignUpBody(email: email.trimmingCharacters(in: .whitespaces), password: password,
                                          confirmPassword: confirm, inviteCode: invite.trimmingCharacters(in: .whitespaces),
                                          accept: accept)
                    switch try await api.signUp(form) {
                    case .signedIn: dismiss()
                    case .codeEmailed: askForCode()
                    case .signInNext:
                        signingUp = false
                        note = "Your account is ready. Sign in to continue."
                    }
                } else {
                    both = try await api.signIn(email: email, password: password)
                    if both == nil { dismiss() }
                }
            } catch let refused as ApiError where refused.code == "email-not-confirmed" {
                askForCode() // signed up, but the emailed code was never entered
            } catch let refused as ApiError where refused.code == "code-needed" {
                code = ""
                stuck = false
                secondStep = true
            } catch {
                self.error = error.localizedDescription
            }
            busy = false
        }
    }

    private func askForCode() {
        code = ""
        confirming = true
    }

    private func giveCode() {
        run {
            do {
                both = try await api.giveCode(code)
                if both == nil { dismiss() }
            } catch {
                let refused = error as? ApiError
                if refused?.offline != true { code = "" } // it is good for once only
                // Too long ago: the password is asked for again, and this says why.
                if refused?.code == "session-ended" { secondStep = false }
                throw error
            }
        }
    }

    /// Back to the password.
    private func startOver() {
        secondStep = false
        error = nil
        note = nil
    }

    private func confirmCode() {
        run {
            try await api.confirmSignUp(email: email, code: code, password: password)
            dismiss()
        }
    }

    private func sendCode() {
        run {
            try await api.sendSignUpCode(email: email)
            note = "A new code is on its way."
        }
    }

    private func run(_ work: @escaping @MainActor () async throws -> Void) {
        guard !busy else { return }
        busy = true
        error = nil
        note = nil
        Task { @MainActor in
            do { try await work() } catch { self.error = error.localizedDescription }
            busy = false
        }
    }
}
