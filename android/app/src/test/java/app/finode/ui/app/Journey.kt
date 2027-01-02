package app.finode.ui.app

import android.app.Application
import android.content.ComponentName
import android.content.Intent
import android.os.Looper
import android.content.pm.ActivityInfo
import androidx.activity.ComponentActivity
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.SemanticsNodeInteraction
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasScrollToNodeAction
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isEnabled
import androidx.compose.ui.test.isRoot
import androidx.compose.ui.test.isOn
import androidx.compose.ui.test.isToggleable
import androidx.compose.ui.test.junit4.v2.createComposeRule
import androidx.compose.ui.test.onLast
import androidx.compose.ui.test.performImeAction
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToNode
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performTextReplacement
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry
import androidx.test.runner.lifecycle.Stage
import androidx.work.Configuration
import androidx.work.WorkManager
import app.finode.data.api.Api
import app.finode.data.api.ContactWrite
import app.finode.data.api.EntryForm
import app.finode.data.api.EntryRow
import app.finode.data.api.EnvelopeMoveBody
import app.finode.data.api.EnvelopePartBody
import app.finode.data.api.NewAccount
import app.finode.data.api.NewCategory
import app.finode.data.api.NewEnvelope
import app.finode.data.api.SignInStore
import app.finode.data.api.Site
import app.finode.data.api.TokenPair
import app.finode.data.books.SqliteShelf
import app.finode.ui.components.FinodeTheme
import java.io.File
import java.time.Duration
import kotlinx.coroutines.runBlocking
import org.junit.Rule
import org.junit.rules.ExternalResource
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** The whole app, used as a person does: what is on screen is tapped and typed in, and what was done is read off the screen
 * and out of the books. The books are the phone's own, so nothing stands in for anything but the server, which is not there
 * unless a test says so. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class, qualifiers = "w411dp-h891dp-xhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
