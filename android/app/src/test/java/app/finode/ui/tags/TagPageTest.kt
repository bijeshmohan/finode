package app.finode.ui.tags

import android.app.Application
import android.content.ComponentName
import android.content.pm.ActivityInfo
import androidx.activity.ComponentActivity
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithContentDescription
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import app.finode.data.api.Api
import app.finode.data.api.ViewCache
import app.finode.data.auth.TokenStore
import app.finode.data.books.ListPages
import app.finode.money.Grouping
import app.finode.ui.components.Books
import app.finode.ui.components.FinodeTheme
import app.finode.ui.components.LocalTokens
import app.finode.ui.transactions.TransactionsScreen
import org.junit.Rule
import org.junit.Test
import org.junit.rules.ExternalResource
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** A tag's own page (2026-12-25): the month, then a menu that filters, renames and deletes it. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class, qualifiers = "w411dp-h891dp-xhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class TagPageTest {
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
    val folder = TemporaryFolder()

    @get:Rule(order = 2)
    val compose = createComposeRule()

    @Test
    fun `the menu filters, renames and deletes the tag`() {
        // The phone's copy of the page; the server is never there.
        val base = "http://127.0.0.1:9"
        val cache = ViewCache(folder.root)
        cache.write(
            "$base/api/views/transactions?month=2026-12&offset=0&limit=${ListPages.PAGE}&tag=goa-trip",
            """{"month": "2026-12", "is_current": true, "rows": [], "total": 0, "applied": [{"key": "tag", "label": "Tag", "name": "goa-trip"}]}""",
        )
        val api = Api(base, TokenStore(RuntimeEnvironment.getApplication()), cache)
        val books = Books("2026-12-25", "INR", Grouping.INDIAN)
        compose.setContent {
            FinodeTheme {
                Box(Modifier.fillMaxSize().background(LocalTokens.current.bg)) {
                    TransactionsScreen(api, books, 0, Modifier, {}, {}, tag = "goa-trip")
                }
            }
        }
        compose.waitUntil(10_000) { compose.onAllNodesWithContentDescription("More").fetchSemanticsNodes().isNotEmpty() }
        compose.onAllNodesWithContentDescription("Filter").assertCountEquals(0)
        compose.onNodeWithContentDescription("More").performClick()
        compose.onNodeWithText("Filter").assertIsDisplayed()
        compose.onNodeWithText("Rename or merge").assertIsDisplayed()
        compose.onNodeWithText("Delete tag").performClick()
        compose.onNodeWithText("Delete goa-trip?").assertIsDisplayed()
    }
}
