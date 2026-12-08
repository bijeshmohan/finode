package app.finode.entry

import app.finode.api.EntryRow
import org.junit.Assert.assertEquals
import org.junit.Test

class SplitTest {
    @Test
    fun whatIsLeftIsTheTotalLessTheLines() {
        assertEquals("250.5", leftToAllocate("1000", listOf(SplitLine("food", "600"), SplitLine("fuel", "149.50"))))
        assertEquals("0", leftToAllocate("100.00", listOf(SplitLine("food", "60"), SplitLine("fuel", "40.00"))))
        assertEquals("-5", leftToAllocate("100", listOf(SplitLine("food", "105"))))
        assertEquals("100", leftToAllocate("100", listOf(SplitLine())))
    }

    @Test
    fun aSplitIsOneLineOutAndOneLinePerCategory() {
        val d = splitDraft("100", "bank", listOf(SplitLine("food", "60"), SplitLine("fuel", "40"), SplitLine()))
        assertEquals(
            Draft.Ready(listOf(EntryRow("bank", "credit", "100"), EntryRow("food", "debit", "60"), EntryRow("fuel", "debit", "40"))),
            d,
        )
    }

    @Test
    fun aSplitMustAllocateAllOfItAndNoMore() {
        assertEquals(Draft.Missing("Allocate the rest of the amount"), splitDraft("100", "bank", listOf(SplitLine("a", "60"), SplitLine("b", "30"))))
        assertEquals(Draft.Missing("The lines add up to more than the amount"), splitDraft("100", "bank", listOf(SplitLine("a", "60"), SplitLine("b", "50"))))
        assertEquals(Draft.Missing("Choose a category for each line"), splitDraft("100", "bank", listOf(SplitLine("a", "60"), SplitLine(null, "40"))))
        assertEquals(Draft.Missing("Give at least two categories an amount"), splitDraft("100", "bank", listOf(SplitLine("a", "100"))))
    }
}
