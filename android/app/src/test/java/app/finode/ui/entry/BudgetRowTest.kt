package app.finode.ui.entry

import android.app.Application
import android.content.ComponentName
import android.content.pm.ActivityInfo
import android.graphics.Bitmap
import android.graphics.Canvas
import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsOff
import androidx.compose.ui.test.assertIsOn
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import app.finode.data.api.Api
import app.finode.data.api.ViewCache
import app.finode.data.auth.TokenStore
import app.finode.money.Grouping
import app.finode.ui.components.Books
import app.finode.ui.components.FinodeTheme
import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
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

/** Money with a contact has a card with Material's switch, Inside budget, and outside the budget the envelope that pays (the
 * owner's choice, 2026-12-30). Drawn from the worked examples' answers; the picture is kept in the build's reports. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class, qualifiers = "w411dp-h891dp-xhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class BudgetRowTest {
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
    val compose = createAndroidComposeRule<ComponentActivity>()

    /** Opens the form as [ask] does, on what the server answered to it. */
    private fun show(ask: Map<String, String>) {
        val base = "http://127.0.0.1:9"
        val cache = ViewCache(folder.root)
        val path = "/api/views/entry-form" + if (ask.isEmpty()) "" else ask.entries.joinToString("&", "?") { "${it.key}=${it.value}" }
        cache.write(base + path, pages.getValue(path).toString())
        val api = Api(base, TokenStore(RuntimeEnvironment.getApplication()), cache)
        compose.setContent {
            FinodeTheme { AddScreen(api, Books(TODAY, "INR", Grouping.INDIAN), Modifier.fillMaxSize(), ask = ask) {} }
        }
        compose.waitUntil(10_000) { compose.onAllNodesWithText("Today").fetchSemanticsNodes().isNotEmpty() }
    }

    private val pages by lazy {
        val example = Json.parseToJsonElement(File(System.getProperty("finode.worked")!!, "household.json").readText()).jsonObject
        example.getValue("days").jsonArray.map { it.jsonObject }.first { it.getValue("today").jsonPrimitive.content == TODAY }
            .getValue("pages").jsonArray.associate { it.jsonObject.getValue("path").jsonPrimitive.content to it.jsonObject.getValue("answer") }
    }

    /** The contact the worked examples lend to. */
    private val contact by lazy {
        pages.keys.first { it.startsWith("/api/views/entry-form?move=lend&outside=1&with=") }.substringAfter("with=")
    }

    @Test
    fun `lending from a contact's page starts outside the budget and can be put inside`() {
        show(linkedMapOf("move" to "lend", "outside" to "1", "with" to contact))
        compose.onNodeWithText("Inside budget").assertIsDisplayed().assertIsOff()
        compose.onNodeWithContentDescription("Envelope: Optional").assertIsDisplayed()
        val window = compose.activity.window.decorView
        compose.runOnUiThread {
            val picture = Bitmap.createBitmap(window.width, window.height, Bitmap.Config.ARGB_8888)
            window.draw(Canvas(picture))
            val reports = File("build/reports/budget-row").apply { mkdirs() }
            File(reports, "lend.png").outputStream().use { picture.compress(Bitmap.CompressFormat.PNG, 100, it) }
        }
        compose.onNodeWithText("Inside budget").performClick()
        compose.onNodeWithText("Inside budget").assertIsOn()
        compose.onNodeWithContentDescription("Envelope: Optional").assertDoesNotExist()
    }

    @Test
    fun `an entry with no contact has no such choice`() {
        show(emptyMap())
        compose.onNodeWithText("Inside budget").assertDoesNotExist()
    }

    private companion object {
        const val TODAY = "2026-09-10"
    }
}
