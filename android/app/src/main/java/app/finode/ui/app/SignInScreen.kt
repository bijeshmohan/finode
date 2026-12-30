package app.finode.ui.app

import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.data.api.AuthOptions
import app.finode.data.api.SignUpBody
import app.finode.data.api.SignUpOutcome
import app.finode.data.api.TwoBooks
import app.finode.data.books.BooksSize
import app.finode.ui.components.CODE_LENGTH
import app.finode.ui.components.CodeField
import app.finode.ui.components.Done
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Page
import app.finode.ui.components.rememberSaving
import java.io.File
import java.io.IOException
import java.text.NumberFormat
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private const val MIN_PASSWORD = 8
private const val SYNC_ON = "Sync is on"

/** Turns sync on: sign in, or (where this server allows it) sign up, with an invite code or with a code emailed to the
 * person. The server checks everything again. When the phone and the account both have books, the person picks. */
@Composable
fun SignInScreen(api: Api, new: Boolean, modifier: Modifier, onBack: () -> Unit, done: Done) {
    val t = LocalTokens.current
    var options by remember { mutableStateOf(AuthOptions()) }
    var signingUp by rememberSaveable { mutableStateOf(new) }
    var email by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var confirm by remember { mutableStateOf("") }
    var invite by rememberSaveable { mutableStateOf("") }
    var accept by rememberSaveable { mutableStateOf(false) }
    // A code was emailed, and is asked for before anything else. Not saved, since the password it goes with is not.
    var confirming by remember { mutableStateOf(false) }
    // The password was right, and the person's authenticator app is asked for a code (two-step sign-in).
    var secondStep by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var note by remember { mutableStateOf<String?>(null) }
    var both by remember { mutableStateOf<TwoBooks?>(null) }
    val scope = rememberCoroutineScope()

    LaunchedEffect(Unit) {
        options = try {
            api.options()
        } catch (_: ApiError) {
            AuthOptions()
        }
    }

    fun problem(): String? = when {
        !signingUp -> null
        !email.contains('@') -> "Enter a valid email address."
        password.length < MIN_PASSWORD -> "Use at least $MIN_PASSWORD characters for the password."
        password != confirm -> "The passwords do not match."
        options.testNotice && !accept -> "Please read the notice and tick the box to continue."
        else -> null
    }

    fun submit() {
        if (busy) return
        problem()?.let {
            error = it
            return
        }
        busy = true
        error = null
        note = null
        scope.launch {
            try {
                if (signingUp) {
                    when (api.signUp(SignUpBody(email, password, confirm, invite.trim(), accept))) {
                        SignUpOutcome.SignedIn -> done(SYNC_ON)
                        SignUpOutcome.CodeEmailed -> confirming = true
                        SignUpOutcome.SignInNext -> {
                            signingUp = false
                            note = "Your account is ready. Sign in to continue."
                        }
                    }
                } else {
                    both = api.signIn(email, password)
                    if (both == null) done(SYNC_ON)
                }
            } catch (e: ApiError) {
                // Signed up, but the emailed code was never entered.
                when (e.code) {
                    "email-not-confirmed" -> confirming = true
                    "code-needed" -> secondStep = true
                    else -> error = e.message
                }
            } finally {
                busy = false
            }
        }
    }

    both?.let { TwoBooksDialog(api, it, { both = null }, done) }
    Page(modifier, if (secondStep) "Enter your code" else if (signingUp) "Create an account" else "Sign in", onBack = onBack) {
        Column(
            Modifier.fillMaxSize().imePadding().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            if (secondStep) {
                SecondStep(
                    api,
                    onSignedIn = { found -> if (found == null) done(SYNC_ON) else both = found },
                    onBack = { why ->
                        secondStep = false
                        error = why
                    },
                )
                return@Column
            }
            if (confirming) {
                ConfirmEmail(api, email.trim(), password, { done(SYNC_ON) }) { confirming = false }
                return@Column
            }
            if (signingUp && !options.signupOpen) Text("You need an invite code.", color = t.muted)
            OutlinedTextField(
                value = email,
                onValueChange = { email = it },
                label = { Text("Email") },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email, imeAction = ImeAction.Next),
                modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
                value = password,
                onValueChange = { password = it },
                label = { Text(if (signingUp) "Password ($MIN_PASSWORD characters or more)" else "Password") },
                singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = if (signingUp) ImeAction.Next else ImeAction.Done),
                modifier = Modifier.fillMaxWidth(),
            )
            if (signingUp) {
                OutlinedTextField(
                    value = confirm,
                    onValueChange = { confirm = it },
                    label = { Text("Confirm password") },
                    singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(
                        keyboardType = KeyboardType.Password,
                        imeAction = if (options.signupOpen) ImeAction.Done else ImeAction.Next,
                    ),
                    modifier = Modifier.fillMaxWidth(),
                )
                if (!options.signupOpen) {
                    OutlinedTextField(
                        value = invite,
                        onValueChange = { invite = it },
                        label = { Text("Invite code") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
                if (options.testNotice) {
                    Text(
                        "This is a test. This is a test version run by a person, not a company. Your data is stored on a " +
                            "server I can technically access, but I won't look at it unless you ask me to help with a problem. " +
                            "Data may be reset. Nothing here is financial advice.",
                        color = t.text,
                        style = MaterialTheme.typography.bodyMedium,
                        modifier = Modifier.clip(RoundedCornerShape(16.dp)).background(t.container).padding(14.dp),
                    )
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(checked = accept, onCheckedChange = { accept = it })
                        Text("I understand this is a test and have read the notice above.", color = t.text, style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }
            note?.let { Text(it, color = t.text) }
            error?.let { Text(it, color = t.danger) }
            Button(
                onClick = { submit() },
                enabled = !busy && email.isNotBlank() && password.isNotEmpty(),
                modifier = Modifier.fillMaxWidth().padding(top = 8.dp).height(56.dp),
            ) {
                Text(
                    when {
                        busy && signingUp -> "Creating your account…"
                        busy -> "Signing in…"
                        signingUp -> "Create account"
                        else -> "Sign in"
                    },
                    style = MaterialTheme.typography.bodyLarge,
                )
            }
            if (options.signupEnabled || signingUp) {
                TextButton(
                    onClick = {
                        signingUp = !signingUp
                        error = null
                        note = null
                    },
                    modifier = Modifier.fillMaxWidth(),
                ) { Text(if (signingUp) "I already have an account" else "Create an account") }
            }
            val context = LocalContext.current
            fun web(path: String) = context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(api.web(path))))
            // The reset link is emailed and opens finode on the web, so a forgotten password is handled there.
            if (options.resetEnabled && !signingUp) {
                TextButton(onClick = { web("/forgot") }, modifier = Modifier.fillMaxWidth()) { Text("Forgotten your password?") }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center) {
                TextButton(onClick = { web("/privacy") }) { Text("Privacy policy") }
                TextButton(onClick = { web("/help") }) { Text("Help") }
            }
        }
    }
}

/** Two-step sign-in: what the person's authenticator app shows. [onBack] is the way to the password again, with the reason
 * when it was too long ago. */
@Composable
private fun SecondStep(api: Api, onSignedIn: (TwoBooks?) -> Unit, onBack: (String?) -> Unit) {
    val t = LocalTokens.current
    var code by remember { mutableStateOf("") }
    var stuck by remember { mutableStateOf(false) }
    val saving = rememberSaving()
    BackHandler { onBack(null) }
    Text("Open your authenticator app and type the code for finode.", color = t.muted)
    CodeField("Code", code, { code = it }, start = true)
    saving.problem?.let { Text(it, color = t.danger) }
    Button(
        onClick = {
            saving.run {
                try {
                    onSignedIn(api.giveCode(code))
                } catch (e: ApiError) {
                    if (!e.offline) code = "" // it is good for once only
                    if (e.code == "session-ended") onBack(e.message)
                    throw e
                }
            }
        },
        enabled = !saving.busy && code.length == CODE_LENGTH,
        modifier = Modifier.fillMaxWidth().height(56.dp),
    ) { Text(if (saving.busy) "Signing in…" else "Sign in", style = MaterialTheme.typography.bodyLarge) }
    if (stuck) {
        Text("Without the app, only the person who runs this finode can let you in, once they know it is you.", color = t.muted)
    } else {
        TextButton(onClick = { stuck = true }, modifier = Modifier.fillMaxWidth()) { Text("I can’t get a code") }
    }
}

/** The last step of an open sign-up: the emailed code proves the address is theirs. The account keeps the password sent
 * with it (someone else may have typed this address first). */
@Composable
private fun ConfirmEmail(api: Api, email: String, password: String, onSignedIn: () -> Unit, onBack: () -> Unit) {
    val t = LocalTokens.current
    var code by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var note by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    fun run(work: suspend () -> Unit) {
        if (busy) return
        busy = true
        error = null
        note = null
        scope.launch {
            try {
                work()
            } catch (e: ApiError) {
                error = e.message
            } finally {
                busy = false
            }
        }
    }

    BackHandler(onBack = onBack)
    Text("Enter the code we emailed to $email.", color = t.muted)
    OutlinedTextField(
        value = code,
        onValueChange = { code = it },
        label = { Text("Code") },
        supportingText = { Text("No email? Look in spam. If you already have an account, sign in instead.") },
        singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number, imeAction = ImeAction.Done),
        modifier = Modifier.fillMaxWidth(),
    )
    note?.let { Text(it, color = t.text) }
    error?.let { Text(it, color = t.danger) }
    Button(
        onClick = {
            run {
                api.confirmSignUp(email, code, password)
                onSignedIn()
            }
        },
        enabled = !busy && code.isNotBlank(),
        modifier = Modifier.fillMaxWidth().height(56.dp),
    ) { Text(if (busy) "One moment…" else "Confirm", style = MaterialTheme.typography.bodyLarge) }
    TextButton(
        onClick = {
            run {
                api.sendSignUpCode(email)
                note = "A new code is on its way."
            }
        },
        enabled = !busy,
        modifier = Modifier.fillMaxWidth(),
    ) { Text("Send a new code") }
    TextButton(onClick = onBack, enabled = !busy, modifier = Modifier.fillMaxWidth()) { Text("Back") }
}

