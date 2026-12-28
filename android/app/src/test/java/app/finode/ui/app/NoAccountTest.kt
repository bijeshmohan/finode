package app.finode.ui.app

import android.app.Application
import android.content.ComponentName
import android.content.pm.ActivityInfo
import androidx.activity.ComponentActivity
import androidx.compose.ui.test.ExperimentalTestApi
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsNotSelected
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.v2.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import app.finode.data.api.Api
import app.finode.data.api.NewAccount
import app.finode.data.auth.TokenStore
import app.finode.data.books.SqliteShelf
import app.finode.ui.components.FinodeTheme
import java.io.File
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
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

/** The app on a phone nobody signed in on: it opens on empty books of its own, and never asks for an account. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class, qualifiers = "w411dp-h891dp-xhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@OptIn(ExperimentalTestApi::class)
class NoAccountTest {
    /** The empty screen the app is drawn on, which the app itself does not have. */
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

    /** The v2 rule: work that ends on another thread comes back to the main one, as on a phone. The older rule let it
     * draw from where it ended, which failed now and then. */
    @get:Rule(order = 2)
    val compose = createComposeRule()

    /** The server is never there. */
    private fun api() = Api(
        "http://127.0.0.1:9",
        TokenStore(RuntimeEnvironment.getApplication()),
        shelf = SqliteShelf(folder.root.resolve("books.db")),
        currencyFile = { File(System.getProperty("finode.worked")!!, "../../currencies.json").readText() },
    )

    private fun open(api: Api) = compose.setContent { FinodeTheme { App(api) } }

    private fun shows(text: String) {
        compose.waitUntilAtLeastOneExists(hasText(text), 10_000)
        compose.onNodeWithText(text).assertIsDisplayed()
    }

    @Test
    fun `it opens on empty books, with sync one row in Settings`() {
        open(api())
        shows("Add your first account")
        shows("I already use finode")
        compose.onNodeWithContentDescription("Menu").performClick()
        compose.waitUntilAtLeastOneExists(hasContentDescription("Settings"), 10_000)
        compose.onNodeWithContentDescription("Settings").performClick()
        shows("Your books are only on this phone. Back them up, or turn on sync.")
        shows("Not yet")
        compose.onNodeWithText("Sync").performClick()
        shows("Sync your books")
        compose.onNodeWithText("Create an account").performClick()
        shows("Confirm password")
    }

    @Test
    fun `what was entered is there the next time`() {
        val first = api()
        runBlocking {
            first.open { "INR" }
            first.newAccount(NewAccount("Axis", "assets.cash", balance = "100"))
        }
        assertFalse(first.signedIn.value)
        open(api())
        shows("Make your first envelope")
        compose.onNodeWithContentDescription("Accounts").performClick()
        shows("Axis")
    }

    /** The panel (2026-12-27) holds every place under its two headings; one that has no tab is a main page all the same. */
    @Test
    fun `the menu leads to every place`() {
        open(api())
        shows("Add your first account")
        fun places(name: String) = compose.onAllNodesWithText(name).fetchSemanticsNodes().size
        // The bar has icons alone (2026-12-28); TalkBack still has their names.
        for (tab in listOf("Accounts", "Transactions", "Categories")) assertEquals("$tab is written in the bar", 0, places(tab))
        compose.onNodeWithContentDescription("Transactions").performClick()
        shows("No transactions yet")
        assertEquals("Contacts is not in the bar", 0, places("Contacts"))
        compose.onNodeWithContentDescription("Menu").performClick()
        shows("Contacts")
        for (name in listOf("Tabs", "More", "Tags")) shows(name)
        val foot = compose.onNodeWithContentDescription("Settings").fetchSemanticsNode().boundsInRoot
        val last = compose.onNodeWithText("Tags").fetchSemanticsNode().boundsInRoot
        assertTrue("Settings is at the foot", foot.top > last.bottom + 100)
        compose.onNodeWithText("Contacts").performClick()
        shows("No contacts yet")
        compose.waitUntilDoesNotExist(hasText("More"), 10_000)
        compose.onNodeWithContentDescription("Back").assertDoesNotExist()
        compose.onNodeWithContentDescription("Menu").assertIsDisplayed()
        for (tab in listOf("Envelopes", "Accounts", "Transactions", "Categories")) compose.onNodeWithContentDescription(tab).assertIsNotSelected()
    }
}
