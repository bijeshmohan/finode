package app.finode.entry

import app.finode.data.api.PickGroup
import app.finode.data.api.PickOption
import org.junit.Assert.assertEquals
import org.junit.Test

internal val CARD_GROUPS = listOf(
    "Cash" to listOf("bank"),
    "Credit" to listOf("card"),
    "Reserve" to listOf("fund"),
    "Loan" to listOf("home-loan"),
    "Contacts" to listOf("asha"),
    "Income" to listOf("salary"),
    "Expenses" to listOf("food", "emi"),
).map { (title, ids) -> PickGroup(title, ids.map { PickOption(it, it.replaceFirstChar(Char::uppercase)) }) }

/** A card's rows told apart only by what they say. */
internal fun EntryCard.bare() = copy(from = from.map { it.copy(id = "") }, to = to.map { it.copy(id = "") }, envelopes = envelopes.map { it.copy(id = "") })

class CardTest {
    private val envelopes = listOf(PickOption("fun", "Fun", balance = "6000"), PickOption("home", "Home", balance = "2100"))

    private fun row(choice: String, amount: String = "") = CardRow(choice, amount, id = choice)

    private fun values(card: EntryCard, part: Part, bill: BillShare? = null) =
        layOut(card, CARD_GROUPS, bill).rows.getValue(part).map { "${it.choice ?: "-"} ${it.value}" }

    /** "bank credit 100", then "fun 100" for an envelope; or what is missing. */
    private fun sent(card: EntryCard, bill: BillShare? = null): List<String> =
        when (val d = draft(card, layOut(card, CARD_GROUPS, bill), CARD_GROUPS, envelopes)) {
            is Draft.Missing -> listOf(d.what)
            is Draft.Ready -> d.rows.map { "${it.choice ?: "-"} ${it.side} ${it.amount}" } +
                (d.envelopes?.map { "${it.envelopeId} ${it.amount}" } ?: listOf("not said"))
        }

    @Test
    fun oneCategoryAndOneEnvelopeTakeTheWholeAmount() {
        assertEquals(
            listOf("card credit 1740", "food debit 1740", "fun 1740"),
            sent(EntryCard(total = "1740", from = listOf(row("card")), to = listOf(row("food")), envelopes = listOf(row("fun")))),
        )
    }

    @Test
    fun onlyTheAmountAndTheAccountAreNeeded() {
        val bank = listOf(row("bank"))
        assertEquals(listOf("bank credit 30", "- debit 30"), sent(EntryCard(total = "30", from = bank)))
        assertEquals(listOf("- credit 30", "bank debit 30"), sent(EntryCard(Kind.INCOME, "30", to = bank)))
        assertEquals(listOf("Enter an amount"), sent(EntryCard(from = bank)))
        assertEquals(listOf("Enter an amount"), sent(EntryCard(total = "0.00", from = bank)))
        assertEquals(listOf("Choose where it was paid from"), sent(EntryCard(total = "30")))
        assertEquals(listOf("Choose both accounts"), sent(EntryCard(Kind.TRANSFER, "30", from = bank)))
        assertEquals(listOf("Choose two different accounts"), sent(EntryCard(Kind.TRANSFER, "30", from = bank, to = bank)))
    }

    @Test
    fun theLastRowTakesTheRestAndFollowsTheTotal() {
        val card = EntryCard(total = "1740", from = listOf(row("card")), to = listOf(row("food", "1200"), row("emi")), envelopes = listOf(row("fun", "1000")))
        assertEquals(listOf("food 1200", "emi 540"), values(card, Part.TO))
        assertEquals(listOf("fun 1000", "- 740"), values(card, Part.ENVELOPES))
        assertEquals(listOf("card credit 1740", "food debit 1200", "emi debit 540", "fun 1000"), sent(card))
        assertEquals(listOf("food 1200", "emi 800.5"), values(card.copy(total = "2000.50"), Part.TO))
        val less = card.copy(total = "1000")
        assertEquals("200", layOut(less, CARD_GROUPS).over(Part.TO))
        assertEquals(listOf("Enter an amount for Emi, or take it off"), sent(less))
        assertEquals(listOf("The rows add up to 200 more than the amount"), sent(less.copy(to = listOf(row("food", "1200")))))
    }

    @Test
    fun typingLessLeavesSomeForLater() {
        assertEquals(
            listOf("bank credit 500", "food debit 300", "- debit 200"),
            sent(EntryCard(total = "500", from = listOf(row("bank")), to = listOf(row("food", "300")))),
        )
    }

