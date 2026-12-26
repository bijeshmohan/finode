package app.finode.ui.components

import app.finode.data.api.AppliedFilter
import app.finode.data.api.TransactionsView
import app.finode.ui.transactions.EmptyWay
import app.finode.ui.transactions.emptyMonth
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** What an empty month says and where it leads (2026-12-25; docs/developer/reference/ui-look.md, "Empty screens"). */
class EmptyScreensTest {
    private val today = "2026-12-25"

    private fun empty(month: String, nearest: String? = null, applied: List<AppliedFilter> = emptyList(), tag: String? = null) =
        emptyMonth(TransactionsView(month, month == "2026-12", emptyList(), 0, applied = applied, nearest = nearest), today, tag)

    @Test
    fun `a month with nothing leads to the nearest that has something`() {
        val now = empty("2026-12", nearest = "2026-11-25")
        assertEquals("Nothing in December", now.title)
        assertEquals("Your last transaction was on 25 November.", now.text)
        assertEquals(EmptyWay.Month("2026-11"), now.way)
        assertEquals("The last one before it was on 2 August 2025.", empty("2026-09", nearest = "2025-08-02").text)
        val early = empty("2025-03", nearest = "2025-08-02")
        assertEquals("Nothing in March 2025", early.title)
        assertEquals("Your first transaction was on 2 August 2025.", early.text)
    }

    @Test
    fun `nothing recorded at all asks for the first`() {
        assertEquals("No transactions yet", empty("2026-12").title)
        assertEquals(EmptyWay.Record, empty("2026-12").way)
    }

    @Test
    fun `a filter that finds nothing is named`() {
        val dmart = AppliedFilter("merchant", "Merchant", "DMart")
        val trip = AppliedFilter("tag", "Tag", "goa-trip")
        assertEquals("No DMart in December", empty("2026-12", applied = listOf(dmart)).title)
        assertEquals(EmptyWay.Clear(many = false), empty("2026-12", applied = listOf(dmart)).way)
        assertEquals("Nothing matches in December", empty("2026-12", applied = listOf(dmart, trip)).title)
        assertEquals(EmptyWay.Clear(many = true), empty("2026-12", applied = listOf(dmart, trip)).way)
        // A tag's own page stays on its tag.
        assertNull(empty("2026-12", applied = listOf(trip), tag = "goa-trip").way)
    }
}
