package app.finode.entry

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TagRulesTest {
    @Test
    fun cleansWhatWasTyped() {
        assertEquals("goa-trip", TagRules.clean(" #Goa Trip "))
    }

    @Test
    fun theOwnersRules() {
        listOf("goa-trip", "diwali-2025", "a", "x1").forEach { assertTrue(it, TagRules.isTag(it)) }
        assertEquals("A tag starts with a letter", TagRules.problem("2026-goa"))
        assertEquals("A tag starts with a letter", TagRules.problem("-goa"))
        assertEquals("Only letters, digits and hyphens", TagRules.problem("goa_trip"))
        assertEquals("No two hyphens together", TagRules.problem("goa--trip"))
        assertEquals("A tag can't end with a hyphen", TagRules.problem("goa-"))
        assertEquals("Up to 30 letters", TagRules.problem("a".repeat(31)))
        assertNull(TagRules.problem(""))
        assertFalse(TagRules.isTag(""))
    }
}
