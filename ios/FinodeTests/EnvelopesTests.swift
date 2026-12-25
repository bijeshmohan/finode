import XCTest
@testable import Finode

/// The envelope pages read the server's answers as they are (classic envelopes, 2026-12-17), and the Fill sheet sends
/// each envelope's id as it came.
final class EnvelopesTests: XCTestCase {
    func testTheEnvelopesPageReads() throws {
        let json = #"""
        {"unallocated": "-120.50", "cash": "5000.00", "in_envelopes": "5120.50", "short_total": "2403.00",
         "show_intro": false, "has_budget_accounts": true,
         "short": [{"envelope_id": "a1", "name": "Toys", "balance": "-2403.00",
                    "short": true, "last_kind": "spend", "last_amount": "2403.00", "last_date": "2026-12-12",
                    "percent": null}],
         "rows": [{"envelope_id": "b2", "name": "Food", "balance": "2758.40", "short": false,
                   "last_kind": "fill", "last_amount": "5000.00", "last_date": "2026-12-01", "percent": 55}],
         "to_sort": 3, "to_file_total": "700.00"}
        """#
        let v = try Api.decoder.decode(EnvelopesView.self, from: Data(json.utf8))
        XCTAssertEqual(v.short.first?.name, "Toys")
        XCTAssertEqual(v.rows.first?.percent, 55)
        XCTAssertEqual(v.rows.first?.id, "b2")
        XCTAssertEqual(v.toSort, 3)
        XCTAssertEqual(EnvelopeNeed.all(v), [.unallocated("-120.50"), .short(v.short[0]), .sort(count: 3, total: "700.00")])
        XCTAssertEqual(v.fullest?.id, "b2")
    }

    /// No card saying ₹0, and no Credit Dues line while nothing is owed (the owner's choice, 2026-12-23).
    func testNothingNeedsYouWhenAllIsInEnvelopes() throws {
        func page(credit: String) throws -> EnvelopesView {
            let json = #"""
            {"unallocated": "0.00", "cash": "100.00", "in_envelopes": "100.00", "short_total": "0.00", "show_intro": false,
             "has_budget_accounts": true, "short": [], "to_sort": 0, "to_file_total": "0.00",
             "rows": [{"envelope_id": "b2", "name": "Food", "balance": "100.00", "short": false}], "credit": \#(credit)}
            """#
            return try Api.decoder.decode(EnvelopesView.self, from: Data(json.utf8))
        }
        let calm = try page(credit: #"{"envelope_id": "c1", "name": "Credit Dues", "balance": "0.00", "short": false, "owed": "0.00"}"#)
        XCTAssertEqual(EnvelopeNeed.all(calm), [])
        XCTAssertNil(calm.creditLineRow)
        let owing = try page(credit: #"{"envelope_id": "c1", "name": "Credit Dues", "balance": "40.00", "short": false, "owed": "40.00"}"#)
        XCTAssertEqual(EnvelopeNeed.all(owing), [])
        XCTAssertEqual(owing.creditLineRow?.id, "c1")
        let short = try page(credit: #"{"envelope_id": "c1", "name": "Credit Dues", "balance": "10.00", "short": true, "to_cover": "30.00", "owed": "40.00"}"#)
        XCTAssertEqual(EnvelopeNeed.all(short).map(\.id), ["short-c1"])
        XCTAssertNil(short.creditLineRow)
    }

    func testAnEnvelopesRegisterSaysWhatEachLineDid() throws {
        let json = #"""
        {"envelope": {"envelope_id": "b2", "name": "Food", "balance": "2758.40", "short": false},
         "month": {"month": "2026-12", "current": true, "opening": "0.00", "closing": "2758.40", "filled": "5000.00",
                   "spent": "1741.60", "moved_out": "500.00"},
         "closed": false, "others": [],
         "lines": [
           {"date": "2026-12-17", "kind": "spend", "amount": "-412.00", "balance": "2758.40", "transaction_id": "t1",
            "payee": "Swiggy"},
           {"date": "2026-12-12", "kind": "move_out", "amount": "-500.00", "balance": "3170.40", "move_id": "m2",
            "other_envelope_id": "g1", "other_name": "Gifts"},
           {"date": "2026-12-01", "kind": "fill", "amount": "5000.00", "balance": "5000.00", "move_id": "m1"}]}
        """#
        let v = try Api.decoder.decode(EnvelopeView.self, from: Data(json.utf8))
        XCTAssertEqual(v.lines.map(\.title), ["Swiggy", "Moved to Gifts", "Filled from Unallocated"])
        XCTAssertEqual(v.lines.first?.transactionId, "t1")
        XCTAssertEqual([v.month.filled, v.month.spent, v.month.movedOut], ["5000.00", "1741.60", "500.00"])
    }

    func testCreditDuesReads() throws {
        let row = #"{"envelope_id": "c1", "name": "Credit Dues", "balance": "1200.00", "short": false}"#
        let page = #"""
        {"unallocated": "0.00", "cash": "0.00", "in_envelopes": "0.00", "short_total": "0.00", "show_intro": false,
         "has_budget_accounts": true, "short": [], "rows": [], "credit": \#(row)}
        """#
        let v = try Api.decoder.decode(EnvelopesView.self, from: Data(page.utf8))
        XCTAssertEqual(v.credit?.id, "c1")
        let money = { (value: String) in "₹\(value)" }
        let dues = try XCTUnwrap(v.credit)
        XCTAssertEqual(creditLine(dues, money: money), "Kept for what you owe on credit")
        XCTAssertEqual(creditLine(EnvelopeRowRead(envelopeId: "c1", name: "Credit Dues", balance: "0.00", short: false), money: money),
                       "Nothing owed on credit")
        XCTAssertEqual(creditLine(EnvelopeRowRead(envelopeId: "c1", name: "Credit Dues", balance: "-5.00", short: false), money: money),
                       "You have paid more than you owe")
        let shortRow = #"{"envelope_id": "c1", "name": "Credit Dues", "balance": "200.00", "short": true, "to_cover": "100.00", "owed": "300.00"}"#
        let short = try Api.decoder.decode(EnvelopeRowRead.self, from: Data(shortRow.utf8))
        XCTAssertEqual(creditLine(short, money: money), "Holds ₹200.00 of ₹300.00 owed")
        XCTAssertEqual(rowFigure(short), "-100.00")
        XCTAssertEqual(rowFigure(dues), "1200.00")
        let one = #"""
        {"envelope": \#(row), "month": {"month": "2026-12", "current": true, "opening": "0.00", "closing": "1200.00",
         "filled": "2000.00", "spent": "800.00", "moved_out": "0.00"}, "closed": false, "system": true, "others": [],
         "lines": [{"date": "2026-12-17", "kind": "repaid", "amount": "-800.00", "balance": "1200.00"},
                   {"date": "2026-12-12", "kind": "reserved", "amount": "2000.00", "balance": "2000.00"}]}
        """#
        let e = try Api.decoder.decode(EnvelopeView.self, from: Data(one.utf8))
        XCTAssertEqual(e.system, true)
        XCTAssertEqual(e.lines.map(\.title), ["Repaid", "Spent on credit"])
    }

    func testAFillSendsEachEnvelopesIdAsItCame() throws {
        let id = "3f2a9c1e-0b4d-4e5f-8a7b-6c5d4e3f2a1b"
        let data = try Api.encoder.encode(EnvelopeFillBody(fills: [id: "500"]))
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: [String: String]])
        XCTAssertEqual(json["fills"]?[id], "500")
    }

    func testAMoveFromUnallocatedSendsNoFrom() throws {
        let data = try Api.encoder.encode(EnvelopeMoveBody(fromEnvelopeId: nil, toEnvelopeId: "b2", amount: "10", allowShort: true))
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        XCTAssertNil(json["from_envelope_id"])
        XCTAssertEqual(json["to_envelope_id"] as? String, "b2")
        XCTAssertEqual(json["allow_short"] as? Bool, true)
    }

    func testAMergeSaysWhatWillMove() throws {
        let json = #"""
        {"dry_run": true, "merged": false, "source": "Snacks", "into": "Food", "balance_moved": "-200.00",
         "into_balance": "500.00", "balance_after": "300.00", "entries_moved": 1, "fills_moved": 3, "moves_dropped": 1}
        """#
        let m = try Api.decoder.decode(EnvelopeMerge.self, from: Data(json.utf8))
        XCTAssertEqual(m.balanceAfter, "300.00")
        XCTAssertTrue(m.says.hasPrefix("Food takes over 1 entry and 3 fills and moves from Snacks, and Snacks is deleted."))
    }

    func testAnEntrysPartsRead() throws {
        let json = #"""
        {"transaction_id": "t1", "kind": "expense", "total": "1000.00", "split": "600.00", "left": "400.00",
         "parts": [{"category_id": "c1", "name": "Groceries", "icon": "cart", "tint": null, "amount": "600.00"}],
         "editable": true, "reason": null}
        """#
        let c = try Api.decoder.decode(CategorySplit.self, from: Data(json.utf8))
        XCTAssertEqual(c.parts.first?.id, "c1")
        XCTAssertEqual(c.left, "400.00")
        let body = try Api.encoder.encode(CategorySplitBody(parts: [CategoryPartBody(categoryId: "c1", amount: "600")]))
        let sent = try XCTUnwrap(JSONSerialization.jsonObject(with: body) as? [String: [[String: String]]])
        XCTAssertEqual(sent["parts"]?.first?["category_id"], "c1")
        let envelopes = try Api.encoder.encode(EnvelopeSplitBody(parts: [EnvelopePartBody(envelopeId: "e1", amount: "300")]))
        let out = try XCTUnwrap(JSONSerialization.jsonObject(with: envelopes) as? [String: [[String: String]]])
        XCTAssertEqual(out["parts"]?.first?["envelope_id"], "e1")
    }

    func testTheWidgetsFiguresRead() throws {
        let json = #"""
        {"greeting": "Good morning", "month": "2026-12", "spent": "900.00", "watch": [], "steps": null,
         "glance": {"has_budget": true, "left": "100.00", "spent": "900.00", "assigned": "1000.00", "of": "1000.00", "percent": 90, "pace": 74}}
        """#
        let v = try Api.decoder.decode(HomeView.self, from: Data(json.utf8))
        XCTAssertEqual(v.month, "2026-12")
        XCTAssertEqual(v.glance.left, "100.00")
        XCTAssertTrue(v.glance.hasBudget)
    }
}
