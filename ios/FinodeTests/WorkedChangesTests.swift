import XCTest
@testable import Finode

/// shared/examples/worked/changes.json: what each change does to the books on the server. Made on the phone's own rows, one
/// after another, each must come to the same, and be refused in the same words.
final class WorkedChangesTests: XCTestCase {
    private func sorted(_ all: [[String?]]) -> [[Any]] {
        all.sorted { a, b in inOrder(a.map { $0 ?? "null" }.joined(separator: "\0"), b.map { $0 ?? "null" }.joined(separator: "\0")) }
            .map { $0.map { $0 as Any? ?? NSNull() } }
    }

    private func said(_ rows: Rows, _ move: KeptMove) -> [String: Any] {
        ["date": move.date, "note": move.note as Any? ?? NSNull(),
         "legs": sorted(rows.legs.filter { $0.moveId == move.id }.map { [$0.envelopeId, $0.amount] })]
    }

    private func after(_ rows: Rows, _ action: Action) -> [String: Any] {
        if case .move(let id, _) = action { return ["move": rows.moves.first { $0.id == id }.map { said(rows, $0) } as Any? ?? NSNull()] }
        if case .books(let action) = action { return after(rows, action) }
        if case .contacts(let action) = action {
            switch action {
            case .add, .change, .archive, .restore, .remove: return [:]
            case .open, .changeOpening, .settle, .forgive: break
            }
        }
        return ["entry": entry(rows, action.id), "tags": rows.tags.map(\.name).sorted(by: inOrder),
                "related_to_it": rows.entries.filter { $0.relatedId == action.id }.map(\.id).sorted(by: inOrder)]
    }

    private func after(_ rows: Rows, _ action: BooksAction) -> [String: Any] {
        func account(_ id: String, entry entryId: String? = nil) -> [String: Any] {
            let kept = rows.accounts.first { $0.id == id }.map { one -> [String: Any] in
                ["bill_rounding": one.billRounding, "closed_on": one.closedOn as Any? ?? NSNull(), "details": one.details as Any? ?? NSNull(),
                 "due_day": one.dueDay as Any? ?? NSNull(), "icon": one.icon as Any? ?? NSNull(), "name": one.name,
                 "parent_id": one.parentId as Any? ?? NSNull(), "statement_day": one.statementDay as Any? ?? NSNull(),
                 "tint": one.tint as Any? ?? NSNull(), "type": one.type as Any? ?? NSNull()]
            }
            return ["account": kept as Any? ?? NSNull(), "entry": entry(rows, entryId)]
        }
        func envelope(_ id: String, legsOf kept: String, closing moveId: String? = nil) -> [String: Any] {
            let days = Dictionary(uniqueKeysWithValues: rows.moves.map { ($0.id, $0.date) })
            let one = rows.envelopes.first { $0.id == id }.map { one -> [String: Any] in
                ["name": one.name, "details": one.details as Any? ?? NSNull(), "closed_on": one.closedOn as Any? ?? NSNull()]
            }
            return ["closing": rows.moves.first { $0.id == moveId }.map { said(rows, $0) } as Any? ?? NSNull(), "envelope": one as Any? ?? NSNull(),
                    "legs": sorted(rows.legs.filter { $0.envelopeId == kept }.map { [days[$0.moveId]!, $0.amount] }), "moves": days.count]
        }
        switch action {
        case .addAccount(let id, _, let entryId, _, _), .changeAccount(let id, _, let entryId, _, _): return account(id, entry: entryId)
        case .closeAccount, .reopenAccount, .deleteAccount, .addCategory, .changeCategory, .removeCategory, .reopenCategory: return account(action.id)
        case .addEnvelope, .changeEnvelope: return envelope(action.id, legsOf: action.id)
        case .removeEnvelope(let id, _, let moveId): return envelope(id, legsOf: id, closing: moveId)
        case .mergeEnvelope(let id, let into): return envelope(id, legsOf: into)
        case .settings:
            let is_ = rows.profile
            return ["profile": ["currency": is_.currency as Any? ?? NSNull(), "first_name": is_.firstName as Any? ?? NSNull(),
                                "last_name": is_.lastName as Any? ?? NSNull(), "types": is_.accountTypeOrder as Any? ?? NSNull()]]
        case .renameTag, .deleteTag:
            let names = Dictionary(uniqueKeysWithValues: rows.tags.map { ($0.id, $0.name) })
            return ["on": sorted(rows.entryTags.map { [names[$0.tagId]!, $0.transactionId] }), "tags": names.values.sorted(by: inOrder)]
        }
    }

