package app.finode.ui.settings

import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.PersistableBundle
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.data.api.TwoStepSetup
import app.finode.ui.components.CODE_LENGTH
import app.finode.ui.components.CodeField
import app.finode.ui.components.LoadError
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Page
import app.finode.ui.components.SectionHeading
import app.finode.ui.components.rememberSaving

/** Two-step sign-in: the key goes into an authenticator app (opened with it, or by copying it), and the first code from it
 * turns it on. Once on, a code turns it off. [saved] goes back and says so. */
@Composable
fun TwoStepScreen(api: Api, modifier: Modifier, onBack: () -> Unit, saved: (String) -> Unit) {
    val t = LocalTokens.current
    val context = LocalContext.current
    // Saved, as Android may close finode while the person is in their authenticator app: another key would not fit it.
    var on by rememberSaveable { mutableStateOf<Boolean?>(null) }
    var key by rememberSaveable(stateSaver = KEY_SAVER) { mutableStateOf(null) }
    var failed by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    var code by remember { mutableStateOf("") }
    var copied by remember { mutableStateOf(false) }
    val saving = rememberSaving()

    LaunchedEffect(attempt) {
        if (on != null) return@LaunchedEffect
        failed = null
        try {
            val now = api.twoStep()
            if (!now) key = api.startTwoStep()
            on = now
        } catch (e: ApiError) {
            failed = e.message
        }
    }

    fun turn(isOn: Boolean) = saving.run {
        try {
            if (api.turnTwoStep(if (isOn) null else key?.factorId, code) == isOn) {
                throw ApiError("It could not be turned off just now. Try again in a moment.")
            }
            saved(if (isOn) "Two-step sign-in is off" else "Two-step sign-in is on")
        } catch (e: ApiError) {
            if (!e.offline) code = "" // it is good for once only
            // The key was left too long: a new one, which the authenticator app has to be given again.
            if (e.code == "start-again") {
                key = try { api.startTwoStep() } catch (_: ApiError) { key }
                copied = false
            }
            throw e
        }
    }

    Page(modifier, "Two-step sign-in", onBack = onBack) {
        val isOn = on
        if (isOn == null) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                failed?.let { LoadError(it) { attempt++ } } ?: CircularProgressIndicator()
            }
            return@Page
        }
        Column(Modifier.fillMaxSize().imePadding().verticalScroll(rememberScrollState()).padding(bottom = 24.dp)) {
            GroupLine(
                if (isOn) "It is on: signing in asks for a code from your authenticator app. To turn it off, type the code."
                else "After your password, finode asks for a code only your authenticator app shows.",
            )
            if (!isOn) key?.let { setup ->
                Group {
                    SettingRow("Add to your authenticator app", "", first = true, last = false) {
                        try {
                            context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(setup.uri)))
                        } catch (_: ActivityNotFoundException) {
                            saving.problem = "There is no authenticator app on this phone yet. Install one, or copy the key into the one you use."
                        }
                    }
                    SettingRow("Copy the key", if (copied) "Copied" else "", first = false, last = true, line = setup.secret.chunked(4).joinToString(" ")) {
                        copyKey(context, setup.secret)
                        copied = true
                    }
                }
                SectionHeading("The code it shows", Modifier.padding(horizontal = 16.dp))
            }
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                CodeField("The code it shows", code, { code = it })
                saving.problem?.let { Text(it, color = t.danger) }
                Button(
                    onClick = { turn(isOn) },
                    enabled = !saving.busy && code.length == CODE_LENGTH,
                    modifier = Modifier.fillMaxWidth().height(56.dp),
                ) { Text(if (isOn) "Turn off" else "Turn on", style = MaterialTheme.typography.bodyLarge) }
                if (!isOn) {
                    Text(
                        "Your other devices are asked to sign in again. Keep the app when you change phones: without it, only " +
                            "the person who runs this finode can let you back in.",
                        color = t.muted,
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
            }
        }
    }
}

private val KEY_SAVER = listSaver<TwoStepSetup?, String>(
    save = { key -> key?.let { listOf(it.factorId, it.secret, it.uri) }.orEmpty() },
    restore = { (factorId, secret, uri) -> TwoStepSetup(factorId, secret, uri) },
)

/** Marked as a secret, so that Android does not show it as it is copied. */
private fun copyKey(context: Context, secret: String) {
    val clip = ClipData.newPlainText("finode", secret)
    // ClipDescription.EXTRA_IS_SENSITIVE, by the name that Android before 13 takes too.
    clip.description.extras = PersistableBundle().apply { putBoolean("android.content.extra.IS_SENSITIVE", true) }
    context.getSystemService(ClipboardManager::class.java).setPrimaryClip(clip)
}
