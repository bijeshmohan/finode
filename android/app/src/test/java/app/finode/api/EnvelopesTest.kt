package app.finode.api

import app.finode.money.groupingFor
import app.finode.ui.Books
import app.finode.ui.lastLine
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
    fun theEnvelopesPageReads() {
        val v = json.decodeFromString(
            EnvelopesView.serializer(),
            """
            {"unallocated": "-120.50", "cash": "5000.00", "in_envelopes": "5120.50", "short_total": "2403.00",
             "show_intro": false, "has_budget_accounts": true,
             "short": [{"category_id": "a1", "name": "Toys", "icon": "puzzle", "tint": null, "balance": "-2403.00",
                        "short": true, "last_kind": "spend", "last_amount": "2403.00", "last_date": "2026-12-12"}],
             "rows": [{"category_id": "b2", "name": "Food", "icon": "utensils", "balance": "2758.40", "short": false,
                       "last_kind": "fill", "last_amount": "5000.00", "last_date": "2026-12-17", "percent": 55}],
             "to_categorise": {"count": 0, "spent": "0.00", "earned": "0.00"}}
            """,
        )
        assertEquals("Toys", v.short.first().name)
        assertEquals(55, v.rows.first().percent)
        val books = Books("2026-12-17", "INR", groupingFor("INR"))
        assertEquals("Filled ₹5,000 · today", lastLine(v.rows.first(), books))
    }

    @Test
    fun anEnvelopesRegisterSaysWhatEachLineDid() {
        val v = json.decodeFromString(
            EnvelopeView.serializer(),
            """
            {"envelope": {"category_id": "b2", "name": "Food", "icon": "utensils", "balance": "2758.40", "short": false},
             "filled_this_month": "5000.00", "spent_this_month": "1741.60", "moved_out_this_month": "500.00",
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
    fun aMoveFromUnallocatedSendsNoFrom() {
        val body = json.parseToJsonElement(json.encodeToString(EnvelopeMoveBody.serializer(), EnvelopeMoveBody(toCategoryId = "b2", amount = "10"))).jsonObject
        assertFalse(body.containsKey("from_category_id"))
        assertEquals("b2", body["to_category_id"]?.jsonPrimitive?.content)
        assertEquals("false", body["allow_short"]?.jsonPrimitive?.content)
    }
}
