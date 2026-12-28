package app.finode.ui.components

import app.finode.money.Grouping
import app.finode.money.friendlyDate
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** finode stays open for days: what was "Today" is "Yesterday" once the day has moved on. */
class BooksDayTest {
    private val sunday = Books("2026-12-27", "INR", Grouping.INDIAN)

    @Test
    fun anotherDayMovesTheHeadingsOn() {
        assertEquals("Today", friendlyDate("2026-12-27", sunday.today))
        val monday = sunday.on("2026-12-28")!!
        assertEquals("Yesterday", friendlyDate("2026-12-27", monday.today))
        assertEquals("INR", monday.currency)
    }

    @Test
    fun theSameDayChangesNothing() = assertNull(sunday.on("2026-12-27"))
}
