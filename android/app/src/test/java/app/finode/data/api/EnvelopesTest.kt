package app.finode.data.api

import app.finode.money.groupingFor
import app.finode.ui.envelopes.EnvelopeNeed
import app.finode.ui.envelopes.creditLine
import app.finode.ui.envelopes.creditRow
import app.finode.ui.envelopes.envelopeNeeds
import app.finode.ui.envelopes.fullestEnvelope
import app.finode.ui.envelopes.rowFigure
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test

/** The envelope pages read the server's answers as they are (classic envelopes, 2026-12-17), and a move from
 * Unallocated sends no from. */
class EnvelopesTest {
    private val json = Json { ignoreUnknownKeys = true; explicitNulls = false; encodeDefaults = true }

    @Test
    fun everyLineOfTheRegisterSaysWhatItWas() {
        fun line(kind: String, more: String = "") =
            json.decodeFromString(EnvelopeLine.serializer(), """{"date": "2026-12-12", "kind": "$kind", "amount": "1", "balance": "1"$more}""").title
        val food = ", \"other_name\": \"Food\""
        val said = listOf(
            "Filled from Unallocated" to line("fill"), "Back to Unallocated" to line("take_back"),
            "Moved from Food" to line("move_in", food), "Moved to Food" to line("move_out", food), "Moved to Unallocated" to line("move_out"),
            "Refund" to line("refund"), "Spent on credit" to line("reserved"), "Repaid" to line("repaid"), "Spent" to line("spend"),
            "Taj" to line("refund", ", \"payee\": \"Taj\""), "Lunch" to line("spend", ", \"note\": \"Lunch\""),
        )
        for ((wanted, title) in said) assertEquals(wanted, title)
    }

    @Test
    fun theEnvelopesPageReads() {
        val v = json.decodeFromString(
            EnvelopesView.serializer(),
            """
            {"unallocated": "-120.50", "cash": "5000.00", "in_envelopes": "5120.50", "short_total": "2403.00",
             "show_intro": false, "has_budget_accounts": true,
             "short": [{"envelope_id": "a1", "name": "Toys", "icon": "puzzle", "tint": null, "balance": "-2403.00",
                        "short": true, "last_kind": "spend", "last_amount": "2403.00", "last_date": "2026-12-12"}],
             "rows": [{"envelope_id": "b2", "name": "Food", "icon": "utensils", "balance": "2758.40", "short": false,
                       "last_kind": "fill", "last_amount": "5000.00", "last_date": "2026-12-17"}],
             "to_sort": 2, "to_file_total": "300.00"}
            """,
        )
        assertEquals("Toys", v.short.first().name)
        assertEquals("b2", v.rows.first().envelopeId)
        assertEquals(2, v.toSort)
        assertEquals(
            listOf(EnvelopeNeed.Unallocated("-120.50"), EnvelopeNeed.Short(v.short.first()), EnvelopeNeed.ToSort(2, "300.00")),
            envelopeNeeds(v),
        )
        assertEquals("b2", fullestEnvelope(v)?.envelopeId)
    }

    /** No card saying ₹0, and no Credit Dues line while nothing is owed (the owner's choice, 2026-12-23). */
    @Test
    fun nothingNeedsYouWhenAllIsInEnvelopes() {
        val dues = EnvelopeRowRead("c1", "Credit Dues", "0.00", owed = "0.00")
        val calm = EnvelopesView(unallocated = "0.00", rows = listOf(EnvelopeRowRead("b2", "Food", "100.00")), credit = dues)
        assertEquals(emptyList<EnvelopeNeed>(), envelopeNeeds(calm))
        assertEquals(null, creditRow(calm))
        val owing = calm.copy(credit = dues.copy(balance = "40.00", owed = "40.00"))
        assertEquals(emptyList<EnvelopeNeed>(), envelopeNeeds(owing))
        assertEquals("c1", creditRow(owing)?.envelopeId)
        val short = calm.copy(credit = dues.copy(balance = "10.00", owed = "40.00", short = true, toCover = "30.00"))
        assertEquals(listOf(EnvelopeNeed.Short(short.credit!!)), envelopeNeeds(short))
        assertEquals(null, creditRow(short))
    }

    @Test
    fun anEnvelopesRegisterSaysWhatEachLineDid() {
        val v = json.decodeFromString(
            EnvelopeView.serializer(),
            """
            {"envelope": {"envelope_id": "b2", "name": "Food", "icon": "utensils", "balance": "2758.40", "short": false},
             "month": {"month": "2026-12", "current": true, "opening": "0.00", "closing": "2758.40", "filled": "5000.00",
                       "spent": "1741.60", "moved_out": "500.00"},
             "closed": false, "others": [],
             "lines": [
               {"date": "2026-12-17", "kind": "spend", "amount": "-412.00", "balance": "2758.40", "transaction_id": "t1", "payee": "Swiggy"},
               {"date": "2026-12-12", "kind": "move_out", "amount": "-500.00", "balance": "3170.40", "other_name": "Gifts"},
               {"date": "2026-12-01", "kind": "fill", "amount": "5000.00", "balance": "5000.00"}]}
            """,
        )
        assertEquals(listOf("Swiggy", "Moved to Gifts", "Filled from Unallocated"), v.lines.map { it.title })
    }

