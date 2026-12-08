package app.finode.entry

import app.finode.api.Share
import app.finode.api.SharePerson
import org.junit.Assert.assertEquals
import org.junit.Test

class ShareTest {
    @Test
    fun anEqualBillNamesOnlyThePeople() {
        val d = shareDraft(Kind.EXPENSE, "900", "bank", "food", listOf("asha", "ravi"), Method.EQUAL, emptyMap(), "")
        assertEquals(ShareDraft.Ready(Share("expense", "food", "bank", "equal", null, listOf(SharePerson("asha"), SharePerson("ravi")))), d)
    }

    @Test
    fun aBillByAmountsCarriesEveryOnesShare() {
        val d = shareDraft(Kind.EXPENSE, "900", "bank", "food", listOf("asha"), Method.EXACT, mapOf("asha" to "400"), "500")
        assertEquals(ShareDraft.Ready(Share("expense", "food", "bank", "exact", "500", listOf(SharePerson("asha", value = "400")))), d)
        assertEquals(
            ShareDraft.Missing("Give everyone a share"),
            shareDraft(Kind.EXPENSE, "900", "bank", "food", listOf("asha"), Method.SHARES, emptyMap(), "1"),
        )
        assertEquals(
            ShareDraft.Missing("Give your own share"),
            shareDraft(Kind.EXPENSE, "900", "bank", "food", listOf("asha"), Method.PERCENTAGE, mapOf("asha" to "50"), ""),
        )
    }

    @Test
    fun anIncomeIsEarnedFromACategoryIntoAnAccountWithEachPersonsPart() {
        val d = shareDraft(Kind.INCOME, "1000", "salary", "bank", listOf("asha"), Method.EQUAL, mapOf("asha" to "300"), "")
        assertEquals(ShareDraft.Ready(Share("income", "salary", "bank", null, null, listOf(SharePerson("asha", theirs = "300")))), d)
        assertEquals(
            ShareDraft.Missing("Say each person's part"),
            shareDraft(Kind.INCOME, "1000", "salary", "bank", listOf("asha"), Method.EQUAL, emptyMap(), ""),
        )
    }
}
