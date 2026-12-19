import XCTest
@testable import Finode

/// The envelope pages read the server's answers as they are (classic envelopes, 2026-12-17), and the Fill sheet sends
/// each envelope's id as it came.
final class EnvelopesTests: XCTestCase {
    func testTheEnvelopesPageReads() throws {
        let json = #"""
        {"unallocated": "-120.50", "cash": "5000.00", "in_envelopes": "5120.50", "short_total": "2403.00",
         "show_intro": false, "has_budget_accounts": true,
         "short": [{"category_id": "a1", "name": "Toys", "icon": "puzzle", "tint": null, "balance": "-2403.00",
                    "short": true, "last_kind": "spend", "last_amount": "2403.00", "last_date": "2026-12-12",
                    "percent": null}],
         "rows": [{"category_id": "b2", "name": "Food", "icon": "utensils", "balance": "2758.40", "short": false,
                   "last_kind": "fill", "last_amount": "5000.00", "last_date": "2026-12-01", "percent": 55}],
         "to_categorise": {"count": 0, "spent": "0.00", "earned": "0.00"}}
        """#
        let v = try Api.decoder.decode(EnvelopesView.self, from: Data(json.utf8))
        XCTAssertEqual(v.short.first?.name, "Toys")
        XCTAssertEqual(v.rows.first?.percent, 55)
        XCTAssertEqual(v.rows.first?.id, "b2")
        let books = Books(today: "2026-12-17", currency: "INR")
        XCTAssertEqual(lastLine(v.rows[0], books), "Filled ₹5,000 · \(shortDate("2026-12-01", today: "2026-12-17"))")
    }

    func testAnEnvelopesRegisterSaysWhatEachLineDid() throws {
        let json = #"""
        {"envelope": {"category_id": "b2", "name": "Food", "icon": "utensils", "balance": "2758.40", "short": false},
         "filled_this_month": "5000.00", "spent_this_month": "1741.60", "moved_out_this_month": "500.00",
         "closed": false, "others": [],
         "lines": [
           {"date": "2026-12-17", "kind": "spend", "amount": "-412.00", "balance": "2758.40", "transaction_id": "t1",
            "payee": "Swiggy"},
           {"date": "2026-12-12", "kind": "move_out", "amount": "-500.00", "balance": "3170.40", "move_id": "m2",
            "other_category_id": "g1", "other_name": "Gifts"},
           {"date": "2026-12-01", "kind": "fill", "amount": "5000.00", "balance": "5000.00", "move_id": "m1"}]}
        """#
        let v = try Api.decoder.decode(EnvelopeView.self, from: Data(json.utf8))
        XCTAssertEqual(v.lines.map(\.title), ["Swiggy", "Moved to Gifts", "Filled from Unallocated"])
        XCTAssertEqual(v.lines.first?.transactionId, "t1")
    }

    func testAFillSendsEachEnvelopesIdAsItCame() throws {
        let id = "3f2a9c1e-0b4d-4e5f-8a7b-6c5d4e3f2a1b"
        let data = try Api.encoder.encode(EnvelopeFillBody(fills: [id: "500"]))
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: [String: String]])
        XCTAssertEqual(json["fills"]?[id], "500")
    }

    func testAMoveFromUnallocatedSendsNoFrom() throws {
        let data = try Api.encoder.encode(EnvelopeMoveBody(fromCategoryId: nil, toCategoryId: "b2", amount: "10", allowShort: true))
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        XCTAssertNil(json["from_category_id"])
        XCTAssertEqual(json["to_category_id"] as? String, "b2")
        XCTAssertEqual(json["allow_short"] as? Bool, true)
    }
}
