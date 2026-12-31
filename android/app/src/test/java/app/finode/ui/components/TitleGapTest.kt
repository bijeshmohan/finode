package app.finode.ui.components

import android.app.Application
import android.content.ComponentName
import android.content.pm.ActivityInfo
import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.Looper
import android.view.View
import android.view.ViewGroup
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.node.RootForTest
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import app.finode.data.api.Api
import app.finode.data.api.ViewCache
import app.finode.data.auth.TokenStore
import app.finode.data.books.ListPages
import app.finode.money.Grouping
import app.finode.ui.accounts.AccountScreen
import app.finode.ui.accounts.AccountsScreen
import app.finode.ui.app.TodoScreen
import app.finode.ui.categories.CategoriesScreen
import app.finode.ui.categories.CategoryScreen
import app.finode.ui.envelopes.EnvelopeScreen
import app.finode.ui.envelopes.EnvelopesScreen
import app.finode.ui.contacts.ContactsScreen
import app.finode.ui.contacts.ContactScreen
import app.finode.ui.settings.SettingsScreen
import app.finode.ui.tags.TagsScreen
import app.finode.ui.transactions.ToSortScreen
import app.finode.ui.transactions.TransactionsScreen
import java.io.File
import java.time.Duration
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.shadows.ShadowChoreographer

