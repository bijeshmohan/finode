package app.finode.ui.settings

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Environment
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.junit4.StateRestorationTester
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleRegistry
import app.finode.data.api.NewAccount
import app.finode.data.api.Site
import app.finode.data.books.Server
import app.finode.ui.app.Journey
import app.finode.ui.components.FinodeTheme
import java.io.ByteArrayInputStream
import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config

/** Sync, from making an account to turning it off: signing in and up, two-step sign-in, and which books are kept. */
class SyncJourneyTest : Journey() {
    private val household get() = Server(Json.parseToJsonElement(File(System.getProperty("finode.worked")!!, "household.json").readText()).jsonObject)

    @Before
    fun server() {
        site.gone = false
        site.answers["GET /api/auth/options"] = 200 to """{"signup_enabled": true, "signup_open": true, "reset_enabled": true, "test_notice": false}"""
    }

    private fun sync() {
        start()
        tap("Menu")
        tap("Settings")
        tap("Sync")
    }

    private fun credentials() {
        type("Email", "asha@example.com")
        type("Password", "long enough")
    }

    private fun signedIn() {
        site.books = household
        sync()
        tap("Sign in")
        credentials()
        tap("Sign in")
        said("Sync is on")
        tap("Menu")
        tap("Settings")
        shows("Signed in as asha@example.com", part = true)
        tap("Sync")
    }

    @Test
    fun `signing in brings the account's books, and turning sync off leaves them here`() {
        site.answers["GET /api/auth/two-step"] = 200 to """{"on": false}"""
        signedIn()
        assertTrue(read { accounts() }.toString().contains("HDFC"))
        shows("Off")
        tap("Sync now")
        said("Synced")
        tap("Sign out other devices")
        tap("Cancel")
        tap("Sign out other devices")
        tap("Sign out other devices")
        said("Your other devices are signed out")
        site.answers["POST /api/auth/sign-out-others"] = 500 to "{}"
        tap("Sign out other devices")
        tap("Sign out other devices")
        shows("finode is having trouble. Please try again.")
        site.gone = true
        tap("Sync now")
        shows("Can't reach finode", part = true)
        site.gone = false
        tap("Turn off sync")
        tap("Cancel")
        tap("Turn off sync")
        tap("Turn off")
        said("Sync is off")
        assertFalse(api.signedIn.value)
        shows("Sync your books")
        assertTrue(read { accounts() }.toString().contains("HDFC"))
    }

    @Test
    fun `two-step sign-in is turned on and off`() {
        val key = """{"factor_id": "f", "secret": "ABCDEFGH", "uri": "otpauth://totp/finode"}"""
        signedIn()
        tap("Two-step sign-in")
        shows("Not found", part = true)
        site.answers["GET /api/auth/two-step"] = 200 to """{"on": false}"""
        site.answers["POST /api/auth/two-step/start"] = 200 to key
        tap("Try again")
        shows("ABCD EFGH", part = true)
        tap("Add to your authenticator app")
        assertEquals("otpauth://totp/finode", handedOver().data.toString())
        tap("Copy the key", part = true)
        shows("Copied", part = true)
        site.answers["POST /api/auth/two-step/on"] = 400 to """{"detail": {"message": "Start again.", "code": "start-again"}}"""
        type("The code it shows", "111111")
        tap("Turn on")
        shows("Start again.")
        site.answers["POST /api/auth/two-step/on"] = 200 to """{"on": true, "session": ${Site.pair(access = "new")}}"""
        type("The code it shows", "123456")
        tap("Turn on")
        said("Two-step sign-in is on")
        assertTrue(signIn.pair!!.accessToken.startsWith("new"))
        site.answers["GET /api/auth/two-step"] = 200 to """{"on": true}"""
        tap("Two-step sign-in", part = true)
        shows("It is on", part = true)
        type("The code it shows", "123456")
        site.answers["POST /api/auth/two-step/off"] = 200 to """{"on": true}"""
        tap("Turn off")
        shows("It could not be turned off just now. Try again in a moment.")
        type("The code it shows", "123456")
        site.answers["POST /api/auth/two-step/off"] = 200 to """{"on": false}"""
        tap("Turn off")
        said("Two-step sign-in is off")
    }

