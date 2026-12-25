package app.finode.entry

import org.junit.Assert.assertEquals
import org.junit.Test

class TypedTest {
    @Test
    fun `tags are parted by commas, trimmed and kept once`() {
        assertEquals(listOf("goa-trip", "reimbursable"), tagsOf(" goa-trip, reimbursable ,, Goa-Trip"))
    }

    @Test
    fun `an empty box has no tags`() {
        assertEquals(emptyList<String>(), tagsOf("  , "))
    }

    @Test
    fun `the number pad types digits, one point and at most two places`() {
        assertEquals("1740", typedInto("174", "1740"))
        assertEquals("17.45", typedInto("17.45", "17.456"))
        assertEquals("17.4", typedInto("17.4", "17.4."))
        assertEquals("5", typedInto("0", "05"))
        assertEquals("", typedInto("1", ""))
        assertEquals("17.", typedInto("17", "17,"))
    }

    @Test
    fun `an amount too long to be real stays as it was`() {
        assertEquals("1234567890123", typedInto("1234567890123", "12345678901234"))
    }
}