    @Test
    fun anEnvelopeCoversOnlyWhatLeftCashAndCredit() {
        val play = listOf(row("fun"))
        val bill = EntryCard(total = "100000", from = listOf(row("bank", "20000"), row("fund")), to = listOf(row("food")), envelopes = play)
        assertEquals(listOf("bank credit 20000", "fund credit 80000", "food debit 100000", "fun 20000"), sent(bill))
        val interest = EntryCard(total = "120", from = listOf(row("home-loan")), to = listOf(row("emi")), envelopes = play)
        assertEquals(null, layOut(interest, CARD_GROUPS).way)
        assertEquals(listOf("home-loan credit 120", "emi debit 120"), sent(interest))
        val salary = layOut(EntryCard(Kind.INCOME, "1000", listOf(row("salary")), listOf(row("bank", "800"), row("fund"))), CARD_GROUPS)
        assertEquals(Way.INTO, salary.way)
        assertEquals("800", salary.whole[Part.ENVELOPES])
    }

    @Test
    fun aTransferHasAnEnvelopeOnlyWhenItCrossesTheBudgetsEdge() {
        fun move(from: String, to: String, total: String) = EntryCard(Kind.TRANSFER, total, listOf(row(from)), listOf(row(to)))
        for (total in listOf("", "500")) {
            fun way(from: String, to: String) = layOut(move(from, to, total), CARD_GROUPS).way
            assertEquals(null, way("bank", "card"))
            assertEquals(Way.OUT, way("bank", "fund"))
            assertEquals(Way.INTO, way("fund", "bank"))
            assertEquals(null, way("bank", "asha"))
        }
        assertEquals(listOf("bank credit 5", "asha debit 5", "not said"), sent(move("bank", "asha", "5")))
    }

    @Test
    fun ofASharedBillOnlyYourShareIsSorted() {
        val card = EntryCard(total = "3000", from = listOf(row("bank")), to = listOf(row("food")), envelopes = listOf(row("fun")))
        assertEquals(listOf("bank credit 3000", "food debit 1000", "fun 1000"), sent(card, BillShare("1000", "2000")))
        val none = BillShare("0", "3000")
        assertEquals(listOf("bank credit 3000"), sent(card, none))
        assertEquals(listOf(Part.FROM), partsShown(Kind.EXPENSE, layOut(card, CARD_GROUPS, none)))
        // Not worked out yet: the rows stay, without figures.
        assertEquals(listOf(Part.FROM, Part.TO, Part.ENVELOPES), partsShown(Kind.EXPENSE, layOut(card, CARD_GROUPS, BillShare())))
        assertEquals(listOf("food "), values(card, Part.TO, BillShare()))
    }

    @Test
    fun aBillSharedAfterItsRowsWereFilledInScalesThem() {
        val card = EntryCard(
            total = "3000", from = listOf(row("bank")), to = listOf(row("food", "2000"), row("emi", "1000")),
            envelopes = listOf(row("fun", "2000"), row("home")),
        )
        val bill = BillShare("1000.00", "2000.00")
        assertEquals(listOf("bank credit 3000", "food debit 666.67", "emi debit 333.33", "fun 666.67", "home 333.33"), sent(card, bill))
        assertEquals(setOf(Part.TO, Part.ENVELOPES), layOut(card, CARD_GROUPS, bill).scaled)
        // Taking the contacts off brings back what was typed.
        assertEquals(listOf("food 2000", "emi 1000"), values(card, Part.TO))
        // One changed there is of the share, and grows back with the rest.
        val changed = card.asDrawn(Part.TO, layOut(card, CARD_GROUPS, bill)).changed(Part.TO, "food") { it.copy(amount = "700") }.changed(Part.TO, "emi") { it.copy(amount = "") }
        assertEquals(listOf("food 700", "emi 300"), values(changed, Part.TO, bill))
        assertEquals(emptySet<Part>(), layOut(changed, CARD_GROUPS, bill).scaled - Part.ENVELOPES)
        assertEquals(listOf("food 2100", "emi 900"), values(changed, Part.TO))
    }

    @Test
    fun rowsAreScaledInTheDecimalsOfTheCurrency() {
        val card = EntryCard(total = "3000", from = listOf(row("bank")), to = listOf(row("food", "2000"), row("emi", "1000")), places = 0)
        assertEquals(listOf("food 667", "emi 333"), values(card, Part.TO, BillShare("1000", "2000")))
        assertEquals(listOf("food 666.667", "emi 333.333"), values(card.copy(places = 3), Part.TO, BillShare("1000", "2000")))
    }