/** The phone and the account both have books, and they are not the same ones: the person picks, and the others are kept as
 * a backup file in Downloads before anything is changed. */
@Composable
private fun TwoBooksDialog(api: Api, both: TwoBooks, onDismiss: () -> Unit, done: Done) {
    val t = LocalTokens.current
    val context = LocalContext.current
    val saving = rememberSaving()
    fun keep(phones: Boolean) = saving.run {
        val (name, bytes) = api.leftBehind(phones)
        withContext(Dispatchers.IO) { saveDownload(context, name, bytes) }
        api.keep(phones)
        done("Sync is on. The other books are in Downloads.")
    }
    fun cancel() {
        if (saving.busy) return
        api.keepNeither()
        onDismiss()
    }
    fun says(size: BooksSize) = (if (size.accounts == 1) "1 account" else "${size.accounts} accounts") + " and " +
        (if (size.entries == 1) "1 transaction" else "${NumberFormat.getIntegerInstance().format(size.entries)} transactions")
    AlertDialog(
        onDismissRequest = ::cancel,
        title = { Text("Your account already has books") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("This phone has ${says(both.phone)}. Your account has ${says(both.account)}. finode saves a backup of the ones you don’t keep.")
                saving.problem?.let { Text(it, color = t.danger) }
            }
        },
        confirmButton = {
            Column(horizontalAlignment = Alignment.End) {
                TextButton(onClick = { keep(phones = false) }, enabled = !saving.busy) { Text("Use my account’s") }
                TextButton(onClick = { keep(phones = true) }, enabled = !saving.busy) { Text("Use this phone’s") }
                TextButton(onClick = ::cancel, enabled = !saving.busy) { Text("Cancel") }
            }
        },
    )
}

/** Keeps a file where the person finds it: Downloads, or before Android 10 finode's own folder on the shared storage. */
private fun saveDownload(context: Context, name: String, bytes: ByteArray) {
    try {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val values = ContentValues().apply {
                put(MediaStore.Downloads.DISPLAY_NAME, name)
                put(MediaStore.Downloads.MIME_TYPE, "application/json")
            }
            val uri = context.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: throw IOException()
            context.contentResolver.openOutputStream(uri).use { (it ?: throw IOException()).write(bytes) }
        } else {
            File(context.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS) ?: throw IOException(), name).writeBytes(bytes)
        }
    } catch (_: IOException) {
        throw ApiError("finode couldn’t save the backup on this phone, so nothing was changed. Free some space, then try again.")
    }
}
