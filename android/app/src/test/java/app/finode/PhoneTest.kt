package app.finode

import android.Manifest
import android.app.NotificationManager
import android.appwidget.AppWidgetManager
import android.content.Context
import android.content.Intent
import android.hardware.biometrics.BiometricManager
import android.hardware.biometrics.BiometricPrompt
import android.os.CancellationSignal
import android.os.Looper
import android.view.View
import android.view.WindowManager
import android.widget.TextView
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.v2.createEmptyComposeRule
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.performSemanticsAction
import androidx.lifecycle.Lifecycle
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import androidx.work.Configuration
import androidx.work.CoroutineWorker
import androidx.work.ListenableWorker
import androidx.work.WorkManager
import androidx.work.testing.TestListenableWorkerBuilder
import app.finode.crash.CrashReports
import app.finode.data.api.Glance
import app.finode.data.api.HomeView
import app.finode.data.api.NewAccount
import app.finode.data.api.NewEnvelope
import app.finode.data.api.EnvelopeMoveBody
import app.finode.data.api.EntryForm
import app.finode.data.api.EntryRow
import app.finode.data.api.TokenPair
import app.finode.data.auth.TokenStore
import app.finode.data.sync.SendWorker
import app.finode.lock.AppLock
import app.finode.remind.BillReminderWorker
import app.finode.money.groupingFor
import app.finode.remind.BillReminders
import app.finode.widget.ComingUpWidget
import app.finode.widget.LeftToSpendWidget
import app.finode.widget.WidgetFeed
import app.finode.widget.WidgetSnapshot
import java.io.File
import java.time.Duration
import java.time.LocalDate
import java.util.concurrent.Executor
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.Implementation
import org.robolectric.annotation.Implements
import org.robolectric.annotation.Resetter
import org.robolectric.shadow.api.Shadow
import org.robolectric.shadows.ShadowBiometricManager
import org.robolectric.shadows.ShadowSystemClock
import org.robolectric.util.ReflectionHelpers

