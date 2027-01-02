package app.finode.entry

import app.finode.data.api.PickGroup
import app.finode.data.api.PickOption
import app.finode.data.api.UsualAccounts
import org.junit.Assert.assertEquals
import org.junit.Test

class KindsTest {
    @Test
    fun eachSideOffersWhatTheKindTakes() {
        val groups = listOf("Cash", "Credit", "Reserve", "Loan", "Equity", "Contacts", "Income", "Expenses").map { PickGroup(it, listOf(PickOption(it, it))) }
        fun titles(kind: Kind, part: Part) = offered(side(kind, part), groups).map { it.title }
        assertEquals(listOf("Cash", "Credit", "Reserve", "Loan"), titles(Kind.EXPENSE, Part.FROM))
        assertEquals(listOf("Expenses"), titles(Kind.EXPENSE, Part.TO))
        assertEquals(listOf("Income"), titles(Kind.INCOME, Part.FROM))
        assertEquals(listOf("Cash", "Credit", "Reserve", "Loan", "Contacts"), titles(Kind.TRANSFER, Part.TO))
        assertEquals(Part.FROM, categoryPart(Kind.INCOME))
        assertEquals(null, categoryPart(Kind.TRANSFER))
    }

    @Test
    fun theUsualAccountsAreThreeAndNotOnesTheEntryHas() {
        val groups = listOf(PickGroup("Cash", listOf("a", "b", "c", "d").map { PickOption(it, it.uppercase()) }))
        val usual = UsualAccounts(listOf("d", "gone", "c", "b", "a"), listOf("b"), listOf("c"), listOf("a", "c"))
        fun ids(kind: Kind, part: Part, vararg used: String?) = usualOn(kind, part, usual, used.toList(), groups).map { it.id }
        assertEquals(listOf("d", "c", "b"), ids(Kind.EXPENSE, Part.FROM))
        assertEquals(listOf("d", "b", "a"), ids(Kind.EXPENSE, Part.FROM, "c", null))
        assertEquals(listOf("b"), ids(Kind.INCOME, Part.TO))
        assertEquals(listOf("c"), ids(Kind.TRANSFER, Part.FROM))
        assertEquals(listOf("a"), ids(Kind.TRANSFER, Part.TO, "c"))
    }
}
