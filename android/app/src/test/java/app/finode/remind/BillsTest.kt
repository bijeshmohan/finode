package app.finode.remind

import org.junit.Assert.assertEquals
import org.junit.Test

class BillsTest {
    private val money = { amount: String -> "₹$amount" }

    @Test
    fun onlyBillsDueSoonOrOverdueAreRemindedAbout() {
        val bills = listOf(
            DueBill("a", "HDFC", "500", 5),
            DueBill("b", "ICICI", "200", 2),
            DueBill("c", "Axis", "100", 1),
            DueBill("d", "SBI", "50", 0),
            DueBill("e", "Amex", "10", -3),
        )
        assertEquals(
            listOf(
                BillNote("b", "The ICICI bill is due in 2 days", "₹200 to pay. Open finode to pay it."),
                BillNote("c", "The Axis bill is due tomorrow", "₹100 to pay. Open finode to pay it."),
                BillNote("d", "The SBI bill is due today", "₹50 to pay. Open finode to pay it."),
                BillNote("e", "The Amex bill is overdue", "₹10 to pay. Open finode to pay it."),
            ),
            billNotes(bills, money),
        )
    }

    @Test
    fun noBillsNoReminders() {
        assertEquals(emptyList<BillNote>(), billNotes(emptyList(), money))
    }
}