    @Test
    fun moneyWithAContactHasEnvelopesOnlyOutsideTheBudget() {
        val lend = EntryCard(Kind.TRANSFER, "500", listOf(row("bank")), listOf(row("asha")), listOf(row("fun")))
        fun way(card: EntryCard) = layOut(card, CARD_GROUPS, outside = true).way
        fun said(card: EntryCard, outside: Boolean = true) =
            (draft(card, layOut(card, CARD_GROUPS, outside = outside), CARD_GROUPS, envelopes) as Draft.Ready).envelopes?.map { "${it.envelopeId} ${it.amount}" }
        assertEquals(null, said(lend, outside = false))
        assertEquals(listOf("fun 500"), said(lend))
        assertEquals(Way.OUT, way(lend))
        assertEquals(Way.INTO, way(lend.swapped()))
        assertEquals(emptyList<String>(), said(lend.swapped()))
        // No account of one's own yet: the row is there from the start.
        assertEquals(Way.OUT, way(lend.copy(from = emptyList())))
        assertEquals(Way.INTO, way(lend.swapped().copy(to = emptyList())))
        // From a fund the budget never sees it.
        assertEquals(null, way(lend.copy(from = listOf(row("fund")))))
        assertEquals(emptyList<String>(), said(lend.copy(from = listOf(row("fund")))))
    }

    @Test
    fun anotherKindKeepsWhatItOffers() {
        val card = EntryCard(total = "30", from = listOf(row("bank")), to = listOf(row("food")), envelopes = listOf(row("fun"))).turned(Kind.TRANSFER, CARD_GROUPS)
        assertEquals(EntryCard(Kind.TRANSFER, "30", listOf(row("bank"))), card)
        assertEquals(listOf(row("bank")), card.swapped().to)
    }

    @Test
    fun theAccountGoesAlongBetweenAnExpenseAndAnIncome() {
        val card = EntryCard(total = "30", from = listOf(row("bank")), to = listOf(row("food")), envelopes = listOf(row("fun")))
        val income = card.turned(Kind.INCOME, CARD_GROUPS)
        assertEquals(EntryCard(Kind.INCOME, "30", to = listOf(row("bank"))), income)
        assertEquals(EntryCard(total = "30", from = listOf(row("bank"))), income.turned(Kind.EXPENSE, CARD_GROUPS))
    }

    @Test
    fun aTransfersOnlyAccountGoesAlongToTheSideTheNewKindHasItOn() {
        val into = EntryCard(Kind.TRANSFER, "30", to = listOf(row("bank")))
        assertEquals(EntryCard(total = "30", from = listOf(row("bank"))), into.turned(Kind.EXPENSE, CARD_GROUPS))
        assertEquals(EntryCard(Kind.INCOME, "30", to = listOf(row("bank"))), into.swapped().turned(Kind.INCOME, CARD_GROUPS))
        val both = into.copy(from = listOf(row("card")))
        assertEquals(listOf(row("card")), both.turned(Kind.EXPENSE, CARD_GROUPS).from)
        assertEquals(listOf(row("bank")), both.turned(Kind.INCOME, CARD_GROUPS).to)
    }

    @Test
    fun tickingSeveralKeepsWhatWasTyped() {
        fun rows(card: EntryCard) = card.to.map { "${it.choice} ${it.amount}" }
        val card = EntryCard(total = "100", to = listOf(row("food", "60"), row("emi")))
        assertEquals(listOf("food 60", "emi ", "rent "), rows(card.ticked(listOf("food", "rent", "emi"), Part.TO)))
        val one = card.ticked(listOf("food"), Part.TO)
        assertEquals(listOf("food "), rows(one))
        assertEquals(listOf("rent ", "emi "), rows(one.chosen("rent", Part.TO, "food").chosen("emi", Part.TO, null)))
    }

    @Test
    fun movingTheDatePastAPostingDayPutsTheLineBackOnIt() {
        val card = EntryCard(from = listOf(CardRow("bank", postsOn = "2026-12-10"), CardRow("card", postsOn = "2026-12-20")))
        assertEquals(listOf(null, "2026-12-20"), card.dated("2026-12-12").from.map { it.postsOn })
    }

    @Test
    fun whatAnEnvelopeWouldHold() {
        assertEquals(Holds("4260", false), envelopeAfter("6000", "1740"))
        assertEquals(Holds("1240", true), envelopeAfter("500", "1740"))
        assertEquals(Holds("20", true), envelopeAfter("-120", "100", back = true))
    }
}