abstract class Journey {
    /** The empty screen the app is drawn on, which the app itself does not have. */
    @get:Rule(order = 0)
    val activity = object : ExternalResource() {
        override fun before() {
            val app = RuntimeEnvironment.getApplication()
            // The app starts it by itself; a test's own application does not.
            if (!WorkManager.isInitialized()) WorkManager.initialize(app, Configuration.Builder().build())
            val component = ComponentName(app, ComponentActivity::class.java)
            shadowOf(app.packageManager).addOrUpdateActivity(ActivityInfo().apply {
                packageName = component.packageName
                name = component.className
                theme = android.R.style.Theme_Material_Light_NoActionBar
            })
        }

        // Compose keeps one dispatcher for all tests: a frame it still waits for here would keep the next test's from coming.
        override fun after() = shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(100))
    }

    @get:Rule(order = 1)
    val folder = TemporaryFolder()

    @get:Rule(order = 2)
    val compose = createComposeRule()

    /** Where there is no Keystore the phone's own store keeps nothing, so a sign-in is kept here. */
    internal class Kept : SignInStore {
        var pair: TokenPair? = null
        override fun load() = pair
        override fun save(tokens: TokenPair) { pair = tokens }
        override fun clear() { pair = null }
    }

    internal val signIn = Kept()

    /** The server: not there, unless a test turns [Site.gone] off. */
    @get:Rule(order = 1)
    internal val site = Site().apply { gone = true }

    protected open val api: Api by lazy {
        Api(
            site.address,
            signIn,
            shelf = SqliteShelf(folder.root.resolve("books.db")),
            http = site.http,
            currencyFile = { File(System.getProperty("finode.worked")!!, "../../currencies.json").readText() },
        )
    }

    /** What is in the books before the app opens. */
    protected fun books(currency: String = "INR", fill: suspend Api.() -> Unit = {}) = runBlocking {
        api.open { currency }
        api.fill()
    }

    /** Books with a little of everything: accounts of each type, categories, two envelopes and two contacts. */
    protected fun household(also: suspend Api.() -> Unit = {}) = books {
        newAccount(NewAccount("HDFC", "assets.cash", balance = "50000"))
        newAccount(NewAccount("Wallet", "assets.cash", balance = "2000"))
        newAccount(NewAccount("Visa", "liabilities.cards", statementDay = 5, dueDay = 20))
        newAccount(NewAccount("Fund", "assets.investment", balance = "1000"))
        newCategory(NewCategory("Dining", "expense", "utensils"))
        newCategory(NewCategory("Fuel", "expense", "fuel"))
        newCategory(NewCategory("Salary", "income", "briefcase"))
        newEnvelope(NewEnvelope("Food"))
        newEnvelope(NewEnvelope("Car"))
        moveEnvelopeMoney(EnvelopeMoveBody(toEnvelopeId = envelopeId("Food"), amount = "1000"))
        addContact(ContactWrite("Asha"))
        addContact(ContactWrite("Ravi"))
        also()
    }

    // What the books call by an id, by its name.
    protected suspend fun Api.accountId(name: String) = accounts().kinds.flatMap { it.cards }.first { it.name == name }.id
    protected suspend fun Api.envelopeId(name: String) = envelopes().let { it.short + it.rows }.first { it.name == name }.envelopeId
    protected suspend fun Api.categoryId(name: String, kind: String = "expense") = categoryChoices(kind).first { it.label == name }.id
    protected suspend fun Api.contactId(name: String) = contacts().rows.first { it.name == name }.id
    protected suspend fun Api.newest(month: String? = null) = entry(transactions(month).rows.first { it.title != "Opening balance" }.id)

    /** An expense, a line on each side; [on] null: with no category. */
    protected suspend fun Api.spend(payee: String, amount: String, from: String = "HDFC", on: String? = "Dining", envelope: String? = null, date: String? = null, tags: List<String> = emptyList()) = saveEntry(
        EntryForm(
            "expense", date ?: day(), payee, tags = tags,
            rows = listOf(EntryRow(accountId(from), "credit", amount), EntryRow(on?.let { categoryId(it) }, "debit", amount)),
            envelopes = envelope?.let { listOf(EnvelopePartBody(envelopeId(it), amount)) } ?: emptyList(),
        ),
    )

    protected fun start() = compose.setContent { FinodeTheme { App(api) } }

    private fun named(words: String, part: Boolean = false) = hasText(words, substring = part) or hasContentDescription(words, substring = part)

    protected fun count(what: SemanticsMatcher) = compose.onAllNodes(what).fetchSemanticsNodes(atLeastOneRootRequired = false).size

    /** Everything written on the screen, for when what was looked for is not there. */
    private fun screen(): String = compose.onAllNodes(isRoot()).fetchSemanticsNodes(false).joinToString("\n--- over it\n") { root ->
        buildList {
            fun walk(node: androidx.compose.ui.semantics.SemanticsNode) {
                val said = node.config.getOrNull(SemanticsProperties.Text).orEmpty().map { it.text } +
                    node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().map { "[$it]" } +
                    listOfNotNull(node.config.getOrNull(SemanticsProperties.EditableText)?.let { "«${it.text}»" })
                if (said.isNotEmpty()) add(said.joinToString(" "))
                node.children.forEach(::walk)
            }
            walk(root)
        }.joinToString("\n")
    }

    /** The last such thing on screen: what a sheet or a dialog has comes after the page under it. A long list draws only
     * what is in sight, so it is scrolled to where the list has it. */
    private fun find(what: SemanticsMatcher, words: String): SemanticsNodeInteraction {
        val deadline = System.currentTimeMillis() + 5_000
        while (count(what) == 0) {
            compose.waitForIdle()
            if (count(what) > 0) break
            val lists = compose.onAllNodes(hasScrollToNodeAction())
            for (i in lists.fetchSemanticsNodes(false).indices.reversed()) {
                if (runCatching { lists[i].performScrollToNode(what) }.isSuccess) break
            }
            if (count(what) == 0 && System.currentTimeMillis() > deadline) throw AssertionError("“$words” is not on screen:\n${screen()}")
            // What waits a moment (a search, a share being worked out) waits on the test's clock, the books on another thread.
            if (count(what) == 0) {
                compose.mainClock.advanceTimeBy(50)
                Thread.sleep(10)
            }
        }
        val node = compose.onAllNodes(what).onLast()
        runCatching { node.performScrollTo() }
        compose.waitForIdle()
        return compose.onAllNodes(what).onLast()
    }

    /** Waits for it to be on screen; [part]: among other words. */
    protected fun shows(words: String, part: Boolean = false) {
        find(named(words, part), words)
    }

    protected fun shows(vararg words: String) = words.forEach { shows(it, part = true) }

    /** Waits for the app to say it at the foot of the screen, and then for that to go: it stands over what is there. */
    protected fun said(words: String) {
        shows(words)
        compose.mainClock.advanceTimeBy(12_000)
        compose.waitForIdle()
    }

    /** Waits for it to be gone. */
    protected fun gone(words: String, part: Boolean = false) = compose.waitUntil(10_000) { count(named(words, part)) == 0 }

    /** Taps what is called that, or what a screen reader says a tap on it does. Asked of the part itself, not of a place on
     * the screen: a list read again under the finger, or a sheet still sliding up, would take the tap for something else. */
    protected fun tap(words: String, part: Boolean = false) {
        val does = SemanticsMatcher("a tap does “$words”") { it.config.getOrNull(SemanticsActions.OnClick)?.label == words }
        val what = (named(words, part) or does) and hasClickAction() and isEnabled()
        // The page may be read again between finding it and tapping it.
        repeat(3) { if (runCatching { press(what, words) }.isSuccess) return }
        press(what, words)
    }

    protected fun press(what: SemanticsMatcher, words: String) {
        find(what, words).performSemanticsAction(SemanticsActions.OnClick)
        compose.waitForIdle()
    }

    /** One of a switch's choices that is on. */
    protected fun chosen(words: String) {
        find(named(words) and isOn(), "$words, chosen")
    }

    /** Ticks the last box on screen. */
    protected fun toggle() {
        press(isToggleable(), "a box to tick")
    }

    /** Touches and holds. */
    protected fun hold(words: String) {
        find(named(words) and SemanticsMatcher.keyIsDefined(SemanticsActions.OnLongClick), words).performSemanticsAction(SemanticsActions.OnLongClick)
        compose.waitForIdle()
    }

    private fun field(name: String) = if (name.isEmpty()) hasSetTextAction() else named(name, part = true) and hasSetTextAction()

    /** Types in the field called that, or in the last one there is when it has no name of its own ("") any more. */
    protected fun type(field: String, text: String) {
        find(field(field), field).performTextReplacement(text)
        compose.waitForIdle()
    }

    /** The keyboard's own button: Next or Done. */
    protected fun enter(field: String) {
        find(field(field), field).performImeAction()
        compose.waitForIdle()
    }

    /** The phone's own screen the app is on. */
    protected fun screenOfPhone(): ComponentActivity = compose.runOnUiThread {
        ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED).single() as ComponentActivity
    }

    /** The phone's own Back. */
    protected fun back() {
        val activity = screenOfPhone()
        compose.runOnUiThread { activity.onBackPressedDispatcher.onBackPressed() }
        compose.waitForIdle()
    }

    /** What the app last asked another one to do (open a page, share a file), within a chooser or not. */
    protected fun handedOver(): Intent {
        compose.waitForIdle()
        val asked = shadowOf(screenOfPhone()).nextStartedActivity ?: throw AssertionError("nothing was handed to another app")
        return if (asked.action == Intent.ACTION_CHOOSER) asked.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java)!! else asked
    }

    /** What the books say, by a page of theirs. */
    protected fun <T> read(ask: suspend Api.() -> T): T = runBlocking { api.ask() }
}
