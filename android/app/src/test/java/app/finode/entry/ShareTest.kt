package app.finode.entry

import app.finode.data.api.Share
import app.finode.data.api.ShareContact
import app.finode.data.api.SharedContact
import org.junit.Assert.assertEquals
import org.junit.Test

class ShareTest {
    @Test
    fun anEqualBillNamesOnlyTheContacts() {
        assertEquals(
            ShareDraft.Ready(Share("expense", method = "equal", contacts = listOf(ShareContact("asha"), ShareContact("ravi")))),
            billShare("900", BillSplit(contacts = listOf("asha", "ravi"))),
        )
        assertEquals(ShareDraft.Missing("Enter an amount"), billShare("", BillSplit(contacts = listOf("asha"))))
        assertEquals(ShareDraft.Missing("Choose who shares it"), billShare("900", BillSplit()))
    }

    @Test
    fun aBillByAmountsCarriesEveryOnesShare() {
        val split = BillSplit(Method.EXACT, listOf("asha"), mapOf("asha" to "400"), "500")
        assertEquals(
            ShareDraft.Ready(Share("expense", method = "exact", selfValue = "500", contacts = listOf(ShareContact("asha", value = "400")))),
            billShare("900", split),
        )
        assertEquals(ShareDraft.Missing("Give everyone a share"), billShare("900", split.copy(values = emptyMap())))
        assertEquals(ShareDraft.Missing("Give your own share"), billShare("900", split.copy(mine = "")))
    }

    @Test
    fun anotherWayToSplitForgetsWhatWasTyped() {
        val split = BillSplit(Method.EXACT, listOf("asha"), mapOf("asha" to "400"), "500").using(Method.PERCENTAGE)
        assertEquals(BillSplit(Method.PERCENTAGE, listOf("asha")), split)
        assertEquals(listOf("ravi"), split.toggled("asha").toggled("ravi").contacts)
        assertEquals("40", split.withValue("asha", "40").valueOf("asha"))
        assertEquals("60", split.withValue(null, "60").mine)
    }

    @Test
    fun anIncomeIsEarnedFromACategoryIntoAnAccountWithEachContactsPart() {
        assertEquals(
            ShareDraft.Ready(
                Share("income", categoryId = "salary", accountId = "bank", contacts = listOf(ShareContact("asha", theirs = "300", received = "200"))),
            ),
            incomeShare("1000", "salary", "bank", listOf("asha"), mapOf("asha" to "300"), mapOf("asha" to "200")),
        )
        assertEquals(ShareDraft.Missing("Say each contact's part"), incomeShare("1000", "salary", "bank", listOf("asha"), emptyMap()))
        // One who only received some of it has no part to say.
        assertEquals(
            ShareDraft.Ready(Share("income", categoryId = "salary", accountId = "bank", contacts = listOf(ShareContact("asha", received = "200")))),
            incomeShare("1000", "salary", "bank", listOf("asha"), mapOf("asha" to ""), mapOf("asha" to "200")),
        )
    }

    @Test
    fun anEntrysPageSaysWhoStillOwesYou() {
        val asha = SharedContact("a", "Asha", "1000", "receivable", "1000")
        val ravi = SharedContact("r", "Ravi", "1000", "receivable", "0", "2026-12-24")
        assertEquals("owes you", standing(asha, "2026-12-25") { it })
        assertEquals("paid 24 Dec", standing(ravi, "2026-12-25") { it })
        assertEquals("Asha, Ravi and Meera", namesOf(listOf("Asha", "Ravi", "Meera")))
    }
}
