package app.finode.money

import org.junit.Assert.assertEquals
import org.junit.Test

class SignedMoneyTest {
    @Test
    fun signGoesBeforeTheCurrency() {
        assertEquals("+\u202F₹1,200", signedMoney("1200", Grouping.INDIAN, "INR", Sign.IN))
        assertEquals("−\u202F₹12,34,567.50", signedMoney("1234567.5", Grouping.INDIAN, "INR", Sign.OUT))
        assertEquals("₹500", signedMoney("500", Grouping.INDIAN, "INR", Sign.NONE))
        assertEquals("+5 USD", signedMoney("5", Grouping.WESTERN, "USD", Sign.IN))
    }

    @Test
    fun aNegativeValueShowsItsSizeAndTheGivenSign() {
        assertEquals("−\u202F₹500", signedMoney("-500", Grouping.INDIAN, "INR", Sign.OUT))
    }

    @Test
    fun kinds() {
        assertEquals(Sign.NONE, signOfKind("expense"))
        assertEquals(Sign.IN, signOfKind("income"))
        assertEquals(Sign.NONE, signOfKind("transfer"))
        assertEquals(Sign.NONE, signOf("0.00"))
        assertEquals(Sign.OUT, signOf("-3"))
    }

    /** Held or owed, a balance is plain; only below zero, or past what was owed, it has a sign. */
    @Test
    fun aBalanceHasASignOnlyPastZero() {
        assertEquals(Sign.NONE, balanceSign("1200"))
        assertEquals(Sign.NONE, balanceSign("0"))
        assertEquals(Sign.OUT, balanceSign("-640"))
        assertEquals(Sign.NONE, balanceSign("12840", owed = true))
        assertEquals(Sign.IN, balanceSign("-500", owed = true))
    }

    @Test
    fun typing() {
        assertEquals("12.34", cleanAmount("12.345", 2))
        assertEquals("0.5", cleanAmount(".5", 2))
        assertEquals("5", cleanAmount("005", 2))
        assertEquals("12", cleanAmount("12.5", 0))
        assertEquals("1200", cleanAmount("₹1,200", 2))
    }
}