/** finode as the phone runs it: its own application, screen, lock, jobs, reminders and widgets, on books of its own. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = PhoneTest.Phone::class, qualifiers = "w411dp-h891dp-xhdpi", shadows = [PhoneTest.Finger::class])
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class PhoneTest {
    @get:Rule(order = 0)
    internal val keystore = Keystore()

    @get:Rule(order = 1)
    val compose = createEmptyComposeRule()

    private val phone get() = RuntimeEnvironment.getApplication() as FinodeApplication
    private val api get() = phone.api

    /** Android starts what schedules jobs before the application; Robolectric only after it. */
    class Phone : FinodeApplication() {
        override fun onCreate() {
            if (!WorkManager.isInitialized()) WorkManager.initialize(this, Configuration.Builder().build())
            super.onCreate()
        }
    }

    /** Android's own sheet that asks for a finger, a face or the screen lock. */
    @Implements(BiometricPrompt::class)
    class Finger {
        @Implementation
        protected fun authenticate(cancel: CancellationSignal, executor: Executor, callback: BiometricPrompt.AuthenticationCallback) {
            asked = callback
        }

        companion object {
            var asked: BiometricPrompt.AuthenticationCallback? = null

            @Resetter
            @JvmStatic
            fun reset() { asked = null }
        }
    }

    @Before
    fun start() = AppLock.startAnew()

    @After
    fun end() {
        AppLock.startAnew()
        Thread.setDefaultUncaughtExceptionHandler(null)
    }

    private fun shows(words: String) = compose.waitUntil(10_000) {
        shadowOf(Looper.getMainLooper()).idle()
        compose.onAllNodes(hasText(words, substring = true) or hasContentDescription(words)).fetchSemanticsNodes(false).isNotEmpty()
    }

    private fun lockable() = Shadow.extract<ShadowBiometricManager>(phone.getSystemService(BiometricManager::class.java)).setCanAuthenticate(true)

    /** A card with a bill due tomorrow or, at the end of a month, just overdue. */
    private fun household(spentAgo: Long = 10) = runBlocking {
        val today = LocalDate.now()
        api.open { "INR" }
        api.newAccount(NewAccount("HDFC", "assets.cash", balance = "50000"))
        api.newAccount(
            NewAccount("Visa", "liabilities.cards", statementDay = today.minusDays(5).dayOfMonth.coerceAtMost(28), dueDay = today.plusDays(1).dayOfMonth.coerceAtMost(28)),
        )
        val visa = api.accounts().kinds.flatMap { it.cards }.first { it.name == "Visa" }.id
        fun spent(payee: String, amount: String, on: LocalDate) =
            EntryForm("expense", on.toString(), payee, rows = listOf(EntryRow(visa, "credit", amount), EntryRow(null, "debit", amount)))
        api.saveEntry(spent("Taj", "900", today.minusDays(spentAgo)))
        api.newEnvelope(NewEnvelope("Food"))
    }

    private fun tap(words: String) {
        shows(words)
        compose.onAllNodes((hasText(words) or hasContentDescription(words)) and hasClickAction()).onFirst().performSemanticsAction(SemanticsActions.OnClick)
    }

    private fun opened(intent: Intent = Intent(phone, MainActivity::class.java)) = ActivityScenario.launch<MainActivity>(intent)

    @Test
    fun `it opens on books of its own, and a shortcut goes to its place`() {
        opened().use { finode ->
            shows("Add your first account")
            for ((place, shown) in listOf("transactions" to "No transactions yet", "budgets" to "Add your first account", "add" to "Amount")) {
                finode.onActivity { InstrumentationRegistry.getInstrumentation().callActivityOnNewIntent(it, Intent().putExtra("open", place)) }
                shows(shown)
            }
        }
        opened(Intent(phone, MainActivity::class.java).putExtra("open", "transactions")).use { shows("No transactions yet") }
    }

    @Test
    fun `books from before they were backed up are moved along`() {
        val old = File(phone.noBackupFilesDir, "books").apply { mkdirs() }
        File(old, "kept.txt").writeText("here")
        api
        assertEquals("here", File(phone.filesDir, "books/kept.txt").readText())
        assertFalse(old.exists())
    }

    @Test
    fun `the lock hides the books until a finger is given`() {
        lockable()
        AppLock.setEnabled(phone, true)
        opened().use { finode ->
            shows("finode is locked")
            fun sheet(): BiometricPrompt.AuthenticationCallback {
                compose.waitUntil(5_000) {
                    shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(100))
                    Finger.asked != null
                }
                return Finger.asked!!.also { Finger.asked = null }
            }
            sheet().onAuthenticationError(BiometricPrompt.BIOMETRIC_ERROR_USER_CANCELED, "Cancelled")
            shadowOf(Looper.getMainLooper()).idle()
            tap("Unlock")
            val sheet = sheet()
            sheet.onAuthenticationFailed()
            assertTrue(AppLock.locked.value)
            sheet.onAuthenticationSucceeded(ReflectionHelpers.newInstance(BiometricPrompt.AuthenticationResult::class.java))
            shows("Add your first account")

            // A minute away is forgiven, more is not.
            finode.moveToState(Lifecycle.State.CREATED)
            ShadowSystemClock.advanceBy(Duration.ofSeconds(30))
            finode.moveToState(Lifecycle.State.RESUMED)
            assertFalse(AppLock.locked.value)
            finode.moveToState(Lifecycle.State.CREATED)
            ShadowSystemClock.advanceBy(Duration.ofSeconds(61))
            finode.moveToState(Lifecycle.State.RESUMED)
            shows("finode is locked")
        }
    }

    @Test
    fun `the lock is turned on in Settings where the phone has one`() {
        lockable()
        opened().use {
            tap("Menu")
            tap("Settings")
            tap("Lock finode")
            compose.waitUntil(5_000) { AppLock.enabled(phone) }
            tap("Lock finode")
            compose.waitUntil(5_000) { !AppLock.enabled(phone) }
        }
    }

    @Test
    @Config(sdk = [32])
    fun `before Android 13 the recent apps are kept from the books by refusing every picture`() {
        opened().use { finode ->
            finode.onActivity {
                val secure = { it.window.attributes.flags and WindowManager.LayoutParams.FLAG_SECURE != 0 }
                AppLock.setEnabled(it, true)
                AppLock.hideFromRecents(it)
                assertTrue(secure())
                AppLock.setEnabled(it, false)
                AppLock.hideFromRecents(it)
                assertFalse(secure())
            }
        }
        assertTrue("nobody has to be asked then", BillReminders.allowed(phone))
    }

    private fun crash() = Thread.getDefaultUncaughtExceptionHandler()!!.uncaughtException(Thread.currentThread(), IllegalStateException("Rao"))

    @Test
    fun `after a crash finode asks once whether to tell`() {
        for ((answer, on) in listOf("Don’t send" to false, "Send" to true)) {
            phone.getSharedPreferences("finode", Context.MODE_PRIVATE).edit().clear().commit()
            CrashReports.load(phone)
            crash()
            CrashReports.load(phone) // opened again
            opened().use {
                shows("finode closed by itself")
                tap(answer)
                compose.waitUntil(5_000) { !CrashReports.state.value.asks }
                assertEquals(on, CrashReports.state.value.on)
            }
        }
    }

    @Test
    fun `a crash that can't be written down goes on to Android all the same`() {
        File(phone.noBackupFilesDir, "crash.json").mkdirs()
        crash()
        CrashReports.load(phone)
        assertNull(CrashReports.state.value.waiting)
    }

    private inline fun <reified W : ListenableWorker> run(): ListenableWorker.Result =
        runBlocking { (TestListenableWorkerBuilder<W>(phone).build() as CoroutineWorker).doWork() }

    @Test
    fun `a card's bill is reminded of once a day, if asked for`() {
        household()
        val notes = shadowOf(phone.getSystemService(NotificationManager::class.java))
        assertEquals(ListenableWorker.Result.success(), run<BillReminderWorker>())
        assertEquals("off until asked for", 0, notes.size())

        BillReminders.setEnabled(phone, true)
        assertEquals(1, WorkManager.getInstance(phone).getWorkInfosForUniqueWork("bill-reminders").get().size)
        run<BillReminderWorker>()
        assertEquals("the phone was not asked yet", 0, notes.size())
        shadowOf(phone).grantPermissions(Manifest.permission.POST_NOTIFICATIONS)
        run<BillReminderWorker>()
        run<BillReminderWorker>()
        val note = notes.allNotifications.single()
        assertTrue(shadowOf(note).contentTitle.toString().contains("Visa"))
        assertEquals(MainActivity::class.java.name, shadowOf(note.contentIntent).savedIntent.component?.className)
    }

    @Test
    fun `what waits is sent by a job of its own, once somebody is signed in`() {
        assertEquals(ListenableWorker.Result.success(), run<SendWorker>())
        SendWorker.schedule(phone)
        assertEquals(1, WorkManager.getInstance(phone).getWorkInfosForUniqueWork("send-offline-entries").get().size)
    }

    /** The address the tests are built with has no server. */
    @Test
    fun `with no server to reach the jobs are tried again later`() {
        TokenStore(phone).save(Json.decodeFromString(TokenPair.serializer(), """{"access_token": "a", "refresh_token": "r", "expires_in": 3600}"""))
        assertTrue(api.signedIn.value)
        assertEquals(ListenableWorker.Result.retry(), run<SendWorker>())
        BillReminders.setEnabled(phone, true)
        assertEquals(ListenableWorker.Result.retry(), run<BillReminderWorker>())
    }

    @Test
    fun `the widgets show what the app last read`() {
        val widgets = shadowOf(AppWidgetManager.getInstance(phone))
        val left = widgets.createWidget(LeftToSpendWidget::class.java, R.layout.widget_left)
        val coming = widgets.createWidget(ComingUpWidget::class.java, R.layout.widget_coming)
        fun text(widget: Int, part: Int) = widgets.getViewFor(widget).findViewById<TextView>(part).text.toString()
        assertEquals("Open finode", text(left, R.id.widget_figure))
        assertEquals("Open finode to fill this in.", text(coming, R.id.widget_empty))

        fun read() = runBlocking {
            WidgetFeed.refresh(phone, api, LocalDate.now().toString(), "INR", groupingFor("INR"))
            val told = shadowOf(phone).broadcastIntents.filter { it.action == AppWidgetManager.ACTION_APPWIDGET_UPDATE }.takeLast(2)
            assertEquals(setOf(LeftToSpendWidget::class.java.name, ComingUpWidget::class.java.name), told.map { it.component?.className }.toSet())
            shadowOf(Looper.getMainLooper()).idle()
            // Robolectric hands both to both, where a phone gives each its own.
            LeftToSpendWidget().onUpdate(phone, AppWidgetManager.getInstance(phone), intArrayOf(left))
            ComingUpWidget().onUpdate(phone, AppWidgetManager.getInstance(phone), intArrayOf(coming))
        }
        runBlocking { api.open { "INR" } }
        read()
        assertEquals("No budget yet", text(left, R.id.widget_none_title))
        household(spentAgo = 0) // the widget counts this month only
        read()
        assertEquals("Spent", text(left, R.id.widget_label))
        assertEquals("₹900", text(left, R.id.widget_figure))
        runBlocking {
            val food = api.envelopes().rows.first { it.name == "Food" }.envelopeId
            api.moveEnvelopeMoney(EnvelopeMoveBody(toEnvelopeId = food, amount = "1000"))
        }
        read()
        assertEquals("Left to spend", text(left, R.id.widget_label))
        assertEquals("Nothing due before ${WidgetFeed.load(phone)!!.month} ends.", text(coming, R.id.widget_empty))
        assertEquals("transactions", shadowOf(WidgetFeed.opening(phone, "transactions", 2)).savedIntent.getStringExtra("open"))
    }

    @Test
    fun `a widget says when the budget is over, and what is due`() {
        val widgets = shadowOf(AppWidgetManager.getInstance(phone))
        val left = widgets.createWidget(LeftToSpendWidget::class.java, R.layout.widget_left)
        val coming = widgets.createWidget(ComingUpWidget::class.java, R.layout.widget_coming)
        val due = List(4) { WidgetSnapshot.Coming("Tomorrow", "Bill ${it + 1}", "₹${it + 1}") }
        val over = WidgetFeed.snapshotOf(HomeView("2026-12", "1200", Glance(true, "-200", "1200", "1000", 120)), due, groupingFor("INR"), "INR")
        phone.getSharedPreferences("widgets", Context.MODE_PRIVATE).edit().putString("snapshot", Json.encodeToString(WidgetSnapshot.serializer(), over)).commit()
        LeftToSpendWidget().onUpdate(phone, AppWidgetManager.getInstance(phone), intArrayOf(left))
        ComingUpWidget().onUpdate(phone, AppWidgetManager.getInstance(phone), intArrayOf(coming))
        fun text(widget: Int, part: Int) = widgets.getViewFor(widget).findViewById<TextView>(part).text.toString()
        assertEquals("Over budget", text(left, R.id.widget_label))
        assertEquals("₹200", text(left, R.id.widget_figure))
        assertEquals(View.VISIBLE, widgets.getViewFor(left).findViewById<View>(R.id.widget_bar_over).visibility)
        assertEquals("4", text(coming, R.id.widget_count))
        assertEquals("Bill 3", text(coming, R.id.widget_row3_title))
    }
}
