package app.finode.ui.transactions

import android.app.Application
import android.content.ComponentName
import android.content.pm.ActivityInfo
import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.width
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.getUnclippedBoundsInRoot
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.performClick
import androidx.compose.ui.unit.dp
import app.finode.data.api.DetailRow
import app.finode.data.api.TransactionDetails
import app.finode.money.Grouping
import app.finode.ui.components.Books
import app.finode.ui.components.FinodeTheme
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.rules.ExternalResource
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** The tags on an entry's card (2027-01-02): chips whose lines stand close, each opening its tag's page. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class, qualifiers = "w411dp-h891dp-xhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class SlipTagsTest {
    /** The empty screen the page is drawn on, which the app itself does not have. */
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

    @Test
    fun `two lines of tags stand 8dp apart and a tag opens its page`() {
        val tags = listOf("from-email", "online", "subscription")
        val row = DetailRow(id = "e", title = "Apple", amount = "219.00", kind = "expense", date = "2026-12-30", icon = "")
        val opened = mutableListOf<String>()
        compose.setContent {
            FinodeTheme {
                Box(Modifier.width(360.dp)) {
                    SlipCard(TransactionDetails(row, "From", toLabel = "To", tags = tags), Books("2027-01-02", "INR", Grouping.INDIAN), { opened += it }) {}
                }
            }
        }
        val chips = tags.map { compose.onNode(hasText(it) and hasClickAction()).getUnclippedBoundsInRoot() }
        val lines = chips.map { it.top }.distinct().sorted()
        assertEquals("the tags take two lines: $chips", 2, lines.size)
        assertEquals("a chip's 32dp and 8 between", 40f, (lines[1] - lines[0]).value, 0.6f)
        compose.onNode(hasText("subscription") and hasClickAction()).performClick()
        assertEquals(listOf("tag/subscription"), opened)
    }
}
