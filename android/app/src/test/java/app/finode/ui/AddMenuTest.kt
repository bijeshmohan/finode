package app.finode.ui

import android.app.Application
import android.content.ComponentName
import android.content.pm.ActivityInfo
import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.longClick
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTouchInput
import app.finode.entry.Kind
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

/** The + on every page: a tap opens its three kinds right above it, and holding it goes straight to Expense. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class, qualifiers = "w411dp-h891dp-xhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class AddMenuTest {
    /** The empty screen the menu is drawn on, which the app itself does not have. */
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
    val compose = createComposeRule()

    private val picked = mutableListOf<Kind>()

    @Before
    fun show() {
        compose.setContent {
            FinodeTheme { Box(Modifier.fillMaxSize(), contentAlignment = Alignment.BottomEnd) { AddMenu { picked += it } } }
        }
    }

    @Test
    fun `a tap offers the three kinds and a pick opens one`() {
        compose.onNodeWithContentDescription("New transaction").performClick()
        for (kind in listOf(Kind.INCOME, Kind.TRANSFER, Kind.EXPENSE)) compose.onNodeWithText(kind.label).assertIsDisplayed()
        // TEMPORARY: the picture in the log.
        val bytes = java.io.ByteArrayOutputStream().also { compose.onRoot().captureToImage().asAndroidBitmap().compress(android.graphics.Bitmap.CompressFormat.JPEG, 80, it) }.toByteArray()
        java.util.Base64.getEncoder().encodeToString(bytes).chunked(4000).forEachIndexed { n, part -> println("PIC|z Menu|$n|$part") }
        assertEquals(emptyList<Kind>(), picked)
        compose.onNodeWithText(Kind.TRANSFER.label).performClick()
        compose.waitForIdle()
        assertEquals(listOf(Kind.TRANSFER), picked)
    }

    @Test
    fun `holding goes straight to Expense and opens no menu`() {
        compose.onNodeWithContentDescription("New transaction").performTouchInput { longClick() }
        compose.waitForIdle()
        assertEquals(listOf(Kind.EXPENSE), picked)
        compose.onNodeWithContentDescription("New transaction").assertIsDisplayed()
    }
}
