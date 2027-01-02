package app.finode.entry

import app.finode.data.api.CategoryPart
import app.finode.data.api.CategorySplit
import app.finode.data.api.DetailLine
import app.finode.data.api.DetailRow
import app.finode.data.api.EnvelopePart
import app.finode.data.api.EnvelopeSplit
import app.finode.data.api.SharedContact
import app.finode.data.api.SharedWith
import app.finode.data.api.TransactionDetails
import app.finode.money.Grouping
import app.finode.money.formatMoney
import org.junit.Assert.assertEquals
import org.junit.Test

/** What an entry's page says about it, as frontend/src/features/transactions/TransactionSheet.test.tsx holds the web. */
class SlipTest {
    private val today = "2026-12-23"
    private val hdfc = DetailLine("HDFC", "1000.00", accountId = "hdfc", icon = "banknote", inBudget = true)
    private val food = DetailLine("Food", "600.00")

    private fun entry(kind: String, from: List<DetailLine>, to: List<DetailLine>) = TransactionDetails(
        row = DetailRow("e", "Big Bazaar", "1000.00", kind, today),
        fromLabel = "From",
        fromLines = from,
        toLabel = "To",
        toLines = to,
    )

    private fun said(d: TransactionDetails): List<String> = slipGroups(d, today) { "₹" + formatMoney(it, Grouping.INDIAN) }.map { group ->
        group.label + ": " + group.items.joinToString("; ") { listOfNotNull(it.name, it.sub, it.amount?.let { a -> "[$a]" }).joinToString(" ") }
    }

    @Test
    fun aSplitExpenseSaysEachPartOnceAndWhatIsMissing() {
        val d = entry("expense", listOf(hdfc.copy(postedOn = "2026-12-24")), listOf(food, DetailLine("Uncategorised", "400.00"))).copy(
            categories = CategorySplit("expense", "1000.00", "600.00", "400.00", listOf(CategoryPart("f", "Food", "utensils", amount = "600.00"))),
            envelopes = EnvelopeSplit(
                "out", "1000.00", "1000.00", "0.00",
                listOf(EnvelopePart("a", "Eating out", "700.00", "2058.40"), EnvelopePart("b", "Home", "300.00", "-250.00")),
            ),
        )
        assertEquals(
            listOf(
                "Account: HDFC on 24 Dec",
                "Category: Food [600.00]; Choose a category [400.00]",
                "Envelope: Eating out ₹2,058.40 left [700.00]; Home ₹250 short [300.00]",
            ),
            said(d),
        )
    }

    @Test
    fun aCategoryThatIsNotChangedHereIsNotOffered() {
        val waiting = entry("expense", listOf(hdfc), listOf(DetailLine("Uncategorised", "1000.00"))).copy(
            categories = CategorySplit("expense", "1000.00", "0.00", "1000.00", emptyList()),
        )
        assertEquals("Category: Choose a category", said(waiting).last())
        val fixed = waiting.copy(categories = waiting.categories?.copy(editable = false))
        assertEquals("Category: None yet", said(fixed).last())
        assertEquals(null, slipGroups(fixed, today) { it }.last().items.single().goal)
    }

    @Test
    fun aCardsBillComesOutOfCreditDuesAndAnOpeningBalanceOutOfUnallocated() {
        val card = DetailLine("Visa", "1000.00", accountId = "visa", icon = "credit-card", inBudget = true)
        val bill = entry("transfer", listOf(hdfc), listOf(card)).copy(envelopes = EnvelopeSplit("none", dues = "1000.00"))
        assertEquals(listOf("From: HDFC", "Into: Visa", "Envelope: Credit Dues"), said(bill))

        val opening = DetailLine("Opening Balances", "1000.00", accountId = "o", icon = "flag")
        val owed = entry("transfer", listOf(card), listOf(opening)).copy(envelopes = EnvelopeSplit("out", "1000.00", "0.00", "1000.00"))
        assertEquals("Envelope: Unallocated", said(owed).last())
        assertEquals(null, slipGroups(owed, today) { it }[1].items.single().goal)
    }

    @Test
    fun aSharedBillNamesItsContactsOnceAndIncomeStartsWithWhereItWent() {
        val asha = DetailLine("Asha", "400.00", accountId = "x", icon = "user", contactId = "asha", inBudget = true)
        val shared = SharedWith("600.00", "400.00", listOf(SharedContact("asha", "Asha", "400.00", "receivable", "400.00")))
        val bill = entry("expense", listOf(hdfc), listOf(food, asha)).copy(
            categories = CategorySplit("expense", "600.00", "600.00", "0.00", listOf(CategoryPart("f", "Food", "utensils", amount = "600.00"))),
            sharedWith = shared,
        )
        assertEquals(listOf("Split: Asha owes you [400.00]", "Account: HDFC", "Category: Food [600.00]"), said(bill))

        val epf = DetailLine("EPF", "200.00", accountId = "epf", icon = "trending-up")
        val salary = entry("income", listOf(DetailLine("Salary", "1000.00")), listOf(hdfc.copy(amount = "800.00"), epf))
        assertEquals(listOf("Account: HDFC [800.00]; EPF [200.00]"), said(salary))
    }

    @Test
    fun relatedRowsStandInOneCard() {
        val refund = DetailRow("r", "Refund", "100.00", "income", today)
        val d = entry("expense", listOf(hdfc), listOf(food)).copy(
            categories = CategorySplit("expense", "1000.00", "0.00", "1000.00", emptyList()),
            envelopes = EnvelopeSplit("out", "1000.00", "0.00", "1000.00"),
            sharedWith = SharedWith("600.00", "400.00", listOf(SharedContact("asha", "Asha", "400.00", "receivable", "400.00"))),
            related = listOf(refund),
        )
        val cards = slipGroups(d, today) { it }.groupBy({ it.place }, { it.label })
        assertEquals(
            mapOf(
                SlipPlace.TOP to listOf("Split"),
                SlipPlace.ACCOUNTS to listOf("Account", "Category"),
                SlipPlace.ENVELOPE to listOf("Envelope"),
                SlipPlace.RELATED to listOf("Related"),
            ),
            cards,
        )
        val moved = slipGroups(entry("transfer", listOf(hdfc), listOf(food.copy(accountId = "f"))), today) { it }
        assertEquals(listOf("From" to SlipPlace.ACCOUNTS, "Into" to SlipPlace.ACCOUNTS), moved.map { it.label to it.place })
    }
}
