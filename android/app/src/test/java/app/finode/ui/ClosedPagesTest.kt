package app.finode.ui

import org.junit.Assert.assertEquals
import org.junit.Test

/** Which pages are forgotten as the stack changes: a page left for another is kept, a closed one is not. */
class ClosedPagesTest {
    @Test
    fun `opening a page over another forgets nothing`() =
        assertEquals(emptyList<String>(), closedPages("transactions", "transactions|entry/1"))

    @Test
    fun `going back forgets the page that closed, not the list under it`() =
        assertEquals(listOf("transactions|entry/1"), closedPages("transactions|entry/1", "transactions"))

    @Test
    fun `a tab closes every page over it`() =
        assertEquals(listOf("people", "people|person/1"), closedPages("people|person/1", ""))

    @Test
    fun `the same page further up is another page`() =
        assertEquals(listOf("account/1|entry/2|account/1"), closedPages("account/1|entry/2|account/1", "account/1|entry/2"))
}
