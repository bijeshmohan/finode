package app.finode.money

import app.finode.ui.components.Fact
import app.finode.ui.components.asOf
import org.junit.Assert.assertEquals
import org.junit.Test

class MonthLabelTest {
    @Test
    fun theMonthAloneNamesItsYearOnlyWhenNotThisYears() {
        assertEquals("December", monthLabel("2026-12", "2026-12"))
        assertEquals("March 2025", monthLabel("2025-03", "2026-12"))
    }

    @Test
    fun aMonthThatIsOverSaysTheDayItsFigureIsFor() {
        assertEquals(listOf("On 30 Nov"), asOf("2026-11", current = false, today = "2026-12-29").map { it.words })
        assertEquals(listOf("On 29 Feb 2024"), asOf("2024-02", current = false, today = "2026-12-29").map { it.words })
        assertEquals(emptyList<Fact>(), asOf("2026-12", current = true, today = "2026-12-29"))
    }
}
