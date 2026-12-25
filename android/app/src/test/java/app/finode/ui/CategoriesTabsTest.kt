package app.finode.ui

import android.app.Application
import android.content.ComponentName
import android.content.pm.ActivityInfo
import android.graphics.Bitmap
import android.graphics.Canvas
import android.view.View
import androidx.activity.ComponentActivity
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsNotSelected
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeRight
import androidx.compose.ui.test.swipeUp
import app.finode.api.Api
import app.finode.api.ViewCache
import app.finode.auth.TokenStore
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Before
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

/** Categories' two tabs (2026-12-25): a tap or a swipe goes to the other list, and the tabs stay with the bar. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class, qualifiers = "w411dp-h891dp-xhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class CategoriesTabsTest {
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

    private lateinit var view: View

    private fun tab(label: String) = compose.onNode(hasText(label) and SemanticsMatcher.expectValue(SemanticsProperties.Role, Role.Tab))

    @Before
    fun show() {
        // The phone's copy of both lists; the server is never there.
        val base = "http://127.0.0.1:9"
        val cache = ViewCache(folder.root)
        for (kind in listOf("income", "expense")) {
            val rows = (1..30).joinToString(",") { """{"id": "$kind-$it", "name": "$kind $it", "icon": "tag", "tint": null, "built_in": false}""" }
            cache.write("$base/api/views/categories?tab=$kind", """{"tab": "$kind", "rows": [$rows]}""")
        }
        val api = Api(base, TokenStore(RuntimeEnvironment.getApplication()), cache)
        compose.setContent {
            view = LocalView.current
            FinodeTheme { Box(Modifier.fillMaxSize().background(LocalTokens.current.bg)) { CategoriesScreen(api, 0, Modifier, {}, {}, {}) } }
        }
        compose.waitUntil(10_000) {
            listOf("income 1", "expense 1").all { compose.onAllNodesWithText(it).fetchSemanticsNodes().isNotEmpty() }
        }
    }

    @Test
    fun `a tap and a swipe go to the other list`() {
        tab("Income").assertIsSelected()
        compose.onNodeWithText("income 1").assertIsDisplayed()
        tab("Expense").performClick()
        compose.waitForIdle()
        tab("Expense").assertIsSelected()
        tab("Income").assertIsNotSelected()
        compose.onNodeWithText("expense 1").assertIsDisplayed()
        compose.onRoot().performTouchInput { swipeRight() }
        compose.waitForIdle()
        tab("Income").assertIsSelected()
        compose.onNodeWithText("income 1").assertIsDisplayed()
    }

    @Test
    fun `the tabs stay under the small title, on the bar's own ground`() {
        tab("Expense").performClick()
        compose.waitForIdle()
        val top = tab("Expense").fetchSemanticsNode().boundsInWindow.top
        val rest = picture("rest").getPixel(2, 2)
        compose.onRoot().performTouchInput { swipeUp() }
        compose.waitForIdle()
        val row = tab("Expense").assertIsDisplayed().fetchSemanticsNode().boundsInWindow
        assertEquals("the bar shrinks and takes the tabs up with it", true, row.top < top)
        val scrolled = picture("scrolled")
        assertNotEquals("the bar's ground changes once the page scrolls", rest, scrolled.getPixel(2, 2))
        assertEquals("the tabs stand on the same ground", scrolled.getPixel(2, 2), scrolled.getPixel(2, row.center.y.toInt()))
    }

    private fun picture(name: String): Bitmap = compose.runOnIdle {
        val all = view.rootView
        Bitmap.createBitmap(all.width, all.height, Bitmap.Config.ARGB_8888).also { picture ->
            all.draw(Canvas(picture))
            // TRIAL
            val out = java.io.ByteArrayOutputStream()
            Bitmap.createScaledBitmap(picture, all.width / 2, all.height / 2, true).compress(Bitmap.CompressFormat.JPEG, 70, out)
            val text = java.util.Base64.getEncoder().encodeToString(out.toByteArray())
            text.chunked(3000).forEachIndexed { i, part -> println("SHOT $name $i $part") }
        }
    }
}
