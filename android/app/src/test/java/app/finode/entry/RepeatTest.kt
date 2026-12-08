package app.finode.entry

import org.junit.Assert.assertEquals
import org.junit.Test

class RepeatTest {
    @Test
    fun `tags are parted by commas, trimmed and kept once`() {
        assertEquals(listOf("goa-trip", "reimbursable"), tagsOf(" goa-trip, reimbursable ,, Goa-Trip"))
    }

    @Test
    fun `an empty box has no tags`() {
        assertEquals(emptyList<String>(), tagsOf("  , "))
    }

    @Test
    fun `never repeating has no frequency`() {
        assertEquals(null, Repeat.NEVER.frequency)
        assertEquals("monthly", Repeat.MONTHLY.frequency)
    }

    @Test
    fun `an invite link gives its token`() {
        assertEquals("abc123", inviteToken("https://finode.example/invite/abc123"))
        assertEquals("abc123", inviteToken("  https://finode.example/invite/abc123/ "))
        assertEquals("abc123", inviteToken("abc123"))
        assertEquals(null, inviteToken(""))
        assertEquals(null, inviteToken("https://finode.example/people"))
    }
}
