package app.finode.money

import org.junit.Assert.assertEquals
import org.junit.Test

class MonthLabelTest {
    @Test
    fun theMonthAloneNamesItsYearOnlyWhenNotThisYears() {
        assertEquals("December", monthLabel("2026-12", "2026-12"))
        assertEquals("March 2025", monthLabel("2025-03", "2026-12"))
    }
}
