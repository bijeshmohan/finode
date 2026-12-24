@file:OptIn(ExperimentalMaterial3ExpressiveApi::class)

package app.finode.ui

import android.app.Application
import android.content.ComponentName
import android.content.pm.ActivityInfo
import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.Looper
import android.os.SystemClock
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.FloatingActionButtonMenu
import androidx.compose.material3.FloatingActionButtonMenuItem
import androidx.compose.material3.Text
import androidx.compose.material3.ToggleFloatingActionButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.node.RootForTest
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import app.finode.api.Api
import app.finode.api.EntryFormView
import app.finode.api.PickGroup
import app.finode.api.PickOption
import app.finode.api.ViewCache
import app.finode.auth.TokenStore
import app.finode.books.ListPages
import app.finode.entry.BillSplit
import app.finode.entry.Method
import app.finode.money.Grouping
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
import org.robolectric.shadows.ShadowDialog
import java.io.File
import java.time.Duration

/** Every page starts right under Material's large top app bar, whose title stands the same distance above its edge
 * (2026-12-24): each page is drawn from the worked examples'
 * answers (backend/tests/worked), and the gap is measured on the picture. The pictures are kept in the build's reports. */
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
        fun page(name: String, title: String, content: @Composable () -> Unit) {
            gaps[name] = measure(name, title, {}, content)
        }
        page("Envelopes, something to do", "Envelopes") { EnvelopesScreen(api, books, 0, at, open, {}, done) }
        save("/api/views/envelopes", pages.getValue("/api/views/envelopes").with(
            "unallocated" to JsonPrimitive("0.00"), "short" to JsonArray(emptyList()), "to_sort" to JsonPrimitive(0), "credit" to JsonNull,
        ))
        page("Envelopes, nothing to do", "Envelopes") { EnvelopesScreen(api, books, 0, at, open, {}, done) }
        page("Accounts", "Accounts") { AccountsScreen(api, books, 0, at, open, {}, done) }
        page("Categories", "Categories") { CategoriesScreen(api, 0, at, open, {}, done) }
        page("Tags", "Tags") { TagsScreen(api, books, 0, at, open, {}, done) }
        page("Transactions, upcoming", "Transactions") { TransactionsScreen(api, books, 0, at, open, back) }
        save(month, entries.with("upcoming" to JsonArray(emptyList())))
        page("Transactions", "Transactions") { TransactionsScreen(api, books, 0, at, open, back) }
        page("To sort", "To sort") { ToSortScreen(api, books, 0, at, open, back) }
        page("To-do", "To-do") { TodoScreen(api, books, 0, at, open, back) }
        page("People", "People") { PeopleScreen(api, books, 0, at, open, back, done) }
        for (name in listOf("Alice", "Bob")) {
            page("Person $name", name) { PersonScreen(api, books, id("/api/views/people/", name), 0, at, open, back, done) }
        }
        for (name in listOf("HDFC", "Visa", "Home Loan")) {
            page("Account $name", name) { AccountScreen(api, books, id("/api/views/accounts/", name), 0, at, open, back, done) }
        }
        page("Category", "Groceries") { CategoryScreen(api, books, groceries, 0, at, open, back, done) }
        val envelopeName = pages.getValue("/api/views/envelope/$envelope").jsonObject.getValue("envelope").jsonObject.getValue("name").jsonPrimitive.content
        page("Envelope", envelopeName) { EnvelopeScreen(api, books, envelope, 0, at, open, back, done) }
        page("Settings", "Settings") { SettingsScreen(api, books, "asha@example.com", at, open, back, {}, done, {}) }

        // TEMPORARY: more pictures, to look at.
        val scroll = { _: List<SemanticsNode> -> touch(400f, 1300f, 400f, 300f) }
        fun menu(content: @Composable () -> Unit): @Composable () -> Unit = {
            content()
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.BottomEnd) { AddMenu { } }
        }
        val press = { nodes: List<SemanticsNode> ->
            val at0 = nodes.first { n -> n.config.getOrNull(SemanticsProperties.StateDescription) == "Closed" }.boundsInWindow.center
            touch(at0.x, at0.y, at0.x, at0.y)
        }
        val accounts: @Composable () -> Unit = { AccountsScreen(api, books, 0, at, open, {}, done) }
        val entry = entries.getValue("rows").jsonArray.first().jsonObject.getValue("id").jsonPrimitive.content
        measure("x Accounts plus", "Accounts", press, menu(accounts))
        fun plain(start: Boolean): @Composable () -> Unit = {
            var on by remember { mutableStateOf(start) }
            Text("Plain")
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.BottomEnd) {
                FloatingActionButtonMenu(on, { ToggleFloatingActionButton(on, { on = it }) { Text("+") } }) {
                    FloatingActionButtonMenuItem({}, { Text("One") }, { Text("1") })
                    FloatingActionButtonMenuItem({}, { Text("Two") }, { Text("2") })
                }
            }
        }
        measure("x Plain open", "Plain", {}, plain(true))
        val plus = { nodes: List<SemanticsNode> -> nodes.first { text(it) == "+" }.boundsInWindow.center.let { touch(it.x, it.y, it.x, it.y) } }
        measure("x Plain touched", "Plain", plus, plain(false))
        measure("x Plain slow", "Plain", { n -> plus(n); repeat(20) { Thread.sleep(50); screen!!.invalidate(); shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(50)) } }, plain(false))
        measure("x Accounts plus slow", "Accounts", { n -> press(n); repeat(20) { Thread.sleep(50); screen!!.invalidate(); shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(50)) } }, menu(accounts))
        measure("x Accounts scrolled", "Accounts", scroll, menu(accounts))
        measure("x Transactions scrolled", "Transactions", scroll) { TransactionsScreen(api, books, 0, at, open, back) }
        measure("x Categories scrolled", "Categories", scroll) { CategoriesScreen(api, 0, at, open, {}, done) }
        runCatching { measure("x Entry", "", {}) { EntryScreen(api, books, entry, at, back, open, back) } }.onFailure { println("GAP|x Entry|$it") }
        fun tap(label: String) = { nodes: List<SemanticsNode> ->
            val node = nodes.first { n -> n.config.getOrNull(SemanticsProperties.ContentDescription)?.contains(label) == true || text(n) == label }
            generateSequence(node) { it.parent }.firstNotNullOf { it.config.getOrNull(SemanticsActions.OnClick)?.action }.invoke()
            Unit
        }
        val picks = listOf("HDFC" to "192070.50", "Visa" to "-210", "Wallet" to "450").map { (n, b) -> PickOption(n, n, budget = true, balance = b) }
        val spent = listOf("Food" to "utensils", "Groceries" to "cart", "Rent" to "home").map { (n, i) -> PickOption(n, n, icon = i) }
        save("/api/views/entry-form", Json.encodeToJsonElement(EntryFormView.serializer(), EntryFormView(books.today, listOf(PickGroup("Cash", picks), PickGroup("Expense", spent)), total = "1240", payee = "DMart")))
        fun more(name: String, title: String, act: (List<SemanticsNode>) -> Unit, content: @Composable () -> Unit) {
            runCatching { measure(name, title, act, content) }.onFailure { println("GAP|$name|$it") }
        }
        more("y Filter", "Transactions", tap("Filter")) { TransactionsScreen(api, books, 0, at, open, back) }
        more("y New account", "Accounts", tap("New account"), accounts)
        more("y Order", "Settings", tap("Order of account types")) { SettingsScreen(api, books, "asha@example.com", at, open, back, {}, done, {}) }
        more("y Look", "Settings", tap("Appearance")) { SettingsScreen(api, books, "asha@example.com", at, open, back, {}, done, {}) }
        more("y Month", "Transactions", tap("September")) { TransactionsScreen(api, books, 0, at, open, back) }
        more("y Pick", "Accounts", {}) { accounts(); PickerSheet("From", listOf(PickGroup("Cash", picks), PickGroup("Expense", spent)), books, false, "account", emptySet(), null, {}, {}, {}) {} }
        more("y Pick several", "Accounts", {}) { accounts(); PickerSheet("From", listOf(PickGroup("Cash", picks)), books, false, "account", emptySet(), listOf("HDFC"), {}, {}, {}) {} }
        more("y Split", "Accounts", {}) { accounts(); BillSplitSheet(api, books, listOf(PickOption("a", "Alice"), PickOption("b", "Bob"), PickOption("c", "Carol")), "1240", books.today, BillSplit(people = listOf("a", "b")), {}) {} }
        more("y Add", "", {}) { AddScreen(api, books, at, onBack = back) { } }
        RuntimeEnvironment.setQualifiers("+night")
        more("y Split dark", "Accounts", {}) { accounts(); BillSplitSheet(api, books, listOf(PickOption("a", "Alice"), PickOption("b", "Bob")), "1240", books.today, BillSplit(method = Method.EXACT, people = listOf("a")), {}) {} }
        more("y Person dark", "Alice", {}) { PersonScreen(api, books, id("/api/views/people/", "Alice"), 0, at, open, back, done) }
        measure("x Accounts dark", "Accounts", press, menu(accounts))
        measure("x Transactions dark", "Transactions", {}) { TransactionsScreen(api, books, 0, at, open, back) }
        measure("x Envelopes dark", "Envelopes", {}) { EnvelopesScreen(api, books, 0, at, open, {}, done) }

        // Right under the bar; a switch is a little smaller than the room it is tapped in.
        assertEquals("$gaps", emptyMap<String, Float>(), gaps.filterValues { it !in -0.6f..4.6f })
    }

    /** Draws a page and answers how far under its top bar (120dp, or 152dp with a quiet line under the title: Material's
     * own heights) the first thing is drawn: a card's edge, a switch's, or the line of text that a heading sits on. */
    private fun measure(name: String, title: String, act: (List<SemanticsNode>) -> Unit, content: @Composable () -> Unit): Float {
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
        activity.setContent { FinodeTheme { Box(Modifier.fillMaxSize().background(LocalTokens.current.bg)) { content() } } }
        val window = activity.window.decorView
        screen = window
        var texts = emptyList<SemanticsNode>()
        // The page's copy is read on another thread and shown on this one, which here runs only when told to.
        for (turn in 1..200) {
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(50))
            texts = roots(window).flatMap { all(it.semanticsOwner.rootSemanticsNode) }.filter { it.config.getOrNull(SemanticsProperties.Text) != null }
            if (texts.any { text(it) == title }) break
            Thread.sleep(10)
        }
        // Transactions shows its title before its entries are read.
        repeat(10) {
            Thread.sleep(20)
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(100))
        }

        act(roots(window).flatMap { all(it.semanticsOwner.rootSemanticsNode) })
        repeat(30) { shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(100)) }

        val picture = Bitmap.createBitmap(window.width, window.height, Bitmap.Config.ARGB_8888)
        window.draw(Canvas(picture))
        ShadowDialog.getLatestDialog()?.takeIf { it.isShowing }?.window?.decorView?.draw(Canvas(picture))
        // Read once drawn: drawing lays out what came last.
        texts = roots(window).flatMap { all(it.semanticsOwner.rootSemanticsNode) }.filter { it.config.getOrNull(SemanticsProperties.Text) != null }
        val reports = File("build/reports/title-gap").apply { mkdirs() }
        File(reports, name.replace(Regex("[^A-Za-z0-9]+"), "-") + ".png").outputStream().use { picture.compress(Bitmap.CompressFormat.PNG, 100, it) }

        // TEMPORARY: the picture in the log.
        val small = Bitmap.createScaledBitmap(picture, picture.width * 3 / 4, picture.height * 3 / 4, true)
        val bytes = java.io.ByteArrayOutputStream().also { small.compress(Bitmap.CompressFormat.JPEG, 70, it) }.toByteArray()
        java.util.Base64.getEncoder().encodeToString(bytes).chunked(4000).forEachIndexed { n, part -> println("PIC|$name|$n|$part") }
        texts.filter { text(it) in listOf("Income", "Transfer", "Expense", "One", "Two") }.forEach { println("GAP|$name|${text(it)} ${it.boundsInWindow}") }
        if (title.isEmpty()) return 0f

        val density = activity.resources.displayMetrics.density
        val head = texts.filter { text(it) == title }.maxByOrNull { it.boundsInWindow.height } ?: error("$name never showed its title: ${texts.map(::text)}")
        val sub = texts.any { it.boundsInWindow.top - head.boundsInWindow.bottom in 0f..(3 * density) }
        val end = (if (sub) 152 else 120) * density
        val paper = Color(0xFFF4F5F2).toArgb() // The light page, Theme.kt
        val first = (end.toInt() until picture.height).firstOrNull { y -> (0 until picture.width).any { x -> picture.getPixel(x, y) != paper } } ?: picture.height
        // A card is cut from the page's edge to edge; text starts at the top of its line, not of its ink.
        val line = texts.map { it.boundsInWindow.top }.filter { it >= end }.minOrNull() ?: Float.MAX_VALUE
        val gap = (minOf(first.toFloat(), line) - end) / density
        println("GAP|$name|$gap")
        controller.pause().stop().destroy()
        return gap
    }

    // TEMPORARY: a finger down at one place and up at another.
    private var screen: View? = null

    private fun touch(x: Float, y: Float, toX: Float, toY: Float) {
        val start = SystemClock.uptimeMillis()
        fun send(action: Int, px: Float, py: Float) {
            MotionEvent.obtain(start, SystemClock.uptimeMillis(), action, px, py, 0).let { screen!!.dispatchTouchEvent(it); it.recycle() }
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(16))
        }
        send(MotionEvent.ACTION_DOWN, x, y)
        if (x != toX || y != toY) for (i in 1..20) send(MotionEvent.ACTION_MOVE, x + (toX - x) * i / 20, y + (toY - y) * i / 20)
        send(MotionEvent.ACTION_UP, toX, toY)
    }

    private fun text(node: SemanticsNode) = node.config.getOrNull(SemanticsProperties.Text)?.joinToString("")

    private fun all(node: SemanticsNode): List<SemanticsNode> = listOf(node) + node.children.flatMap(::all)

    private fun roots(view: View): List<RootForTest> =
        listOfNotNull(view as? RootForTest) + ((view as? ViewGroup)?.let { g -> (0 until g.childCount).flatMap { roots(g.getChildAt(it)) } }.orEmpty())
}
