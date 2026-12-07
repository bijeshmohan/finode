import SwiftUI

struct SignInScreen: View {
    let api: Api
    let onSignedIn: () -> Void
    @State private var email = ""
    @State private var password = ""
    @State private var busy = false
    @State private var error: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Spacer()
            Text("finode").font(.largeTitle.weight(.semibold)).foregroundStyle(Tokens.text)
            Text("Sign in to your books").foregroundStyle(Tokens.muted)
            TextField("Email", text: $email)
                .textContentType(.username)
                .keyboardType(.emailAddress)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .padding(12)
                .background(Tokens.surface, in: RoundedRectangle(cornerRadius: 10))
            SecureField("Password", text: $password)
                .textContentType(.password)
                .padding(12)
                .background(Tokens.surface, in: RoundedRectangle(cornerRadius: 10))
                .onSubmit(submit)
            if let error { Text(error).foregroundStyle(Tokens.danger) }
            Button(action: submit) {
                Text(busy ? "Signing in…" : "Sign in").frame(maxWidth: .infinity).padding(.vertical, 6)
            }
            .buttonStyle(.borderedProminent)
            .disabled(busy || email.trimmingCharacters(in: .whitespaces).isEmpty || password.isEmpty)
            Spacer()
        }
        .font(.body)
        .padding(24)
        .background(Tokens.bg.ignoresSafeArea())
    }

    private func submit() {
        guard !busy else { return }
        busy = true
        error = nil
        Task {
            do {
                try await api.signIn(email: email, password: password)
                onSignedIn()
            } catch {
                self.error = error.localizedDescription
            }
            busy = false
        }
    }
}
