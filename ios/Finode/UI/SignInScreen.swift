import SwiftUI

private let minPassword = 8

/// Sign in, or (where this server allows it) sign up with an invite code. The server checks everything again.
struct SignInScreen: View {
    let api: Api
    let onSignedIn: () -> Void
    @State private var options = AuthOptions(signupEnabled: false, testNotice: false)
    @State private var signingUp = false
    @State private var email = ""
    @State private var password = ""
    @State private var confirm = ""
    @State private var invite = ""
    @State private var accept = false
    @State private var busy = false
    @State private var error: String?
    @State private var note: String?

    var body: some View {
        // iOS's own form, as Settings has: the fields are one group, the words around them its headings and notes.
        Form {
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
                    TextField("Invite code", text: $invite)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                }
            } header: {
                VStack(alignment: .leading, spacing: 6) {
                    Text("finode").font(.largeTitle.weight(.bold)).foregroundStyle(Tokens.text).accessibilityAddTraits(.isHeader)
                    Text(signingUp ? "Create your account. finode is invite-only for now." : "Sign in to your books")
                        .font(.body).foregroundStyle(Tokens.muted)
                }
                .textCase(nil)
                .padding(.bottom, 10)
            }
            if signingUp && options.testNotice {
                Section {
                    Text("\(Text("This is a test. ").bold())This is a test version run by a person, not a company. Your data is stored on a server I can technically access, but I won't look at it unless you ask me to help with a problem. Data may be reset. Nothing here is financial advice.")
                        .font(.subheadline)
                    Toggle("I understand this is a test and have read the notice above.", isOn: $accept)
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
                if let note { Text(note).font(.body).foregroundStyle(Tokens.text).textCase(nil) }
                if let error { Text(error).font(.body).foregroundStyle(Tokens.danger).textCase(nil) }
            }
            Section {
                if options.signupEnabled || signingUp {
                    Button(signingUp ? "I have an account: sign in" : "New here? Create an account") {
                        signingUp.toggle()
                        error = nil
                        note = nil
                    }
                }
                // The reset link is emailed and opens finode on the web, so a forgotten password is handled there.
                if options.resetEnabled && !signingUp {
                    Link("Forgotten your password?", destination: api.web("/forgot"))
                }
            }
            Section {
                Link("Privacy policy", destination: api.web("/privacy"))
                Link("Help", destination: api.web("/help"))
            }
        }
        .scrollContentBackground(.hidden)
        .scrollDismissesKeyboard(.interactively)
        .background(Tokens.bg.ignoresSafeArea())
        .task { options = await api.options() }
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
                    if try await api.signUp(form) {
                        onSignedIn()
                    } else {
                        signingUp = false
                        note = "Your account is ready. Sign in to continue."
                    }
                } else {
                    try await api.signIn(email: email, password: password)
                    onSignedIn()
                }
            } catch {
                self.error = error.localizedDescription
            }
            busy = false
        }
    }
}
