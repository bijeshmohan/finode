import SwiftUI
import UIKit
import XCTest
@testable import Finode

/// Temporary: pictures of the Add page in the job's log.
@MainActor
final class AddPictures: XCTestCase {
    func testPictures() async throws {
        let base = "http://127.0.0.1:9", today = "2026-09-10"
        let example = try workedExample("household")
        let day = try XCTUnwrap((example["days"] as? [[String: Any]])?.first { $0["today"] as? String == today })
        var paths: [(String, [String: Any])] = []
        for page in try XCTUnwrap(day["pages"] as? [[String: Any]]) {
            let path = page["path"] as! String
            guard path.hasPrefix("/api/views/entry-form"), let answer = page["answer"] as? [String: Any] else { continue }
            paths.append((path, answer))
            ViewCache().write(base + path, try JSONSerialization.data(withJSONObject: answer, options: .fragmentsAllowed))
        }
        let outbox = Outbox(file: FileManager.default.temporaryDirectory.appendingPathComponent("outbox-pictures.json"))
        let made = Changes()
        let api = Api(base: URL(string: base)!, outbox: outbox, changes: made, onSignedOut: {})
        let repeats = paths.filter { $0.0.contains("repeat=") }
        func ask(_ kind: String, envelopes: Bool) -> [String: String]? {
            let found = repeats.first { ($0.1["kind"] as? String) == kind && (!envelopes || !(($0.1["envelope_rows"] as? [Any]) ?? []).isEmpty) }
            return found.map { ["repeat": String($0.0.split(separator: "=").last!)] }
        }
        let many = repeats.max { (($0.1["to_rows"] as? [Any]) ?? []).count < (($1.1["to_rows"] as? [Any]) ?? []).count }
        let cases: [(String, [String: String]?, Kind?, Bool)] = [
            ("1-start", [:], .expense, false), ("2-expense", ask("expense", envelopes: true), nil, false),
            ("3-transfer", ask("transfer", envelopes: false), nil, false), ("4-income-dark", ask("income", envelopes: false), nil, true),
            ("5-many", many.map { ["repeat": String($0.0.split(separator: "=").last!)] }, nil, false), ("6-dark", [:], .expense, true),
        ]
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        for (name, ask, kind, dark) in cases {
            guard let ask else { print("PIC \(name) none"); continue }
            let window = UIWindow(windowScene: scene)
            window.overrideUserInterfaceStyle = dark ? .dark : .light
            window.rootViewController = UIHostingController(rootView:
                AddScreen(api: api, books: Books(today: today, currency: "INR"), ask: ask, startKind: kind, onSaved: {})
                    .environmentObject(outbox).environmentObject(made))
            window.makeKeyAndVisible()
            try await Task.sleep(for: .milliseconds(2500))
            let format = UIGraphicsImageRendererFormat()
            format.scale = 1.5
            let picture = UIGraphicsImageRenderer(bounds: window.bounds, format: format).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: true) }
            var text = try XCTUnwrap(picture.jpegData(compressionQuality: 0.7)).base64EncodedString()[...]
            while !text.isEmpty {
                print("PIC \(name) \(text.prefix(900))")
                text = text.dropFirst(900)
            }
            window.isHidden = true
        }
    }
}
