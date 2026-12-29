package app.finode.ui.app

import android.app.Application
import android.content.ComponentName
import android.content.pm.ActivityInfo
import androidx.activity.BackEventCompat
import androidx.activity.ComponentActivity
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.Text
import androidx.compose.runtime.MutableState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasScrollToIndexAction
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollToIndex
import androidx.compose.ui.unit.dp
import app.finode.ui.components.FinodeTheme
import app.finode.ui.components.LocalBarsGrown
import app.finode.ui.components.Page
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.ExternalResource
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** Pages over pages: what a back swipe shows and leaves, and what each page is like when Back returns to it. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class, qualifiers = "w411dp-h891dp-xhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class PageStackTest {
    /** The empty screen the pages are drawn on, which the app itself does not have. */
    @get:Rule(order = 0)
    val activity = object : ExternalResource() {
        override fun before() {
            val app = RuntimeEnvironment.getApplication()
            val component = ComponentName(app, ComponentActivity::class.java)
            shadowOf(app.packageManager).addOrUpdateActivity(ActivityInfo().apply {
                packageName = component.packageName
                name = component.className
            })
        }
    }

    @get:Rule(order = 1)
    val compose = createAndroidComposeRule<ComponentActivity>()

    private var tab by mutableStateOf("Envelopes")
    private var pages by mutableStateOf(emptyList<String>())
    private val grown = mutableMapOf<String, MutableState<Boolean>>()

    /** Every page is a long list named for its place; a row opens an entry over it. */
    @Before
    fun show() {
        compose.setContent {
            FinodeTheme {
                PageStack(
                    tabs = listOf("Envelopes", "Accounts", "Tags"),
                    tab = tab,
                    pages = pages,
                    onBack = { if (pages.isEmpty()) tab = "Envelopes" else pages = pages.dropLast(1) },
                ) { place ->
                    grown[place] = LocalBarsGrown.current
                    Column(Modifier.testTag(place)) {
                        Text("Page $place")
                        LazyColumn {
                            items(100) { n -> Text("$place row $n", Modifier.height(40.dp).clickable { pages = pages + "entry" }) }
                        }
                    }
                }
            }
        }
    }

    private fun swipe(step: androidx.activity.OnBackPressedDispatcher.(BackEventCompat) -> Unit, progress: Float) {
        compose.runOnUiThread { compose.activity.onBackPressedDispatcher.step(BackEventCompat(0f, 400f, progress, BackEventCompat.EDGE_LEFT)) }
        compose.waitForIdle()
    }

    private fun swipeHalfway() {
        swipe({ dispatchOnBackStarted(it) }, 0f)
        swipe({ dispatchOnBackProgressed(it) }, 0.3f)
        swipe({ dispatchOnBackProgressed(it) }, 0.5f)
    }

    private fun letGo() {
        compose.runOnUiThread { compose.activity.onBackPressedDispatcher.onBackPressed() }
        compose.waitForIdle()
    }

    private fun go(tab: String, vararg pages: String) {
        compose.runOnUiThread {
            this.tab = tab
            this.pages = pages.toList()
        }
        compose.waitForIdle()
    }

    private fun scroll(place: String) {
        compose.onNode(hasScrollToIndexAction()).performScrollToIndex(50)
        compose.onNodeWithText("$place row 50").assertIsDisplayed()
    }

    @Test
    fun `a back swipe shows the page under this one, at its place in the list, and going through with it stays there`() {
        go("Accounts")
        scroll("Accounts")
        compose.onNodeWithText("Accounts row 50").performClick()
        compose.waitForIdle()
        compose.onNodeWithTag("Accounts").assertDoesNotExist()

        swipeHalfway()
        compose.onNodeWithTag("Accounts|entry").assertExists()
        compose.onNodeWithText("Accounts row 50").assertExists()
        assertEquals("nothing has closed yet", listOf("entry"), pages)

        letGo()
        compose.onNodeWithTag("Accounts|entry").assertDoesNotExist()
        compose.onNodeWithText("Accounts row 50").assertIsDisplayed()
        assertEquals(emptyList<String>(), pages)
    }

    @Test
    fun `a swipe taken back leaves the page as it was`() {
        go("Accounts", "entry")
        scroll("Accounts|entry")
        swipeHalfway()
        compose.onNodeWithTag("Accounts").assertExists()

        compose.runOnUiThread { compose.activity.onBackPressedDispatcher.dispatchOnBackCancelled() }
        compose.waitForIdle()
        compose.onNodeWithTag("Accounts").assertDoesNotExist()
        compose.onNodeWithText("Accounts|entry row 50").assertIsDisplayed()
        assertEquals(listOf("entry"), pages)
    }

    @Test
    fun `back from another tab shows the first one, and each tab keeps its place`() {
        go("Accounts")
        scroll("Accounts")
        swipeHalfway()
        compose.onNodeWithTag("Envelopes").assertExists()
        letGo()
        assertEquals("Envelopes", tab)
        compose.onNodeWithTag("Accounts").assertDoesNotExist()

        go("Tags")
        go("Accounts")
        compose.onNodeWithText("Accounts row 50").assertIsDisplayed()
    }

    @Test
    fun `bars that grew stay grown on the way back, and grow again on a page opened anew`() {
        go("Accounts", "account")
        assertEquals(false, grown.getValue("Accounts|account").value)
        compose.runOnUiThread { grown.getValue("Accounts|account").value = true }
        go("Accounts", "account", "entry")
        assertEquals(false, grown.getValue("Accounts|account|entry").value)
        letGo()
        assertEquals(true, grown.getValue("Accounts|account").value)
        letGo()
        go("Accounts", "account")
        assertEquals(false, grown.getValue("Accounts|account").value)
    }

    @Test
    fun `a page that closed opens at its top again`() {
        go("Accounts", "entry")
        scroll("Accounts|entry")
        letGo()
        go("Accounts", "entry")
        compose.onNodeWithText("Accounts|entry row 0").assertIsDisplayed()
    }

    @Test
    fun `the same page further up is another place`() =
        assertEquals(listOf("Accounts", "Accounts|account/1", "Accounts|account/1|entry/2", "Accounts|account/1|entry/2|account/1"), placesOf("Accounts", listOf("account/1", "entry/2", "account/1")))
}
