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
import androidx.compose.ui.unit.dp
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.ui.components.Done
import app.finode.ui.components.EmptyAction
import app.finode.ui.components.EmptyPage
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Open
import app.finode.ui.components.Page
import app.finode.ui.components.rememberSaving

/** How things stand between this phone and the server, for the line under Settings' Sync row and on the Sync page. */
internal fun syncLine(signedIn: Boolean, own: Boolean, email: String?, waiting: Int, stuck: Int, online: Boolean): String {
    if (!signedIn && own) return "Your books are only on this phone. Back them up, or turn on sync."
    if (!signedIn) return "Paused: sign in again to go on."
    val state = when {
        stuck > 0 -> if (stuck == 1) "1 change needs you." else "$stuck changes need you."
        waiting > 0 -> if (waiting == 1) "1 change waits to sync." else "$waiting changes wait to sync."
        !online -> "Up to date when you were last online."
        else -> "Up to date."
    }
    return if (email == null) state else "$state Signed in as $email."
}

/** Sync: what it gives and how to turn it on; once on, who is signed in, Sync now and Turn off sync. */
@Composable
fun SyncScreen(
    api: Api,
    email: String?,
    signedIn: Boolean,
    waiting: Int,
    stuck: Int,
    online: Boolean,
    modifier: Modifier,
    open: Open,
    onBack: () -> Unit,
    done: Done,
) {
    val t = LocalTokens.current
    val own by produceState<Boolean?>(null, signedIn) { value = api.ownBooks() }
    val saving = rememberSaving()
    var leaving by remember { mutableStateOf(false) }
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
        if (signedIn) {
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
                Group {
                    if (email != null) SettingRow("Signed in as", email, first = true, last = false)
                    SettingRow("Sync now", if (saving.busy) "Syncing…" else "", first = email == null, last = false) {
                        saving.run {
                            if (!api.sendWaiting()) throw ApiError("Some changes still wait. finode tries again by itself.")
                            done("Synced")
                        }
                    }
                    SettingRow("Turn off sync", "", first = false, last = true) { leaving = true }
                }
                GroupLine(saving.problem ?: syncLine(true, false, null, waiting, stuck, online), if (saving.problem == null) t.muted else t.danger)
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