    private func entry(_ rows: Rows, _ id: String?) -> Any {
        let names = Dictionary(uniqueKeysWithValues: rows.tags.map { ($0.id, $0.name) })
        let owners = Dictionary(uniqueKeysWithValues: rows.accounts.compactMap { one in one.contactId.map { (one.id, "\(one.type!):\($0)") } })
        return rows.entries.first { $0.id == id }.map { entry -> [String: Any] in
            var said: [String: Any] = [
                "comment": entry.comment as Any? ?? NSNull(), "date": entry.date, "payee": entry.payee as Any? ?? NSNull(),
                "related_id": entry.relatedId as Any? ?? NSNull(),
                "lines": sorted(rows.lines.filter { $0.transactionId == entry.id }.map { [owners[$0.accountId] ?? $0.accountId, $0.side, $0.amount, $0.postedOn] }),
                "moves": rows.moves.filter { $0.transactionId == entry.id }.map { self.said(rows, $0) },
                "tags": rows.entryTags.filter { $0.transactionId == entry.id }.map { names[$0.tagId]! }.sorted(by: inOrder),
            ]
            if let split = rows.splits.first(where: { $0.transactionId == entry.id }) {
                said["split"] = ["date": split.date, "description": split.description, "split_method": split.splitMethod, "total": split.totalAmount,
                                 "shares": sorted(rows.shares.filter { $0.splitId == split.id }.map { [$0.contactId ?? "", $0.shareAmount, $0.shareValue] })]
            }
            return said
        } as Any? ?? NSNull()
    }

    /// Everyone, by id: who they are, their accounts, what is owed and what it came from.
    private func contacts(_ rows: Rows) throws -> [String: String] {
        let evened = Set(rows.dealings.filter { $0.purpose == "netoff" }.map(\.transactionId))
        let dates = Dictionary(uniqueKeysWithValues: rows.entries.map { ($0.id, $0.date) })
        func entry(_ id: String) -> String { evened.contains(id) ? "evened" : id }
        func debt(_ o: KeptObligation) -> [String?] { [o.direction, o.outside ? "outside" : "inside", o.sourceType, entry(o.sourceTransactionId)] }
        return Dictionary(uniqueKeysWithValues: try rows.contacts.map { contact in
            let owed = Dictionary(uniqueKeysWithValues: rows.obligations.filter { $0.contactId == contact.id }.map { ($0.id, $0) })
            let cleared = rows.settlements.compactMap { s in
                owed[s.obligationId].map { debt($0) + [entry(s.settlementTransactionId), dates[s.settlementTransactionId], s.amount] }
            }
            return (contact.id, try text([
                "accounts": sorted(rows.accounts.filter { $0.contactId == contact.id }.map { [$0.type, $0.name] }), "cleared": sorted(cleared),
                "done": sorted(rows.dealings.filter { $0.contactId == contact.id }.map { [$0.purpose, $0.direction, entry($0.transactionId)] }),
                "is": ["archived": contact.archivedAt != nil, "email": contact.email as Any? ?? NSNull(), "name": contact.name,
                       "notes": contact.notes as Any? ?? NSNull(), "phone": contact.phone as Any? ?? NSNull()],
                "owed": sorted(owed.values.map { debt($0) + [$0.originalAmount] }),
            ]))
        })
    }

    /// A phone leaves out what the person did not change, so it clears a detail with an empty text, not with null.
    private func asAPhone(_ action: [String: Any]) -> [String: Any] {
        guard ["change_contact", "change_opening"].contains(action["do"] as! String), let change = action["change"] as? [String: Any] else { return action }
        return action.merging(["change": change.mapValues { $0 is NSNull ? "" : $0 }]) { $1 }
    }

    private func text(_ answer: Any) throws -> String {
        String(decoding: try JSONSerialization.data(withJSONObject: answer, options: [.sortedKeys, .prettyPrinted]), as: UTF8.self)
    }

    func testEveryChangeDoesWhatItDoesOnTheServer() throws {
        let example = try workedExample("changes")
        var rows = try Tables().with(workedRows(try workedExample("household")), without: []).rows
        var now = Date(timeIntervalSince1970: 1_789_020_000)
        let steps = example["steps"] as! [[String: Any]]
        XCTAssertGreaterThan(steps.count, 150)
        var known = try contacts(rows)
        for step in steps {
            let about = step["about"] as! String
            var asked = asAPhone(step["action"] as! [String: Any])
            // The form always says what is in a new account; the examples may leave it out.
            if let new = asked["account"] as? [String: Any] { asked["account"] = ["balance": "0"].merging(new) { $1 } }
            let action = try Api.decoder.decode(Action.self, from: JSONSerialization.data(withJSONObject: asked))
            // As it is kept on the phone, and goes over the wire.
            XCTAssertEqual(try Api.decoder.decode(Action.self, from: Api.encoder.encode(action)), action, about)
            now += 1
            var refused: String?
            do { rows = try rows.with(action, now: now, today: example["today"] as! String) } catch let refusal as Refused { refused = refusal.message }
            XCTAssertEqual(step["refused"] as? String, refused, about)
            var expected = step["after"] as! [String: Any]
            let changed = try (expected.removeValue(forKey: "contacts") as? [String: Any] ?? [:]).mapValues { $0 is NSNull ? "gone" : try text($0) }
            XCTAssertEqual(try text(expected), try text(after(rows, action)), about)
            let now = try contacts(rows)
            let others = Set(now.keys).union(known.keys).filter { now[$0] != known[$0] }
            XCTAssertEqual(changed, Dictionary(uniqueKeysWithValues: others.map { ($0, now[$0] ?? "gone") }), "\(about): contacts")
            known = now
            XCTAssertTrue(grouped(rows.legs, by: \.moveId).allSatisfy { $0.items.map { amountValue($0.amount) }.total() == 0 }, about)
        }
    }
}
