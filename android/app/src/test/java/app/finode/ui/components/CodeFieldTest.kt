package app.finode.ui.components

import org.junit.Assert.assertEquals
import org.junit.Test

/** A code typed or pasted: only its digits, no more than an authenticator app shows. */
class CodeFieldTest {
    @Test
    fun `only digits are taken, and no more than fit`() {
        assertEquals("123456", codeOf("123 456"))
        assertEquals("123456", codeOf("12a34567"))
        assertEquals("", codeOf("١٢٣"))
    }
}
