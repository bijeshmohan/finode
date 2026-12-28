package app.finode.entry

import app.finode.data.api.PickGroup
import app.finode.data.api.PickOption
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
}