/** Every page starts right under Material's large top app bar, whose title stands the same distance above its edge
 * (2026-12-24): each page is drawn from the worked examples'
 * answers (shared/examples/worked), and the gap is measured on the picture. The pictures are kept in the build's reports. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class, qualifiers = "w411dp-h891dp-xhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class TitleGapTest {
    @get:Rule
    val folder = TemporaryFolder()

    private val base = "http://127.0.0.1:9"
    private val books = Books("2026-09-10", "INR", Grouping.INDIAN)
    private val cache by lazy { ViewCache(folder.root) }
    private val api by lazy { Api(base, TokenStore(RuntimeEnvironment.getApplication()), cache) }
    private val pages: Map<String, JsonElement> by lazy {
        val example = Json.parseToJsonElement(File(System.getProperty("finode.worked")!!, "household.json").readText()).jsonObject
        example.getValue("days").jsonArray.map { it.jsonObject }
            .first { it.getValue("today").jsonPrimitive.content == books.today }
            .getValue("pages").jsonArray.associate { it.jsonObject.getValue("path").jsonPrimitive.content to it.jsonObject.getValue("answer") }
    }

    private fun save(path: String, answer: JsonElement) = cache.write(base + path, answer.toString())

    private fun JsonElement.with(vararg changes: Pair<String, JsonElement>) = JsonObject(jsonObject + changes)

    /** The id of the thing called [name] under [list]. */
    private fun id(list: String, name: String) = pages.entries.first { (path, answer) ->
        path.startsWith(list) && (answer as? JsonObject)?.get("name")?.jsonPrimitive?.content == name
    }.key.removePrefix(list).substringBefore('?')

    @Test
    fun `every page starts the same distance under its title`() {
        pages.forEach { (path, answer) -> save(path, answer) }
        save("/api/profile/", Json.parseToJsonElement("""{"default_currency": "INR", "currency": "INR", "first_name": "Asha", "last_name": "Rao"}"""))
        val groceries = id("/api/views/categories/", "Groceries")
        save("/api/views/categories/$groceries", pages.getValue("/api/views/categories/$groceries?month=2026-09"))
        val at = Modifier
        val open: Open = {}
        val back = {}
        val done: Done = {}
        // The whole month as the app asks for it: the examples have it in two parts.
        val month = "/api/views/transactions?month=2026-09&offset=0&limit=${ListPages.PAGE}"
        val parts = listOf(0, 20).map { pages.getValue("/api/views/transactions?month=2026-09&offset=$it&limit=20").jsonObject }
        val entries = parts[0].with("rows" to JsonArray(parts.flatMap { it.getValue("rows").jsonArray }))
        save(month, entries)
        val envelope = pages.keys.first { it.startsWith("/api/views/envelope/") }.removePrefix("/api/views/envelope/")

        val gaps = linkedMapOf<String, Float>()
        fun page(name: String, title: String, under: Int = 0, content: @Composable () -> Unit) {
            gaps[name] = measure(name, title, under, content)
        }
        page("Envelopes, something to do", "Envelopes") { EnvelopesScreen(api, books, 0, at, open, done) }
        save("/api/views/envelopes", pages.getValue("/api/views/envelopes").with(
            "unallocated" to JsonPrimitive("0.00"), "short" to JsonArray(emptyList()), "to_sort" to JsonPrimitive(0), "credit" to JsonNull,
        ))
        page("Envelopes, nothing to do", "Envelopes") { EnvelopesScreen(api, books, 0, at, open, done) }
        page("Accounts", "Accounts") { AccountsScreen(api, books, 0, at, open, done) }
        // Material's tabs (48dp) stand right under the bar, and the lists start 16dp below them.
        page("Categories", "Categories", under = 64) { CategoriesScreen(api, 0, at, open, done) }
        page("Tags", "Tags") { TagsScreen(api, books, 0, at, open, done) }
        page("Transactions, upcoming", "Transactions") { TransactionsScreen(api, books, 0, at, open, back) }
        save(month, entries.with("upcoming" to JsonArray(emptyList())))
        page("Transactions", "Transactions") { TransactionsScreen(api, books, 0, at, open, back) }
        page("To sort", "To sort") { ToSortScreen(api, books, 0, at, open, back) }
        page("To-do", "To-do") { TodoScreen(api, books, 0, at, open, back) }
        page("Contacts", "Contacts") { ContactsScreen(api, books, 0, at, open, back, done) }
        for (name in listOf("Alice", "Bob")) {
            page("Contact $name", name) { ContactScreen(api, books, id("/api/views/contacts/", name), 0, at, open, back, done) }
        }
        for (name in listOf("HDFC", "Visa", "Home Loan")) {
            page("Account $name", name) { AccountScreen(api, books, id("/api/views/accounts/", name), 0, at, open, back, done) }
        }
        page("Category", "Groceries") { CategoryScreen(api, books, groceries, 0, at, open, back, done) }
        val envelopeName = pages.getValue("/api/views/envelope/$envelope").jsonObject.getValue("envelope").jsonObject.getValue("name").jsonPrimitive.content
        page("Envelope", envelopeName) { EnvelopeScreen(api, books, envelope, 0, at, open, back, done) }
        page("Settings", "Settings") { SettingsScreen(api, books, "asha@example.com", true, false, 0, at, open, back, {}, done) }

        // Right under the bar; a switch is a little smaller than the room it is tapped in.
        assertEquals("$gaps", emptyMap<String, Float>(), gaps.filterValues { it !in -0.6f..4.6f })
    }

    /** Draws a page and answers how far under its top bar (120dp, or 152dp with a quiet line under the title: Material's
     * own heights, and [under] more for what belongs to the bar) the first thing is drawn: a card's edge, a switch's, or the line of text that a heading sits on. */
    private fun measure(name: String, title: String, under: Int, content: @Composable () -> Unit): Float {
        // Frames come as the clock is moved on, as on a phone. Left alone each frame moves the clock itself, and the
        // loading page's endless pulse never lets the test go on.
        ShadowChoreographer.setPaused(true)
        ShadowChoreographer.setFrameDelay(Duration.ofMillis(16))
        val app = RuntimeEnvironment.getApplication()
        val component = ComponentName(app, ComponentActivity::class.java)
        shadowOf(app.packageManager).addOrUpdateActivity(ActivityInfo().apply {
            packageName = component.packageName
            this.name = component.className
            theme = android.R.style.Theme_Material_Light_NoActionBar
        })
        val controller = Robolectric.buildActivity(ComponentActivity::class.java).setup()
        val activity = controller.get()
        activity.setContent {
            FinodeTheme {
                // The bars stand as they do once grown, whichever tests ran before this one.
                CompositionLocalProvider(LocalBarsGrown provides remember { mutableStateOf(true) }) {
                    Box(Modifier.fillMaxSize().background(LocalTokens.current.bg)) { content() }
                }
            }
        }
        val window = activity.window.decorView
        var texts = emptyList<SemanticsNode>()
        // The page's copy is read on another thread and shown on this one, which here runs only when told to.
        for (turn in 1..200) {
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(50))
            texts = roots(window).flatMap { all(it.semanticsOwner.rootSemanticsNode) }.filter { it.config.getOrNull(SemanticsProperties.Text) != null }
            // Transactions shows its title before its entries are read.
            if (texts.any { text(it) == title } && texts.any { it.boundsInWindow.top > 152 * activity.resources.displayMetrics.density }) break
            Thread.sleep(10)
        }
        repeat(10) {
            Thread.sleep(20)
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(100))
        }

        val picture = Bitmap.createBitmap(window.width, window.height, Bitmap.Config.ARGB_8888)
        window.draw(Canvas(picture))
        // Read once drawn: drawing lays out what came last.
        texts = roots(window).flatMap { all(it.semanticsOwner.rootSemanticsNode) }.filter { it.config.getOrNull(SemanticsProperties.Text) != null }
        val reports = File("build/reports/title-gap").apply { mkdirs() }
        File(reports, name.replace(Regex("[^A-Za-z0-9]+"), "-") + ".png").outputStream().use { picture.compress(Bitmap.CompressFormat.PNG, 100, it) }

        val density = activity.resources.displayMetrics.density
        val head = texts.filter { text(it) == title }.maxByOrNull { it.boundsInWindow.height } ?: error("$name never showed its title: ${texts.map(::text)}")
        val sub = texts.any { it.boundsInWindow.top - head.boundsInWindow.bottom in 0f..(3 * density) }
        val end = ((if (sub) 152 else 120) + under) * density
        val paper = Color(0xFFF4F5F2).toArgb() // The light page, Theme.kt
        val first = (end.toInt() until picture.height).firstOrNull { y -> (0 until picture.width).any { x -> picture.getPixel(x, y) != paper } } ?: picture.height
        // A card is cut from the page's edge to edge; text starts at the top of its line, not of its ink.
        val line = texts.map { it.boundsInWindow.top }.filter { it >= end }.minOrNull() ?: Float.MAX_VALUE
        val gap = (minOf(first.toFloat(), line) - end) / density
        controller.pause().stop().destroy()
        return gap
    }

    private fun text(node: SemanticsNode) = node.config.getOrNull(SemanticsProperties.Text)?.joinToString("")

    private fun all(node: SemanticsNode): List<SemanticsNode> = listOf(node) + node.children.flatMap(::all)

    private fun roots(view: View): List<RootForTest> =
        listOfNotNull(view as? RootForTest) + ((view as? ViewGroup)?.let { g -> (0 until g.childCount).flatMap { roots(g.getChildAt(it)) } }.orEmpty())
}
