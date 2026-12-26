package app.finode.ui.app

import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.platform.LocalContext
import app.finode.crash.CrashReports
import app.finode.data.api.Api

/** After the first crash, over the tabs: whether to send a report when this happens, asked once. Once allowed, what waits
 * is sent as soon as there is a network. */
@Composable
internal fun CrashQuestion(api: Api, online: Boolean) {
    val context = LocalContext.current
    val crashes by CrashReports.state.collectAsState()
    LaunchedEffect(online, crashes) {
        if (online) CrashReports.send(context) { api.crashed(it) }
    }
    if (!crashes.asks) return
    AlertDialog(
        // Only an answer closes it: a tap beside it is not one.
        onDismissRequest = {},
        title = { Text("finode closed by itself") },
        text = {
            Text("Send a report when this happens? It says which part of the code failed, never what you entered, or who you are. You can change this in Settings.")
        },
        confirmButton = { TextButton(onClick = { CrashReports.choose(context, true) }) { Text("Send") } },
        dismissButton = { TextButton(onClick = { CrashReports.choose(context, false) }) { Text("Don’t send") } },
    )
}
