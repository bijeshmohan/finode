package app.finode.money

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/** shared/examples/format_cases.json: the same answers as the server and the web app. */
class FormatCasesTest {
    private val cases = Json.parseToJsonElement(File(System.getProperty("finode.formatCases")!!).readText()).jsonObject

    private fun each(name: String, check: (List<String?>) -> Unit) {
        val list = cases[name]!!.jsonArray
        check(list.isNotEmpty())
        for (case in list) check((case as JsonArray).map { if (it is JsonNull) null else it.jsonPrimitive.content })
    }

    @Test
    fun money() = each("money") { (value, grouping, expected) ->
        assertEquals(expected, formatMoney(value!!, if (grouping == "indian") Grouping.INDIAN else Grouping.WESTERN))
    }

    @Test
    fun amount() = each("amount") { (text, code, expected) -> assertEquals(expected, withCurrency(text!!, code)) }

    @Test
    fun shortAmounts() = each("short_amount") { (value, code, expected) -> assertEquals(expected, shortAmount(value!!, code)) }

    @Test
    fun friendlyDates() = each("friendly_date") { (day, today, expected) ->
        assertEquals(expected, friendlyDate(day!!, today!!))
    }

    @Test
    fun shortDates() = each("short_date") { (day, today, expected) -> assertEquals(expected, shortDate(day!!, today!!)) }

    @Test
    fun dateChips() = each("date_chip") { (day, today, expected) -> assertEquals(expected, dateChip(day!!, today!!)) }
}
