import SwiftUI
import UIKit
import XCTest
@testable import Finode

/// A switch that is on is the system's green, light and dark, not the app's ink tint: near-white in dark mode, it hid the
/// white knob (2026-12-27).
@MainActor
final class SwitchTests: XCTestCase {
    private var window: UIWindow?
    private var before: Any?

    override func setUp() {
        super.setUp()
        before = UserDefaults.standard.object(forKey: BillReminders.key)
        UserDefaults.standard.set(true, forKey: BillReminders.key)
    }

    override func tearDown() {
        UserDefaults.standard.set(before, forKey: BillReminders.key)
        window?.isHidden = true
        window = nil
        super.tearDown()
    }

    func testASwitchThatIsOnIsGreen() async throws {
        for look in [UIUserInterfaceStyle.light, .dark] {
            let (red, green, blue) = try await track(look)
            XCTAssertGreaterThan(green, red + 60, "\(look == .dark ? "dark" : "light"): \(red) \(green) \(blue)")
            XCTAssertGreaterThan(green, blue + 60, "\(look == .dark ? "dark" : "light"): \(red) \(green) \(blue)")
        }
    }

    /// Temporary: what a switch without the fix looks like to the same check.
    func testPlain() async throws {
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        let window = UIWindow(windowScene: scene)
        window.overrideUserInterfaceStyle = .dark
        self.window = window
        window.rootViewController = UIHostingController(rootView: List { Toggle("Plain", isOn: .constant(true)) }.tint(Tokens.text))
        window.makeKeyAndVisible()
        try await Task.sleep(for: .milliseconds(2000))
        let on = try XCTUnwrap(views(UISwitch.self, in: window).first)
        let at = on.convert(on.bounds, to: window)
        let picture = UIGraphicsImageRenderer(bounds: window.bounds).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: true) }
        print("PLAIN \(try colour(picture, CGPoint(x: at.minX + at.width * 0.2, y: at.midY)))")
    }

    /// The colour of Settings' switch that is on, left of its knob.
    private func track(_ look: UIUserInterfaceStyle) async throws -> (Int, Int, Int) {
        let made = Changes()
        let api = Api(base: URL(string: "http://127.0.0.1:9")!, changes: made, booksFile: noBooks(), onSession: { _ in })
        let opened = await api.open(currency: "INR")
        XCTAssertTrue(opened)
        let books = Books(today: "2026-12-27", currency: "INR")
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        self.window?.isHidden = true
        let window = UIWindow(windowScene: scene)
        window.overrideUserInterfaceStyle = look
        self.window = window
        window.rootViewController = UIHostingController(rootView: NavigationStack {
            SettingsScreen(api: api, books: books, who: Who(email: nil), changes: 0, changed: {})
        }.environmentObject(made).tint(Tokens.text))
        window.makeKeyAndVisible()
        try await Task.sleep(for: .milliseconds(2000))
        // The switches are under the first screenful.
        let list = try XCTUnwrap(views(UICollectionView.self, in: window).first)
        list.scrollToItem(at: IndexPath(item: 0, section: list.numberOfSections - 1), at: .bottom, animated: false)
        try await Task.sleep(for: .milliseconds(1000))
        let on = try XCTUnwrap(views(UISwitch.self, in: window).first(where: \.isOn), "No switch is on")
        let at = on.convert(on.bounds, to: window)
        let picture = UIGraphicsImageRenderer(bounds: window.bounds).image { _ in
            window.drawHierarchy(in: window.bounds, afterScreenUpdates: true)
        }
        let name = look == .dark ? "dark" : "light"
        let jpeg = try XCTUnwrap(picture.jpegData(compressionQuality: 0.6)).base64EncodedString()
        var rest = Substring(jpeg)
        while !rest.isEmpty { print("PICTURE \(name) \(rest.prefix(900))"); rest = rest.dropFirst(900) }
        return try colour(picture, CGPoint(x: at.minX + at.width * 0.2, y: at.midY))
    }

    private func colour(_ picture: UIImage, _ point: CGPoint) throws -> (Int, Int, Int) {
        let spot = CGRect(x: (point.x * picture.scale).rounded(), y: (point.y * picture.scale).rounded(), width: 1, height: 1)
        let image = try XCTUnwrap(picture.cgImage?.cropping(to: spot))
        var px = [UInt8](repeating: 0, count: 4)
        let context = try XCTUnwrap(CGContext(data: &px, width: 1, height: 1, bitsPerComponent: 8, bytesPerRow: 4,
                                              space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        context.draw(image, in: CGRect(x: 0, y: 0, width: 1, height: 1))
        return (Int(px[0]), Int(px[1]), Int(px[2]))
    }

    private func views<V: UIView>(_ type: V.Type, in view: UIView) -> [V] {
        ((view as? V).map { [$0] } ?? []) + view.subviews.flatMap { views(type, in: $0) }
    }
}
