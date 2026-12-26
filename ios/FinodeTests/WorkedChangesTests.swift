import XCTest
@testable import Finode

/// shared/examples/worked/changes.json: what each change does to the books on the server. Made on the phone's own rows, one
/// after another, each must come to the same, and be refused in the same words.
final class WorkedChangesTests: XCTestCase {
    private func sorted(_ all: [[String?]]) -> [[Any]] {
        all.sorted { a, b in inOrder(a.map { $0 ?? "null" }.joined(separator: "|"), b.map { $0 ?? "null" }.joined(separator: "|")) }
            .map { $0.map { $0 as Any? ?? NSNull() } }
    }

    private func said(_ rows: Rows, _ move: KeptMove) -> [String: Any] {
        ["date": move.date, "note": move.note as Any? ?? NSNull(),
         "legs": sorted(rows.legs.filter { $0.moveId == move.id }.map { [$0.envelopeId, $0.amount] })]
    }

    private func after(_ rows: Rows, _ action: Action) -> [String: Any] {
        if case .move(let id, _) = action { return ["move": rows.moves.first { $0.id == id }.map { said(rows, $0) } as Any? ?? NSNull()] }
        let names = Dictionary(uniqueKeysWithValues: rows.tags.map { ($0.id, $0.name) })
        let entry = rows.entries.first { $0.id == action.id }.map { entry -> [String: Any] in
            [
                "comment": entry.comment as Any? ?? NSNull(), "date": entry.date, "payee": entry.payee as Any? ?? NSNull(),
                "related_id": entry.relatedId as Any? ?? NSNull(),
                "lines": sorted(rows.lines.filter { $0.transactionId == entry.id }.map { [$0.accountId, $0.side, $0.amount, $0.postedOn] }),
                "moves": rows.moves.filter { $0.transactionId == entry.id }.map { said(rows, $0) },
                "tags": rows.entryTags.filter { $0.transactionId == entry.id }.map { names[$0.tagId]! }.sorted(by: inOrder),
            ]
        }
        return ["entry": entry as Any? ?? NSNull(), "tags": names.values.sorted(by: inOrder),
                "related_to_it": rows.entries.filter { $0.relatedId == action.id }.map(\.id).sorted(by: inOrder)]
    }

    private func text(_ answer: Any) throws -> String {
        String(decoding: try JSONSerialization.data(withJSONObject: answer, options: [.sortedKeys, .prettyPrinted]), as: UTF8.self)
    }

    func testEveryChangeDoesWhatItDoesOnTheServer() throws {
        let example = try workedExample("changes")
        var rows = try Tables().with(workedRows(try workedExample("household")), without: []).rows
        var now = Date(timeIntervalSince1970: 1_789_020_000)
        let steps = example["steps"] as! [[String: Any]]
        XCTAssertGreaterThan(steps.count, 30)
        for step in steps {
            let about = step["about"] as! String
            let action = try Api.decoder.decode(Action.self, from: JSONSerialization.data(withJSONObject: step["action"]!))
            // As it is kept on the phone, and goes over the wire.
            XCTAssertEqual(try Api.decoder.decode(Action.self, from: Api.encoder.encode(action)), action, about)
            now += 1
            var refused: String?
            do { rows = try rows.with(action, now: now, today: example["today"] as! String) } catch let refusal as Refused { refused = refusal.message }
            XCTAssertEqual(step["refused"] as? String, refused, about)
            XCTAssertEqual(try text(step["after"]!), try text(after(rows, action)), about)
            XCTAssertTrue(grouped(rows.legs, by: \.moveId).allSatisfy { $0.items.map { amountValue($0.amount) }.total() == 0 }, about)
        }
    }
}
