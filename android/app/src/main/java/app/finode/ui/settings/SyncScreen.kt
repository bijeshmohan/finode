package app.finode.ui.settings

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.unit.dp
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.data.api.OldVersion
import app.finode.ui.components.Done
import app.finode.ui.components.EmptyAction
import app.finode.ui.components.EmptyPage
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Open
import app.finode.ui.components.Page
import app.finode.ui.components.SectionHeading
import app.finode.ui.components.rememberSaving

/** How things stand between this phone and the server, for the line under Settings' Sync row and on the Sync page. */
internal fun syncLine(signedIn: Boolean, own: Boolean, email: String?, waiting: Int, stuck: Int, online: Boolean, old: Boolean = false): String {
    if (!signedIn && own) return "Your books are only on this phone. Back them up, or turn on sync."
    if (!signedIn) return "Paused: sign in again to go on."
    val state = when {
        old -> "Update finode to go on syncing."
        stuck > 0 -> if (stuck == 1) "1 change needs you." else "$stuck changes need you."
        waiting > 0 -> if (waiting == 1) "1 change waits to sync." else "$waiting changes wait to sync."
        !online -> "Up to date when you were last online."
        else -> "Up to date."
    }
    return if (email == null) state else "$state Signed in as $email."
}

/** Sync: what it gives and how to turn it on; once on, who is signed in, Sync now, how they sign in (two-step sign-in,
 * signing out their other devices) and Turn off sync. An app too old for the server ([old]) says so in place of it all. */
@Composable
fun SyncScreen(
    api: Api,
    email: String?,
    signedIn: Boolean,
    waiting: Int,
    stuck: Int,
    online: Boolean,
    old: OldVersion?,
    modifier: Modifier,
    open: Open,
    onBack: () -> Unit,
    done: Done,
) {
    val t = LocalTokens.current
    val own by produceState<Boolean?>(null, signedIn) { value = api.ownBooks() }
    val saving = rememberSaving()
    var leaving by remember { mutableStateOf(false) }
    // Whether signing in asks for a code as well; not known with no network.
    val twoStep by produceState<Boolean?>(null, signedIn) {
        if (signedIn) value = try { api.twoStep() } catch (_: ApiError) { null }
    }
    // Apart from the rows about syncing: what goes wrong is said under these.
    val signing = rememberSaving()
    var signingOut by remember { mutableStateOf(false) }
    if (signingOut) {
        AlertDialog(
            onDismissRequest = { signingOut = false },
            title = { Text("Sign out other devices?") },
            text = {
                Text(
                    "You stay signed in here. Your other devices are signed out within the hour: a phone keeps its books, and " +
                        "stops syncing until you sign in again. An AI assistant that signed in has to be connected again.",
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    signingOut = false
                    signing.run {
                        api.signOutOthers()
                        done("Your other devices are signed out")
                    }
                }) { Text("Sign out other devices") }
            },
            dismissButton = { TextButton(onClick = { signingOut = false }) { Text("Cancel") } },
        )
    }
    if (leaving) {
        AlertDialog(
            onDismissRequest = { leaving = false },
            title = { Text("Turn off sync?") },
            text = {
                val left = if (stuck == 0) "" else if (stuck == 1) " The change that couldn’t be saved is dropped." else " The $stuck changes that couldn’t be saved are dropped."
                Text("Your books stay on this phone, and in your account as they are now. What you do on one no longer reaches the other.$left")
            },
            confirmButton = {
                TextButton(onClick = {
                    leaving = false
                    saving.run {
                        api.stopSync()
                        done("Sync is off")
                    }
                }) { Text("Turn off", color = t.danger) }
            },
            dismissButton = { TextButton(onClick = { leaving = false }) { Text("Cancel") } },
        )
    }
    Page(modifier, "Sync", onBack = onBack) {
        if (signedIn && old != null) {
            val links = LocalUriHandler.current
            Column(
                Modifier.fillMaxSize().verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.Center,
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                EmptyPage(
                    "download",
                    "Update finode to sync",
                    "This version is too old for finode’s server. Your books are here, and what you do meanwhile is sent once you have updated.",
                    old.update?.let { EmptyAction("Update") { links.openUri(it) } },
                )
            }
        } else if (signedIn) {
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
                Group {
                    if (email != null) SettingRow("Signed in as", email, first = true, last = false)
                    SettingRow("Sync now", if (saving.busy) "Syncing…" else "", first = email == null, last = true) {
                        saving.run {
                            if (!api.sendWaiting()) throw ApiError("Some changes still wait. finode tries again by itself.")
                            done("Synced")
                        }
                    }
                }
                GroupLine(saving.problem ?: syncLine(true, false, null, waiting, stuck, online), if (saving.problem == null) t.muted else t.danger)
                SectionHeading("Signing in", Modifier.padding(horizontal = 16.dp))
                Group {
                    SettingRow("Two-step sign-in", twoStep?.let { if (it) "On" else "Off" }.orEmpty(), first = true, last = false) { open("two-step") }
                    SettingRow("Sign out other devices", "", first = false, last = true) { signingOut = true }
                }
                signing.problem?.let { GroupLine(it, t.danger) }
                Group(Modifier.padding(top = 22.dp, bottom = 24.dp)) {
                    SettingRow("Turn off sync", "", first = true, last = true, color = t.danger) { leaving = true }
                }
            }
        } else if (own != null) {
            Column(
                Modifier.fillMaxSize().verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.Center,
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                if (own == true) {
                    EmptyPage(
                        "sync",
                        "Sync your books",
                        "Use finode on your other phones and on the web, always with the same books. They are then kept on finode’s server too.",
                        EmptyAction("Create an account") { open("sign-in/up") },
                        other = EmptyAction("Sign in") { open("sign-in") },
                    )
                } else {
                    EmptyPage(
                        "sync",
                        "Sync is paused",
                        "You were signed out. Your books are here, and what you do meanwhile is sent once you sign in again.",
                        EmptyAction("Sign in") { open("sign-in") },
                        other = EmptyAction("Turn off sync") { leaving = true },
                    )
                }
                saving.problem?.let { Box(Modifier.padding(16.dp)) { Text(it, color = t.danger) } }
            }
        }
    }
}
