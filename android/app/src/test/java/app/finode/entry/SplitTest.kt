package app.finode.entry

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
}
