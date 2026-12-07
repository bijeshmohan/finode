import SwiftUI

/// Lets the API tell the app it signed out, without holding the app alive.
private final class ModelRef: @unchecked Sendable {
    weak var model: AppModel?
}

/// The app's one API client and whether there is a session.
@MainActor
final class AppModel: ObservableObject {
    @Published var signedIn: Bool
    let api: Api

    init() {
        let address = Bundle.main.object(forInfoDictionaryKey: "FinodeAPIURL") as? String ?? "http://localhost:8000"
        let ref = ModelRef()
        api = Api(base: URL(string: address)!) { Task { @MainActor in ref.model?.signedIn = false } }
        signedIn = api.hasSession
        ref.model = self
    }
}

@main
struct FinodeApp: App {
    @StateObject private var model = AppModel()

    var body: some Scene {
        WindowGroup {
            Group {
                if model.signedIn {
                    SignedIn(api: model.api)
                } else {
                    SignInScreen(api: model.api) { model.signedIn = true }
                }
            }
            .tint(Tokens.text)
        }
    }
}
