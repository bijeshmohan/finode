package app.finode.ui.settings

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.OpenableColumns
import app.finode.data.api.NewAccount
import app.finode.data.api.Site
import app.finode.data.books.Server
import app.finode.remind.BillReminders
import app.finode.ui.app.Journey
import java.io.ByteArrayInputStream
import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.fakes.RoboCursor

/** Settings, one after another, on a phone with books of its own. */
class SettingsJourneyTest : Journey() {
    private fun settings() {
        start()
        tap("Menu")
        tap("Settings")
        shows("Preferences")
    }

    /** What the phone's own file picker gives back. */
    private fun pick(name: String, text: String?) {
        val app = RuntimeEnvironment.getApplication()
        val uri = Uri.parse("content://files/$name")
        if (text != null) shadowOf(app.contentResolver).registerInputStreamSupplier(uri) { ByteArrayInputStream(text.encodeToByteArray()) }
        val phone = shadowOf(screenOfPhone())
        val asked = phone.nextStartedActivityForResult
        assertEquals(Intent.ACTION_OPEN_DOCUMENT, asked.intent.action)
        compose.runOnUiThread { phone.receiveResult(asked.intent, if (name.isEmpty()) Activity.RESULT_CANCELED else Activity.RESULT_OK, Intent().setData(uri)) }
        compose.waitForIdle()
    }

    /** What the phone calls the file that is picked next. */
    private fun named(name: String) = shadowOf(RuntimeEnvironment.getApplication().contentResolver).setCursor(
        RoboCursor().apply {
            setColumnNames(listOf(OpenableColumns.DISPLAY_NAME))
            setResults(arrayOf(arrayOf<Any>(name)))
        },
    )

    @Test
    fun `the name, the currency, the look and the order of the types`() {
        household()
        settings()
        tap("Name")
        type("First name", "Asha")
        type("Last name", "Rao")
        tap("Save")
        said("Name saved")
        shows("Asha Rao")
        tap("Currency")
        tap("KWD", part = true)
        said("Currency changed")
        shows("KWD", part = true)
        tap("Currency")
        tap("KWD", part = true)
        tap("Close sheet")
        for (look in listOf("Dark", "Light", "Automatic (as the phone)")) {
            tap("Appearance")
            tap(look)
        }
        tap("Order of account types")
        tap("↓")
        assertEquals("Cash", TYPE_LABELS[read { profile() }.accountTypeOrder.first()])
        tap("Close sheet")
        assertEquals("KWD", read { profile() }.currency)
    }

    @Test
    fun `books are backed up, exported, and put back`() {
        household { spend("Taj", "900") }
        val file = read { backup() }.second.decodeToString()
        settings()
        shows("Not yet")
        tap("Back up")
        shows("Last on", part = true)
        assertEquals("application/json", handedOver().type)
        tap("Export")
        tap("Spreadsheet")
        compose.waitUntil(5_000) { shadowOf(screenOfPhone()).peekNextStartedActivity() != null }
        assertEquals("text/csv", handedOver().type)
        tap("Export")
        tap("Ledger file")
        compose.waitUntil(5_000) { shadowOf(screenOfPhone()).peekNextStartedActivity() != null }
        assertEquals("text/plain", handedOver().type)

        tap("Restore a backup")
        pick("books.json", file)
        shows("There is something in your books already", part = true)
    }

    @Test
    fun `a backup opens in empty books`() {
        val example = Server(Json.parseToJsonElement(File(System.getProperty("finode.worked")!!, "household.json").readText()).jsonObject)
        books()
        settings()
        tap("Restore a backup")
        pick("", null)
        tap("Restore a backup")
        pick("not-a-backup.json", "{}")
        shows("This file can't be restored:")
        tap("Close sheet")
        tap("Restore a backup")
        named("My books.json")
        pick("books.json", Site.file(example))
        shows("My books.json", part = true)
        shows(" accounts, ", " entries, ")
        tap("Restore")
        shows("Restored ", part = true)
        assertTrue(read { accounts() }.toString().contains("HDFC"))
    }

    @Test
    fun `an import needs sync, and help is on the web`() {
        books { newAccount(NewAccount("HDFC", "assets.cash")) }
        settings()
        tap("Import")
        shows("Sync your books")
        tap("Back")
        tap("Help")
        assertTrue(handedOver().data.toString().endsWith("/help"))
        tap("Privacy policy")
        assertTrue(handedOver().data.toString().endsWith("/privacy"))
    }

    private fun remindersOn(answer: Int): Boolean {
        books()
        settings()
        tap("Card bill reminders", part = true)
        val phone = screenOfPhone()
        val asked = shadowOf(phone).lastRequestedPermission
        assertEquals(Manifest.permission.POST_NOTIFICATIONS, asked.requestedPermissions.single())
        compose.runOnUiThread { phone.onRequestPermissionsResult(asked.requestCode, asked.requestedPermissions, intArrayOf(answer)) }
        compose.waitForIdle()
        return BillReminders.enabled(phone)
    }

    @Test
    fun `reminders are on once the phone may show them, and off again with a tap`() {
        assertTrue(remindersOn(PackageManager.PERMISSION_GRANTED))
        tap("Card bill reminders", part = true)
        assertFalse(BillReminders.enabled(screenOfPhone()))
    }

    @Test
    fun `reminders stay off when the phone may not show them`() = assertFalse(remindersOn(PackageManager.PERMISSION_DENIED))

    @Test
    fun `reminders and crash reports are turned on and off`() {
        books()
        settings()
        tap("Card bill reminders", part = true)
        tap("Card bill reminders", part = true)
        tap("Send crash reports", part = true)
        tap("Send crash reports", part = true)
        shows("Send crash reports", part = true)
    }
}
