package app.finode.money

import org.junit.Assert.assertEquals
import org.junit.Test

class MonthPickerTest {
    @Test
    fun theMonthAloneNamesItsYearOnlyWhenNotThisYears() {
        assertEquals("December", monthLabel("2026-12", "2026-12"))
        assertEquals("March 2025", monthLabel("2025-03", "2026-12"))
    }

    @Test
    fun theSheetReachesBackAFewYearsAndOnToNextYearOrToMax() {
        assertEquals((2021..2027).toList(), pickerYears("2026-11", "2026-11", null))
        assertEquals((2021..2026).toList(), pickerYears("2026-11", "2026-11", "2026-11"))
        assertEquals(2013, pickerYears("2018-02", "2026-11", "2026-11").first())
    }
}