    /** Android may close finode while the person is in their authenticator app: another key would not fit it. */
    @Test
    fun `the key stays the same when Android closed the app meanwhile`() {
        read { signIn("asha@example.com", "long enough") }
        site.answers["GET /api/auth/two-step"] = 200 to """{"on": false}"""
        site.answers["POST /api/auth/two-step/start"] = 200 to """{"factor_id": "f", "secret": "ABCDEFGH", "uri": "otpauth://totp/finode"}"""
        val phone = StateRestorationTester(compose)
        phone.setContent { FinodeTheme { TwoStepScreen(api, Modifier, {}, {}) } }
        shows("ABCD EFGH", part = true)
        site.answers["POST /api/auth/two-step/start"] = 200 to """{"factor_id": "g", "secret": "ZZZZZZZZ", "uri": "otpauth://totp/other"}"""
        phone.emulateSavedInstanceStateRestore()
        shows("ABCD EFGH", part = true)
        assertEquals(1, site.asked.count { it.first == "POST /api/auth/two-step/start" })
    }

    @Test
    fun `signing in with two-step asks for the code, and says what to do without one`() {
        site.books = household
        site.answers["POST /api/auth/token"] = 403 to """{"detail": {"message": "Enter the code.", "code": "code-needed", "pending": "half"}}"""
        site.answers["POST /api/auth/token/code"] = 400 to """{"detail": {"message": "That code is wrong.", "code": "code-wrong"}}"""
        sync()
        tap("Sign in")
        credentials()
        tap("Sign in")
        shows("Enter your code")
        back()
        shows("Forgotten your password?")
        tap("Sign in")
        tap("I can’t get a code")
        shows("Without the app", part = true)
        type("Code", "000000")
        tap("Sign in")
        shows("That code is wrong.")
        site.answers["POST /api/auth/token/code"] = 400 to """{"detail": {"message": "That took too long.", "code": "session-ended"}}"""
        type("Code", "000000")
        tap("Sign in")
        shows("That took too long.")
        tap("Sign in")
        site.answers -= "POST /api/auth/token/code"
        type("Code", "123456")
        tap("Sign in")
        said("Sync is on")
    }

    @Test
    fun `a wrong password is said, and the pages on the web are a tap away`() {
        site.answers["POST /api/auth/token"] = 401 to """{"detail": "Wrong email or password."}"""
        sync()
        tap("Sign in")
        credentials()
        tap("Sign in")
        shows("Wrong email or password.")
        for ((words, page) in listOf("Forgotten your password?" to "/forgot", "Privacy policy" to "/privacy", "Help" to "/help")) {
            tap(words)
            assertTrue(handedOver().data.toString().endsWith(page))
        }
        site.answers["POST /api/auth/token"] = 403 to """{"detail": {"message": "Confirm it.", "code": "email-not-confirmed"}}"""
        tap("Sign in")
        shows("Enter the code we emailed to asha@example.com.")
        back()
        tap("Create an account")
        shows("Confirm password")
        tap("I already have an account")
        gone("Confirm password")
    }

    @Test
    fun `an invited person reads the notice, and signs in next when that is what is left`() {
        site.answers["GET /api/auth/options"] = 200 to """{"signup_enabled": true, "test_notice": true}"""
        site.answers["POST /api/auth/token/sign-up"] = 200 to """{"signed_in": false}"""
        sync()
        tap("Create an account")
        shows("You need an invite code.")
        type("Email", "asha@example.com")
        type("Password (", "long enough")
        type("Confirm password", "long enough")
        type("Invite code", "FRIEND")
        tap("Create account")
        shows("Please read the notice and tick the box to continue.")
        toggle()
        tap("Create account")
        shows("Your account is ready. Sign in to continue.")
        assertTrue(site.sent("POST /api/auth/token/sign-up").contains("FRIEND"))
        tap("Create an account")
        site.answers["POST /api/auth/token/sign-up"] = 200 to """{"signed_in": true, "session": ${Site.pair()}}"""
        tap("Create account")
        said("Sync is on")
    }

