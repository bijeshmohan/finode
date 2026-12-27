package app.finode.ui.components

import app.finode.data.api.AppliedFilter
import app.finode.data.api.CardCycle
import app.finode.data.api.CycleChoice
import app.finode.data.api.Glance
import app.finode.data.api.HomeView
import app.finode.data.api.TransactionsView
import app.finode.data.books.nearestDay
import app.finode.money.Grouping
import app.finode.ui.transactions.EmptyWay
import app.finode.ui.transactions.emptyMonth
import app.finode.ui.transactions.firstEnvelope
import app.finode.widget.WidgetFeed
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

    /** An account's, a category's or an envelope's month, and a card's cycle, with nothing in it (2026-12-27). */
    @Test
    fun `a page's quiet month says when the nearest was`() {
        assertEquals(EmptyPeriod("Nothing in December", "The last transaction was on 25 November.", "November"), quietMonth("2026-12", "2026-11-25", today))
        assertEquals(
            EmptyPeriod("Nothing in September", "The last one before it was on 2 August 2025.", "August 2025"),
            quietMonth("2026-09", "2025-08-02", today, "entry"),
        )
        assertEquals("The first entry was on 2 August 2025.", quietMonth("2025-03", "2025-08-02", today, "entry").text)
    }

    @Test
    fun `a card's quiet cycle leads to the cycle of the nearest day`() {
        val before = CycleChoice("2026-10-16", "2026-11-15", current = false, spent = "10.00")
        fun cycle(cycles: List<CycleChoice>) = CardCycle("2026-12-16", "2027-01-15", current = true, latestStatement = false, spent = "0.00", paid = "0.00", cycles = cycles)
        val quiet = quietCycle(cycle(listOf(before)), "2026-11-02", today)
        assertEquals("Nothing in this cycle yet", quiet.title)
        assertEquals("The last transaction was on 2 November.", quiet.text)
        assertEquals(cycleLabel("2026-10-16", "2026-11-15", false, today), quiet.there)
        assertNull(quietCycle(cycle(emptyList()), "2026-11-02", today).there)
    }

    @Test
    fun `the nearest day is before the stretch, else after it up to today`() {
        val days = listOf("2020-03-09", "2020-03-21", "2020-07-02", "2030-01-01")
        assertEquals("2020-03-21", nearestDay(days, "2020-05-01", "2020-05-31", today))
        assertEquals("2020-03-09", nearestDay(days, "2020-01-01", "2020-01-31", today))
        assertNull(nearestDay(days, "2020-03-01", "2020-03-31", today))
        assertNull(nearestDay(listOf("2030-01-01"), "2020-05-01", "2020-05-31", today))
    }

    @Test
    fun `an empty stretch is named alone under the title`() {
        assertEquals("December", periodLine("December", 0, "entry", "entries", null))
        assertEquals("December · 2 entries · closed", periodLine("December", 2, "entry", "entries", "closed"))
    }

    @Test
    fun `a tag's quiet month leads to where it was used`() {
        val trip = AppliedFilter("tag", "Tag", "goa-trip")
        val now = empty("2026-12", nearest = "2026-11-25", applied = listOf(trip), tag = "goa-trip")
        assertEquals("Nothing in December", now.title)
        assertEquals("The last goa-trip transaction was on 25 November.", now.text)
        assertEquals(EmptyWay.Month("2026-11"), now.way)
    }

    @Test
    fun `the first envelope says what becomes of the money`() {
        assertEquals("Make one for what this was spent on, and the ₹3,000 comes out of it.", firstEnvelope("₹3,000", out = true, spent = true))
        assertEquals("Make one, and the ₹3,000 comes out of it.", firstEnvelope("₹3,000", out = true, spent = false))
        assertEquals("Make one, and the ₹3,000 goes into it.", firstEnvelope("₹3,000", out = false, spent = false))
    }

    @Test
    fun `the widget has no zero before a budget`() {
        fun widget(budget: Boolean, spent: String) =
            WidgetFeed.snapshotOf(HomeView("2026-12", spent, Glance(budget, "18240", spent, "0", 0)), emptyList(), Grouping.INDIAN, "INR")
        val nothing = widget(budget = false, spent = "0.00")
        assertEquals(listOf("Left to spend", "No budget yet", "Fill an envelope to see what is left."), listOf(nothing.label, nothing.figure, nothing.hint))
        assertEquals(listOf("Spent", "₹500", null), widget(budget = false, spent = "500.00").let { listOf(it.label, it.figure, it.hint) })
        assertEquals("₹18,240", widget(budget = true, spent = "0").figure)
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
