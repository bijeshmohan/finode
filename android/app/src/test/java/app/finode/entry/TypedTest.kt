package app.finode.entry

import androidx.compose.ui.text.input.KeyboardType
import app.finode.money.Grouping
import app.finode.ui.components.Books
import app.finode.ui.components.amountPad
import app.finode.ui.components.startAmount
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
        assertEquals("1740", typedInto("174", "1740", 2))
        assertEquals("17.45", typedInto("17.45", "17.456", 2))
        assertEquals("17.4", typedInto("17.4", "17.4.", 2))
        assertEquals("5", typedInto("0", "05", 2))
        assertEquals("", typedInto("1", "", 2))
        assertEquals("17.", typedInto("17", "17,", 2))
    }

    @Test
    fun `an amount too long to be real stays as it was`() {
        assertEquals("1234567890123", typedInto("1234567890123", "12345678901234", 2))
    }

    @Test
    fun `an amount has the decimals of its currency`() {
        assertEquals("150", typedInto("150", "150.", 0))
        assertEquals("1.234", typedInto("1.23", "1.234", 3))
        assertEquals("150", typedAmount("150.00000000", 0))
        assertEquals("1.250", typedAmount("1.25000000", 3))
        assertEquals("12", typedAmount("12.00000000", 3))
        assertEquals("", typedAmount(null, 2))
        assertEquals("1.5", startAmount("-1.5", 3))
        assertEquals("", startAmount("0.4", 0))
        assertEquals(listOf(KeyboardType.Number, KeyboardType.Decimal, KeyboardType.Decimal), listOf(0, 2, 3).map(::amountPad))
        assertEquals(listOf(0, 2, 3, 2), listOf("JPY", "INR", "KWD", null).map { Books("2026-12-31", it, Grouping.WESTERN).places })
    }
}