    @Test
    fun `when both have books the person picks, and the others are kept in Downloads`() {
        books { newAccount(NewAccount("Purse", "assets.cash", balance = "5")) }
        site.books = household
        sync()
        tap("Sign in")
        credentials()
        tap("Sign in")
        shows("Your account already has books")
        shows("This phone has 1 account and 1 transaction.", part = true)
        tap("Cancel")
        assertNull(signIn.pair)
        tap("Sign in")
        tap("Use my account’s")
        said("Sync is on. The other books are in Downloads.")
        assertFalse(read { accounts() }.toString().contains("Purse"))
    }

    private fun bothHaveBooks() {
        books { newAccount(NewAccount("Purse", "assets.cash", balance = "5")) }
        site.books = household
        sync()
        tap("Sign in")
        credentials()
        tap("Sign in")
        tap("Use my account’s")
    }

    @Test
    @Config(sdk = [28])
    fun `before Android 10 the other books go to finode's own folder`() {
        bothHaveBooks()
        said("Sync is on. The other books are in Downloads.")
        val kept = RuntimeEnvironment.getApplication().getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS)!!.listFiles()!!.single()
        assertTrue(kept.readText().contains("Purse"))
    }

    @Test
    @Config(sdk = [28])
    fun `where they can't be kept nothing is changed`() {
        // A file stands where the folder should be.
        File(RuntimeEnvironment.getApplication().getExternalFilesDir(null), Environment.DIRECTORY_DOWNLOADS).writeText("")
        bothHaveBooks()
        shows("finode couldn’t save the backup on this phone, so nothing was changed.", part = true)
        assertNull(signIn.pair)
        assertTrue(read { accounts() }.toString().contains("Purse"))
    }

    @Test
    fun `a sign-in that ran out pauses sync, and signing in again goes on`() {
        signedIn()
        site.answers["GET /api/sync"] = 401 to "{}"
        site.answers["GET /api/auth/two-step"] = 401 to "{}"
        site.answers["POST /api/auth/token/refresh"] = 401 to "{}"
        tap("Sync now")
        shows("Sync is paused")
        tap("Turn off sync")
        tap("Cancel")
        tap("Sign in")
        site.answers -= "GET /api/sync"
        credentials()
        tap("Sign in")
        said("Sync is on")
        assertTrue(api.signedIn.value)
    }

    @Test
    fun `an app too old for the server says so, and works on`() {
        signedIn()
        site.answers["GET /api/sync"] = 426 to """{"detail": {"message": "Update finode.", "code": "app-too-old", "update_url": "https://example.com/finode"}}"""
        site.answers["POST /api/sync"] = site.answers.getValue("GET /api/sync")
        tap("Sync now")
        shows("Update finode to sync")
        tap("Update")
        assertEquals("https://example.com/finode", handedOver().data.toString())
        tap("Accounts")
        shows("Update finode to go on syncing")
        tap("Update")
        assertEquals("https://example.com/finode", handedOver().data.toString())
    }

    @Test
    fun `a new account takes the phone's books, once the emailed code is given`() {
        books { newAccount(NewAccount("HDFC", "assets.cash", balance = "500")) }
        sync()
        tap("Create an account")
        type("Email", "asha")
        type("Password (", "short")
        type("Confirm password", "short")
        tap("Create account")
        shows("Enter a valid email address.")
        type("Email", "asha@example.com")
        tap("Create account")
        shows("Use at least 8 characters for the password.")
        type("Password (", "long enough")
        tap("Create account")
        shows("The passwords do not match.")
        type("Confirm password", "long enough")
        site.answers["POST /api/auth/token/sign-up"] = 200 to """{"signed_in": false, "check_email": true}"""
        tap("Create account")
        shows("Enter the code we emailed to asha@example.com.")
        site.answers["POST /api/auth/token/sign-up/code"] = 429 to """{"detail": "Wait a minute."}"""
        tap("Send a new code")
        shows("Wait a minute.")
        site.answers["POST /api/auth/token/sign-up/code"] = 200 to "{}"
        tap("Send a new code")
        shows("A new code is on its way.")
        type("Code", "123456")
        tap("Confirm")
        said("Sync is on")
        assertTrue("the account has the phone's books", site.books.all("accounts").toString().contains("HDFC"))
        assertTrue(read { accounts() }.toString().contains("HDFC"))
    }

    /** What the phone's own file picker gives back. */
    private fun pick(name: String) {
        val app = RuntimeEnvironment.getApplication()
        val uri = Uri.parse("content://files/$name")
        shadowOf(app.contentResolver).registerInputStreamSupplier(uri) { ByteArrayInputStream("date,payee".encodeToByteArray()) }
        val phone = shadowOf(screenOfPhone())
        val asked = phone.nextStartedActivityForResult
        compose.runOnUiThread { phone.receiveResult(asked.intent, Activity.RESULT_OK, Intent().setData(uri)) }
        compose.waitForIdle()
    }

    @Test
    fun `with sync on a file is imported by the server, once it was looked at`() {
        signedIn()
        back()
        tap("Import")
        site.answers["POST /api/import"] = 500 to "{}"
        pick("bank.csv")
        shows("finode is having trouble. Please try again.")
        site.answers["POST /api/import"] = 200 to """{"errors": ["Row 2 has no date."]}"""
        tap("Import")
        pick("bank.csv")
        shows("This file can't be imported:")
        tap("Close sheet")
        site.answers["POST /api/import"] =
            200 to """{"transactions": 3, "date_from": "2026-09-01", "date_to": "2026-09-09", "new_accounts": ["Axis"], "new_categories": ["Fun"], "warnings": ["One row was left out."]}"""
        tap("Import")
        pick("bank.csv")
        for (line in listOf("3 entries, 2026-09-01 to 2026-09-09", "New accounts: Axis", "New categories: Fun", "One row was left out.")) shows(line)
        site.answers["POST /api/import?dry_run=false"] = 200 to """{"errors": ["The books changed meanwhile."]}"""
        tap("Import")
        shows("The books changed meanwhile.")
        site.answers["POST /api/import?dry_run=false"] = 200 to """{"transactions": 3}"""
        tap("Import")
        said("Imported 3 entries")
    }

    @Test
    fun `the account is deleted on the web, and then nothing of it stays here`() {
        signedIn()
        back()
        tap("AI assistants")
        assertTrue(handedOver().data.toString().endsWith("/profile/assistants"))
        tap("Delete your account")
        assertTrue(handedOver().data.toString().endsWith("/profile/data#delete-account"))
        site.answers["POST /api/auth/token/refresh"] = 401 to "{}"
        val lifecycle = screenOfPhone().lifecycle as LifecycleRegistry
        for (event in listOf(Lifecycle.Event.ON_PAUSE, Lifecycle.Event.ON_RESUME)) compose.runOnUiThread { lifecycle.handleLifecycleEvent(event) }
        compose.waitUntil(5_000) { !api.signedIn.value }
        shows("Your books are only on this phone.", part = true)
    }

    @Test
    fun `with no authenticator app the key is there to copy`() {
        site.answers["GET /api/auth/two-step"] = 200 to """{"on": false}"""
        site.answers["POST /api/auth/two-step/start"] = 200 to """{"factor_id": "f", "secret": "ABCDEFGH", "uri": "otpauth://totp/finode"}"""
        signedIn()
        tap("Two-step sign-in")
        shows("ABCD EFGH", part = true)
        shadowOf(RuntimeEnvironment.getApplication()).checkActivities(true)
        tap("Add to your authenticator app")
        shows("There is no authenticator app on this phone yet.", part = true)
    }
}
