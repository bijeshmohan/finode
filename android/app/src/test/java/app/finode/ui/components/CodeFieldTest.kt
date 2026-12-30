package app.finode.ui.components

import android.app.Application
import android.content.ComponentName
import android.content.pm.ActivityInfo
import androidx.activity.ComponentActivity
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.padding
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.toPixelMap
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.unit.dp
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

/** The six boxes for a code: only the digits of what is typed or pasted, no more than an authenticator app shows. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class, qualifiers = "w411dp-h891dp-xhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class CodeFieldTest {
    /** The empty screen the boxes are drawn on, which the app itself does not have. */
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

    /** On the iPhone the outer corners of the first and the last box were cut off (2026-12-30). Just inside each outer
     * corner there is box, just at it the page's paper. */
    @Test
    fun `the first and the last box keep their corners`() {
        compose.setContent {
            FinodeTheme { Box(Modifier.background(LocalTokens.current.bg).padding(16.dp)) { CodeField("Code", "", {}) } }
        }
        val px = compose.onNodeWithContentDescription("Code").captureToImage().toPixelMap()
        fun at(dp: Int, size: Int, far: Boolean) = (dp * 2).let { if (far) size - 1 - it else it } // xhdpi: two pixels a dp
        val box = px[at(20, px.width, false), px.height / 2]
        val paper = px[at(0, px.width, false), 0]
        assertTrue("$box, $paper", box != paper)
        for (right in listOf(false, true)) for (low in listOf(false, true)) {
            assertEquals("right $right, low $low", box, px[at(6, px.width, right), at(6, px.height, low)])
            assertEquals("right $right, low $low", paper, px[at(1, px.width, right), at(1, px.height, low)])
        }
    }

    @Test
    fun `only digits are taken, and no more than fit`() {
        assertEquals("123456", codeOf("123 456"))
        assertEquals("123456", codeOf("12a34567"))
        assertEquals("", codeOf("١٢٣"))
    }
}
