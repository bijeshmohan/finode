package app.finode.ui

import androidx.compose.ui.platform.LocalContext
import android.net.Uri
import android.content.Intent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.background
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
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
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.AuthOptions
import app.finode.api.SignUpBody
import kotlinx.coroutines.launch

private const val MIN_PASSWORD = 8

/** Sign in, or (where this server allows it) sign up with an invite code. The server checks everything again. */
@Composable
fun SignInScreen(api: Api) {
    val t = LocalTokens.current
    var options by remember { mutableStateOf(AuthOptions()) }
    var signingUp by rememberSaveable { mutableStateOf(false) }
    var email by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var confirm by remember { mutableStateOf("") }
    var invite by rememberSaveable { mutableStateOf("") }
    var accept by rememberSaveable { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var note by remember { mutableStateOf<String?>(null) }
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
                    val signedIn = api.signUp(SignUpBody(email, password, confirm, invite.trim(), accept))
                    if (!signedIn) {
                        signingUp = false
                        note = "Your account is ready. Sign in to continue."
                    }
                } else {
                    api.signIn(email, password)
                }
            } catch (e: ApiError) {
                error = e.message
            } finally {
                busy = false
            }
        }
    }

    Column(
        Modifier.fillMaxSize().safeDrawingPadding().imePadding().verticalScroll(rememberScrollState()).padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterVertically),
    ) {
        Text("finode", style = MaterialTheme.typography.headlineLarge, color = t.text, modifier = Modifier.padding(top = 32.dp))
        Text(if (signingUp) "Create your account. finode is invite-only for now." else "Sign in to your books", color = t.muted)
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
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Next),
                modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
                value = invite,
                onValueChange = { invite = it },
                label = { Text("Invite code") },
                singleLine = true,
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                modifier = Modifier.fillMaxWidth(),
            )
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
            ) { Text(if (signingUp) "I have an account: sign in" else "New here? Create an account") }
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