    @Test
    fun creditDuesReads() {
        val row = """{"envelope_id": "c1", "name": "Credit Dues", "balance": "1200.00", "short": false}"""
        val v = json.decodeFromString(EnvelopesView.serializer(), """{"unallocated": "0.00", "credit": $row}""")
        assertEquals("c1", v.credit?.envelopeId)
        val money = { value: String -> "₹$value" }
        assertEquals("Kept for what you owe on credit", creditLine(v.credit!!, money))
        assertEquals("Nothing owed on credit", creditLine(v.credit!!.copy(balance = "0.00"), money))
        assertEquals("You have paid more than you owe", creditLine(v.credit!!.copy(balance = "-5.00"), money))
        val short = """{"envelope_id": "c1", "name": "Credit Dues", "balance": "200.00", "short": true,
            "to_cover": "100.00", "owed": "300.00"}"""
        val dues = json.decodeFromString(EnvelopeRowRead.serializer(), short)
        assertEquals("Holds ₹200.00 of ₹300.00 owed", creditLine(dues, money))
        assertEquals("-100.00", rowFigure(dues))
        assertEquals("1200.00", rowFigure(v.credit!!))
        val e = json.decodeFromString(
            EnvelopeView.serializer(),
            """
            {"envelope": $row, "system": true,
             "month": {"month": "2026-12", "current": true, "opening": "0.00", "closing": "1200.00", "filled": "2000.00",
                       "spent": "800.00", "moved_out": "0.00"},
             "lines": [{"date": "2026-12-17", "kind": "repaid", "amount": "-800.00", "balance": "1200.00"},
                       {"date": "2026-12-12", "kind": "reserved", "amount": "2000.00", "balance": "2000.00"}]}
            """,
        )
        assertEquals(true, e.system)
        assertEquals(listOf("Repaid", "Spent on credit"), e.lines.map { it.title })
    }

    @Test
    fun aMoveFromUnallocatedSendsNoFrom() {
        val body = json.parseToJsonElement(json.encodeToString(EnvelopeMoveBody.serializer(), EnvelopeMoveBody(toEnvelopeId = "b2", amount = "10"))).jsonObject
        assertFalse(body.containsKey("from_envelope_id"))
        assertEquals("b2", body["to_envelope_id"]?.jsonPrimitive?.content)
        assertEquals("false", body["allow_short"]?.jsonPrimitive?.content)
    }

    @Test
    fun aMergeSaysWhatWillMove() {
        val m = json.decodeFromString(
            EnvelopeMerge.serializer(),
            """
            {"dry_run": true, "merged": false, "source": "Snacks", "into": "Food", "balance_moved": "-200.00",
             "into_balance": "500.00", "balance_after": "300.00", "entries_moved": 1, "fills_moved": 3, "moves_dropped": 1}
            """,
        )
        assertEquals("300.00", m.balanceAfter)
        assertEquals("Food takes over 1 entry and 3 fills and moves from Snacks, and Snacks is deleted.", m.says.substringBefore(" Unallocated"))
    }

    @Test
    fun anEntrysPartsRead() {
        val c = json.decodeFromString(
            CategorySplit.serializer(),
            """
            {"transaction_id": "t1", "kind": "expense", "total": "1000.00", "split": "600.00", "left": "400.00",
             "parts": [{"category_id": "c1", "name": "Groceries", "icon": "cart", "tint": null, "amount": "600.00"}],
             "editable": true, "reason": null}
            """,
        )
        assertEquals("c1", c.parts.first().categoryId)
        assertEquals("400.00", c.left)
        val sent = json.parseToJsonElement(
            json.encodeToString(EnvelopeSplitBody.serializer(), EnvelopeSplitBody(listOf(EnvelopePartBody("e1", "300")))),
        ).jsonObject
        assertEquals("{\"envelope_id\":\"e1\",\"amount\":\"300\"}", sent["parts"].toString().removePrefix("[").removeSuffix("]"))
    }

    @Test
    fun theWidgetsFiguresRead() {
        val v = json.decodeFromString(
            HomeView.serializer(),
            """
            {"greeting": "Good morning", "month": "2026-12", "spent": "900.00", "watch": [], "steps": null,
             "glance": {"has_budget": true, "left": "100.00", "spent": "900.00", "assigned": "1000.00", "of": "1000.00", "percent": 90, "pace": 74}}
            """,
        )
        assertEquals("2026-12", v.month)
        assertEquals("100.00", v.glance.left)
        assertEquals(true, v.glance.hasBudget)
    }
}
