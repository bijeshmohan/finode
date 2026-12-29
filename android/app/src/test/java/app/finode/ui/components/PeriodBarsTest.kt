package app.finode.ui.components

import android.app.Application
import android.content.ComponentName
import android.content.pm.ActivityInfo
import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.graphics.toPixelMap
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeRight
import androidx.compose.ui.unit.dp
import app.finode.data.api.CycleChoice
import app.finode.data.api.MonthBar
import app.finode.data.books.monthBars
import app.finode.money.Grouping
import java.math.BigDecimal
import java.time.LocalDate
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.ExternalResource
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** The months as bars (2026-12-28): a tap goes to a month, a swipe only looks. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class, qualifiers = "w411dp-h891dp-xhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class PeriodBarsTest {
    /** The empty screen the bars are drawn on, which the app itself does not have. */
    @get:Rule(order = 0)
    val activity = object : ExternalResource() {
        override fun before() {
            val app = RuntimeEnvironment.getApplication()
            val component = ComponentName(app, ComponentActivity::class.java)
            shadowOf(app.packageManager).addOrUpdateActivity(ActivityInfo().apply {
                packageName = component.packageName
                name = component.className
                theme = android.R.style.Theme_Material_Light_NoActionBar
            })
        }
    }

    @get:Rule(order = 1)
    val compose = createComposeRule()

    private val bars = monthBarsOf((listOf("2025-11", "2025-12") + (1..11).map { "2026-%02d".format(it) }).map { MonthBar(it, "250.00") })

    @Test
    fun `a tap goes to a month and a swipe only looks`() {
        var month by mutableStateOf("2026-11")
        val picked = mutableListOf<String>()
        compose.setContent {
            FinodeTheme {
                PeriodBars(bars, month, Books("2026-11-13", "INR", Grouping.INDIAN), rememberLazyListState()) {
                    picked += it
                    month = it
                }
            }
        }
        compose.onNodeWithContentDescription("November 2026, ₹250").assertIsSelected().performClick()
        compose.onNodeWithTag("months").performTouchInput { swipeRight() }
        compose.onNodeWithTag("months").performTouchInput { swipeRight() }
        compose.waitForIdle()
        assertEquals(emptyList<String>(), picked)
        compose.onNodeWithContentDescription("November 2025, ₹250").assertIsDisplayed().performClick()
        compose.waitForIdle()
        assertEquals(listOf("2025-11"), picked)
        compose.onNodeWithContentDescription("November 2025, ₹250").assertIsSelected().assertIsDisplayed()
        // A month gone to another way brings its bar into view.
        month = "2026-11"
        compose.waitForIdle()
        compose.onNodeWithContentDescription("November 2026, ₹250").assertIsSelected().assertIsDisplayed()
    }

    /** How many points of the bars are drawn in ink: the month shown, as far as it has grown. */
    private fun ink(): Int {
        val px = compose.onNodeWithTag("months").captureToImage().toPixelMap()
        return (0 until px.width).sumOf { x -> (0 until px.height).count { y -> px[x, y].luminance() < 0.1f } }
    }

    @Test
    fun `the bars grow when their page is opened, and stand at once when they grew before`() {
        val grown = mutableStateOf(false)
        var shown by mutableStateOf(true)
        compose.mainClock.autoAdvance = false
        compose.setContent {
            FinodeTheme {
                CompositionLocalProvider(LocalBarsGrown provides grown) {
                    if (shown) PeriodBars(bars, "2026-11", Books("2026-11-13", "INR", Grouping.INDIAN), rememberLazyListState()) {}
                }
            }
        }
        compose.mainClock.advanceTimeByFrame()
        val flat = ink()
        compose.mainClock.advanceTimeBy(2000)
        val tall = ink()
        assertTrue("$flat, then $tall", tall > 3 * flat)
        assertTrue(grown.value)

        shown = false
        compose.mainClock.advanceTimeByFrame()
        shown = true
        repeat(2) { compose.mainClock.advanceTimeByFrame() }
        assertEquals(tall, ink())
    }

    /** The amount over a bar is often wider than the bar, and the bar's own shape and the row's ends cut it (2026-12-29). */
    @Test
    fun `a long amount is drawn whole wherever its bar stands`() {
        val long = (1..8).map { PeriodBar("2026-%02d".format(it), "Now", "2026", "-88888.00") }
        var width by mutableStateOf(400.dp)
        var month by mutableStateOf("2026-05")
        compose.setContent {
            FinodeTheme {
                Box(Modifier.width(width)) { PeriodBars(long, month, Books("2026-08-13", "INR", Grouping.INDIAN), rememberLazyListState()) {} }
            }
        }
        // Only the line of the amount, over the bars.
        fun words(): Int {
            compose.waitForIdle()
            val px = compose.onNodeWithTag("months").captureToImage().toPixelMap()
            return (0 until px.width).sumOf { x -> (0 until with(compose.density) { 16.dp.roundToPx() }).count { y -> px[x, y].luminance() < 0.1f } }
        }
        val whole = words()
        assertTrue("$whole", whole > 100)
        width = 270.dp
        for (id in listOf("2026-03", "2026-05", "2026-08")) {
            month = id
            assertEquals(id, whole, words())
        }
    }

    @Test
    fun `the year is said under the first in view and where another starts`() {
        fun under(seen: IntRange) = seen.map { yearUnder(bars, it, seen, "2026") }
        assertEquals(listOf("2025", null, "2026", null, null, null), under(0..5))
        assertEquals(listOf("2025", "2026", null, null, null, null), under(1..6))
        assertEquals(List(6) { null }, under(2..7))
    }

    @Test
    fun `there are at least six once there is an entry`() {
        val today = LocalDate.parse("2027-02-13")
        val bars = monthBars(listOf("2027-01-05" to BigDecimal("40.00"), "2027-02-20" to BigDecimal("5.00")), today)
        assertEquals(listOf("2026-09", "2026-10", "2026-11", "2026-12", "2027-01", "2027-02"), bars.map { it.month })
        assertEquals(listOf("0.00", "0.00", "0.00", "0.00", "40.00", "0.00"), bars.map { it.amount })
        assertEquals(8, monthBars(listOf("2026-07-05" to BigDecimal("40.00")), today).size)
        assertEquals(emptyList<MonthBar>(), monthBars(emptyList(), today))
    }

    @Test
    fun `a card's bills are named by their statement's month`() {
        val open = CycleChoice("2026-10-16", "2026-11-15", current = true, spent = "90.00")
        val last = CycleChoice("2026-09-16", "2026-10-15", current = false, spent = "70.00", statementBalance = "120.00")
        assertEquals(listOf("Oct" to "120.00", "Now" to "90.00"), billBarsOf(listOf(open, last)).map { it.name to it.amount })
        assertEquals(emptyList<PeriodBar>(), billBarsOf(listOf(open)))
    }
}
