import SwiftUI
import UIKit
import XCTest
@testable import Finode

/// Money with a contact has a card with the system's switch, Inside budget, and outside the budget the envelope that pays (the
/// owner's choice, 2026-12-30). Drawn in a real window from the worked examples' answers.
@MainActor
final class BudgetRowTests: XCTestCase {
    private let base = "http://127.0.0.1:9"
    private let today = "2026-09-10"
    private let form = "/api/views/entry-form"
    private var window: UIWindow?
    private var answers: [String: Any] = [:]

    override func setUp() async throws {
        let example = try workedExample("household")
        let day = try XCTUnwrap((example["days"] as? [[String: Any]])?.first { $0["today"] as? String == today })
        for page in try XCTUnwrap(day["pages"] as? [[String: Any]]) { answers[page["path"] as! String] = page["answer"] }
    }

    override func tearDown() {
        window?.isHidden = true
        window = nil
        ViewCache().clear()
        super.tearDown()
    }

    func testLendingFromAContactsPageStartsOutsideTheBudgetAndCanBePutInside() async throws {
        let start = form + "?move=lend&outside=1&with="
        let path = try XCTUnwrap(answers.keys.sorted().first { $0.hasPrefix(start) })
        let window = try await show(["move": "lend", "outside": "1", "with": String(path.dropFirst(start.count))], try XCTUnwrap(answers[path]))
        let inside = try XCTUnwrap(views(UISwitch.self, in: window).first, "No Inside budget switch")
        XCTAssertFalse(inside.isOn)
        let before = rows(window)
        inside.setOn(true, animated: false)
        inside.sendActions(for: .valueChanged)
        try await Task.sleep(for: .milliseconds(1000))
        XCTAssertEqual(views(UISwitch.self, in: window).first?.isOn, true)
        XCTAssertEqual(rows(window), before - 1, "The envelope's row goes")
    }

    func testAnEntryWithNoContactHasNoSuchChoice() async throws {
        let window = try await show([:], try XCTUnwrap(answers[form]))
        XCTAssertFalse(views(UITextField.self, in: window).isEmpty, "The form never opened")
        XCTAssertTrue(views(UISwitch.self, in: window).isEmpty)
    }

    /// Temporary: prints the page for a look at it.
    func testPrintsTheRecordPage() async throws {
        for dark in [false, true] {
            let window = try await show([:], try XCTUnwrap(answers[form]))
            window.overrideUserInterfaceStyle = dark ? .dark : .light
            try await Task.sleep(for: .milliseconds(1500))
            let format = UIGraphicsImageRendererFormat()
            format.scale = 1.5
            let picture = UIGraphicsImageRenderer(bounds: window.bounds, format: format).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: true) }
            let text = Array(try XCTUnwrap(picture.jpegData(compressionQuality: 0.6)).base64EncodedString())
            for at in stride(from: 0, to: text.count, by: 800) { print("PIC\(dark ? "D" : "L") \(String(format: "%04d", at / 800)) \(String(text[at..<min(at + 800, text.count)]))") }
        }
    }

    /// How many rows the form's list has.
    private func rows(_ window: UIWindow) -> Int {
        guard let list = views(UICollectionView.self, in: window).first else { return 0 }
        return (0..<list.numberOfSections).map { list.numberOfItems(inSection: $0) }.reduce(0, +)
    }

    /// The form as `ask` opens it, on what the server answered to it, given time to settle.
    private func show(_ ask: [String: String], _ answer: Any) async throws -> UIWindow {
        let data = try JSONSerialization.data(withJSONObject: answer)
        // The query's parts come in any order.
        for order in orders(ask.map { "\($0.key)=\($0.value)" }) {
            ViewCache().write(base + form + (order.isEmpty ? "" : "?" + order.joined(separator: "&")), data)
        }
        let made = Changes()
        let api = Api(base: URL(string: base)!, changes: made, booksFile: noBooks(), onSession: { _ in })
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        let window = UIWindow(windowScene: scene)
        self.window = window
        window.rootViewController = UIHostingController(rootView: AddScreen(api: api, books: Books(today: today, currency: "INR"), ask: ask, onSaved: {})
            .environmentObject(made).tint(Tokens.text))
        window.makeKeyAndVisible()
        try await Task.sleep(for: .milliseconds(2000))
        return window
    }

    private func orders(_ parts: [String]) -> [[String]] {
        parts.isEmpty ? [[]] : parts.indices.flatMap { i in
            var rest = parts
            let first = rest.remove(at: i)
            return orders(rest).map { [first] + $0 }
        }
    }

    private func views<V: UIView>(_ type: V.Type, in view: UIView) -> [V] {
        ((view as? V).map { [$0] } ?? []) + view.subviews.flatMap { views(type, in: $0) }
    }
}
