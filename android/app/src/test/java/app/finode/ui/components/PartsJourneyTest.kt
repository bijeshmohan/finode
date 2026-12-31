package app.finode.ui.components

import android.graphics.Bitmap
import android.graphics.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.unit.dp
import app.finode.data.api.ApiError
import app.finode.data.api.MonthBar
import app.finode.data.api.PickGroup
import app.finode.money.Grouping
import app.finode.ui.accounts.TypeIcon
import app.finode.ui.app.Journey
import app.finode.ui.transactions.dashedRing
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** What several screens draw with, in the states a screen is seldom in. */
class PartsJourneyTest : Journey() {
    private val books = Books("2026-11-13", "INR", Grouping.INDIAN)

    private fun drawn(what: @Composable () -> Unit) = compose.setContent { FinodeTheme { what() } }

    /** The screen as a picture: what is only drawn is not asked for until then. */
    private fun picture(): Bitmap {
        compose.waitForIdle()
        return compose.runOnUiThread {
            val window = screenOfPhone().window.decorView
            Bitmap.createBitmap(window.width, window.height, Bitmap.Config.ARGB_8888).also { window.draw(Canvas(it)) }
        }
    }

    @Test
    fun `the end of a list loads by itself, and asks for a tap only when that failed`() {
        var failed by mutableStateOf(false)
        var asked = 0
        drawn { LazyColumn { loadsMore(20, failed, retry = { failed = false }, more = { asked++ }) } }
        compose.runOnUiThread { failed = true }
        shows("Couldn’t load the rest.")
        assertEquals(1, asked)
        tap("Try again")
        gone("Couldn’t load the rest.")
        assertEquals(2, asked)
        assertEquals(null to 1, earlyRow((1..9).toList()) to earlyRow((1..10).toList()))
    }

    @Test
    fun `more buttons than fit go into a menu`() {
        val pressed = mutableListOf<String>()
        drawn { ActionButtons((1..9).map { GroupButton("Something long $it", primary = it == 1) { pressed += "$it" } }) }
        tap("Something long 1")
        press(hasClickAction() and !hasText("Something", substring = true), "the menu")
        tap("Something long 9")
        assertEquals(listOf("1", "9"), pressed)
    }

    @Test
    fun `an icon that is not known is drawn all the same`() {
        drawn {
            Column {
                TypeIcon("star", inBudget = true)
                TypeIcon("landmark", inBudget = false)
                FinIcon("no-such-icon", size = 20.dp)
            }
        }
        picture()
    }

    @Test
    fun `a place with nothing chosen for it has a dashed ring`() {
        drawn { Box(Modifier.size(200.dp).dashedRing(Color.Red)) }
        val picture = picture()
        val red = (0 until picture.width step 2).sumOf { x -> (0 until picture.height step 2).count { y -> picture.getPixel(x, y) == android.graphics.Color.RED } }
        assertTrue("$red red dots", red in 50..5_000)
    }

    @Test
    fun `what a sheet needs is asked for again`() {
        var there = false
        drawn { SheetData("key", { if (there) "Here it is" else throw ApiError("No network.") }) { Text(it) } }
        shows("No network.")
        there = true
        tap("Try again")
        shows("Here it is")
    }

    @Test
    fun `a field with nothing to pick says so`() {
        drawn { PickField("Account", listOf(PickGroup("Cash", emptyList())), null, books) {} }
        tap("Account", part = true)
        shows("Nothing to choose yet.")
    }

    @Test
    fun `where a year starts among the months a line is drawn`() {
        val bars = monthBarsOf((listOf("2025-11", "2025-12") + (1..3).map { "2026-0$it" }).map { MonthBar(it, "250.00") })
        drawn { PeriodBars(bars, "2026-03", books, rememberLazyListState()) {} }
        shows("2026", part = true)
        picture()
    }
}
