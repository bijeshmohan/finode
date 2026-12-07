package app.finode.money

import org.junit.Assert.assertEquals
import org.junit.Test

class SignedMoneyTest {
    @Test
    fun signGoesBeforeTheCurrency() {
        assertEquals("+₹1,200.00", signedMoney("1200", Grouping.INDIAN, "INR", Sign.IN))
        assertEquals("−₹12,34,567.50", signedMoney("1234567.5", Grouping.INDIAN, "INR", Sign.OUT))
        assertEquals("₹500.00", signedMoney("500", Grouping.INDIAN, "INR", Sign.NONE))
        assertEquals("+5.00 USD", signedMoney("5", Grouping.WESTERN, "USD", Sign.IN))
    }

    @Test
    fun aNegativeValueShowsItsSizeAndTheGivenSign() {
        assertEquals("−₹500.00", signedMoney("-500", Grouping.INDIAN, "INR", Sign.OUT))
    }

    @Test
    fun kinds() {
        assertEquals(Sign.OUT, signOfKind("expense"))
        assertEquals(Sign.IN, signOfKind("income"))
        assertEquals(Sign.NONE, signOfKind("transfer"))
        assertEquals(Sign.NONE, signOf("0.00"))
        assertEquals(Sign.OUT, signOf("-3"))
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
