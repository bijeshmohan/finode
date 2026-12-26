import SafariServices
import SwiftUI

/// A page of finode on the web, opened inside the app.
struct WebPage: Identifiable {
    let url: URL
    var id: String { url.absoluteString }
}

/// Safari's own page inside the app: App Review wants an account deleted, and a password reset, without being sent off
/// to the browser. finode sees nothing of what is typed there.
struct WebSheet: UIViewControllerRepresentable {
    let page: WebPage

    func makeUIViewController(context: Context) -> SFSafariViewController { SFSafariViewController(url: page.url) }
    func updateUIViewController(_ controller: SFSafariViewController, context: Context) {}
}
