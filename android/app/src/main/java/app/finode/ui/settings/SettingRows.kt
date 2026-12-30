package app.finode.ui.settings

import android.Manifest
import android.os.Build
import androidx.activity.compose.LocalActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.toggleableState
import androidx.compose.ui.state.ToggleableState
import androidx.compose.ui.unit.dp
import app.finode.crash.CrashReports
import app.finode.lock.AppLock
import app.finode.remind.BillReminders
import app.finode.ui.components.ListCell
import app.finode.ui.components.ListPiece
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Piece
import kotlinx.coroutines.launch

/** A row of Settings: what it is, what it is set to, and a [line] under it where that needs saying. */
@Composable
fun SettingRow(label: String, value: String, first: Boolean, last: Boolean, line: String? = null, color: Color = Color.Unspecified, onClick: (() -> Unit)? = null) {
    val index = if (first) 0 else 1
    Piece(index, if (last) index + 1 else index + 2) {
        ListCell(
            onClick = onClick,
            supporting = line?.let { { Text(it) } },
            trailing = if (value.isEmpty()) null else ({ Text(value, color = LocalTokens.current.muted, style = MaterialTheme.typography.bodyMedium) }),
        ) { Text(label, color = color) }
    }
}

/** A setting that is on or off: the whole row turns its switch. */
@Composable
private fun SwitchRow(label: String, line: String, on: Boolean, modifier: Modifier = Modifier, onChange: (Boolean) -> Unit) {
    ListPiece(0, 1, modifier) {
        ListCell(
            onClick = { onChange(!on) },
            modifier = Modifier.semantics {
                role = Role.Switch
                toggleableState = ToggleableState(on)
            },
            supporting = { Text(line) },
            trailing = { Switch(checked = on, onCheckedChange = null) },
        ) { Text(label) }
    }
}

/** The app lock's switch: shown only where the phone has a fingerprint, face or screen lock to ask for. */
@Composable
internal fun LockSetting() {
    val context = LocalContext.current
    val activity = LocalActivity.current
    if (!AppLock.available(context)) return
    var on by remember { mutableStateOf(AppLock.enabled(context)) }
    SwitchRow("Lock finode", "Ask for your fingerprint, face or screen lock when finode opens", on, Modifier.padding(vertical = 12.dp)) {
        on = it
        AppLock.setEnabled(context, it)
        activity?.let(AppLock::hideFromRecents)
    }
}

/** Card-bill reminders: a notification each morning for a card bill due within two days or overdue. Turning it on asks
 * the phone for leave to notify (Android 13 and later). */
@Composable
internal fun BillReminderSetting() {
    val context = LocalContext.current
    var on by remember { mutableStateOf(BillReminders.enabled(context) && BillReminders.allowed(context)) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        on = granted
        BillReminders.setEnabled(context, granted)
    }
    SwitchRow("Card bill reminders", "A morning reminder when a card bill is due within two days or overdue", on) { wanted ->
        if (wanted && !BillReminders.allowed(context) && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            ask.launch(Manifest.permission.POST_NOTIFICATIONS)
        } else {
            on = wanted
            BillReminders.setEnabled(context, wanted)
        }
    }
}

/** Crash reports: off until the person turns it on, here or when finode asks after its first crash. */
@Composable
internal fun CrashReportSetting() {
    val context = LocalContext.current
    val crashes by CrashReports.state.collectAsState()
    SwitchRow(
        "Send crash reports",
        "Which part of the code failed, the app’s version and the phone’s model. Never what you entered, or who you are",
        crashes.on,
        Modifier.padding(top = 12.dp),
    ) { CrashReports.choose(context, it) }
}
