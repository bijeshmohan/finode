package app.finode.entry

import app.finode.api.EntryRow
import app.finode.api.Share
import app.finode.api.SharePerson
import app.finode.api.SharedPerson
import app.finode.api.SharedWith
import org.junit.Assert.assertEquals
import org.junit.Test

class ShareTest {
    @Test
    fun anEqualBillNamesOnlyThePeople() {
        assertEquals(
            ShareDraft.Ready(Share("expense", method = "equal", people = listOf(SharePerson("asha"), SharePerson("ravi")))),
            billShare("900", BillSplit(people = listOf("asha", "ravi"))),
        )
        assertEquals(ShareDraft.Missing("Enter an amount"), billShare("", BillSplit(people = listOf("asha"))))
        assertEquals(ShareDraft.Missing("Choose who shares it"), billShare("900", BillSplit()))
    }

    @Test
    fun aBillByAmountsCarriesEveryOnesShare() {
        val split = BillSplit(Method.EXACT, listOf("asha"), mapOf("asha" to "400"), "500")
        assertEquals(
            ShareDraft.Ready(Share("expense", method = "exact", selfValue = "500", people = listOf(SharePerson("asha", value = "400")))),
            billShare("900", split),
        )
        assertEquals(ShareDraft.Missing("Give everyone a share"), billShare("900", split.copy(values = emptyMap())))
        assertEquals(ShareDraft.Missing("Give your own share"), billShare("900", split.copy(mine = "")))
    }

    @Test
    fun anotherWayToSplitForgetsWhatWasTyped() {
        val split = BillSplit(Method.EXACT, listOf("asha"), mapOf("asha" to "400"), "500").using(Method.PERCENTAGE)
        assertEquals(BillSplit(Method.PERCENTAGE, listOf("asha")), split)
        assertEquals(listOf("ravi"), split.toggled("asha").toggled("ravi").people)
        assertEquals("40", split.withValue("asha", "40").valueOf("asha"))
        assertEquals("60", split.withValue(null, "60").mine)
    }

    @Test
    fun aBillIsPaidFromOneAccountOrSeveral() {
        val names = { id: String -> id }
        assertEquals(Draft.Ready(listOf(EntryRow("bank", "credit", "3000"))), paidFrom("3000", "bank", emptyList(), names))
        assertEquals(Draft.Missing("Choose where it was paid from"), paidFrom("3000", null, emptyList(), names))
        assertEquals(
            Draft.Ready(listOf(EntryRow("bank", "credit", "2000"), EntryRow("card", "credit", "1000"))),
            paidFrom("3000", "bank", listOf(AccountShare("bank", "2000"), AccountShare("card")), names),
        )
    }

    @Test
    fun anIncomeIsEarnedFromACategoryIntoAnAccountWithEachPersonsPart() {
        assertEquals(
            ShareDraft.Ready(
                Share("income", categoryId = "salary", accountId = "bank", people = listOf(SharePerson("asha", theirs = "300", received = "200"))),
            ),
            incomeShare("1000", "salary", "bank", listOf("asha"), mapOf("asha" to "300"), mapOf("asha" to "200")),
        )
        assertEquals(ShareDraft.Missing("Say each person's part"), incomeShare("1000", "salary", "bank", listOf("asha"), emptyMap()))
    }

    @Test
    fun anEntrysPageSaysWhoStillOwesYou() {
        val asha = SharedPerson("a", "Asha", "1000", "receivable", "1000")
        val ravi = SharedPerson("r", "Ravi", "1000", "receivable", "0", "2026-12-24")
        assertEquals(
            "Your share is ₹1000. Asha still owes you ₹1000.",
            stillOwed(SharedWith("1000", "1000", listOf(asha, ravi))) { "₹$it" },
        )
        assertEquals("Owes you", standing(asha, "2026-12-25") { it })
        assertEquals("Paid you back · 24 Dec", standing(ravi, "2026-12-25") { it })
        assertEquals("Asha, Ravi and Meera", namesOf(listOf("Asha", "Ravi", "Meera")))
    }
}
