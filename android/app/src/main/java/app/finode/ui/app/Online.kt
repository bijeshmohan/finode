package app.finode.ui.app

import android.net.ConnectivityManager
import android.net.Network
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.unit.dp
import app.finode.data.api.Api
import app.finode.data.api.OldVersion
import app.finode.data.books.Said
import app.finode.data.books.Waiting
import app.finode.money.shortDate
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.ui.components.Books
import app.finode.ui.components.LocalTokens
import kotlinx.coroutines.launch

/** Whether the phone has a network now; follows it as it comes and goes. */
@Composable
fun rememberOnline(): Boolean {
    val context = LocalContext.current
    val manager = remember { context.getSystemService(ConnectivityManager::class.java) }
    var online by remember { mutableStateOf(manager?.activeNetwork != null) }
    DisposableEffect(manager) {
        val callback = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) {
                online = true
            }

            override fun onLost(network: Network) {
                online = false
            }
        }
        manager?.registerDefaultNetworkCallback(callback)
        onDispose { manager?.unregisterNetworkCallback(callback) }
    }
    return online
}

/** Shown over the pages while a change made here could not be made on the server: tapping it asks what to do. Being offline
 * is nothing to tell: everything works, and Settings › Sync says what waits (the owner's ask, 2026-12-28). */
@Composable
fun StuckBar(count: Int, onClick: () -> Unit) {
    val t = LocalTokens.current
    Row(
        Modifier
            .statusBarsPadding()
            .padding(horizontal = 16.dp, vertical = 6.dp)
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(t.danger)
            .clickable(onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(if (count == 1) "1 change couldn't be saved. Tap to fix it." else "$count changes couldn't be saved. Tap to fix them.", color = t.onInk, style = MaterialTheme.typography.bodyMedium)
    }
}

/** This version is too old to sync: above the navigation bar, with the way to the update where the server knows it. */
@Composable
fun OldBar(old: OldVersion) {
    val t = LocalTokens.current
    val links = LocalUriHandler.current
    Row(
        Modifier
            .padding(horizontal = 16.dp, vertical = 8.dp)
            .fillMaxWidth()
            .clip(RoundedCornerShape(20.dp))
            .background(t.surface)
            .padding(start = 16.dp, top = 8.dp, end = 12.dp, bottom = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text("Update finode to go on syncing", color = t.text, style = MaterialTheme.typography.bodyMedium)
            Text("Everything else works as before.", color = t.muted, style = MaterialTheme.typography.bodySmall)
        }
        old.update?.let { Button(onClick = { links.openUri(it) }) { Text("Update") } }
    }
}

/** Money the server could not take (its account was deleted somewhere else since, say): what it was and why, and the person
 * picks. Everything else it settles by itself. */
@Composable
fun StuckDialog(api: Api, books: Books, change: Waiting, onClose: () -> Unit) {
    val scope = rememberCoroutineScope()
    var mine by remember(change.key) { mutableStateOf<Said?>(null) }
    val stuck = change.stuck ?: return
    LaunchedEffect(change.key) { mine = api.said(change) }
    fun entry(name: String?, amount: String?, kind: String, date: String?) = listOfNotNull(
        name,
        amount?.let { signedMoney(it, books.grouping, books.currency, signOfKind(kind)) },
        date?.let { shortDate(it, books.today) },
    ).joinToString(" · ")
    val here = mine?.let { said -> listOf(said.what, entry(said.payee, said.amount, said.kind, said.date)).filter { it.isNotEmpty() }.joinToString("\n") }.orEmpty()
    fun decide(again: Boolean) {
        scope.launch {
            api.decide(change, again)
            onClose()
        }
    }
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text("This couldn't be saved") },
        text = { Text("$here\n\n${stuck.reason ?: "finode didn't say why."}") },
        confirmButton = { TextButton(onClick = { decide(true) }) { Text("Try again") } },
        dismissButton = { TextButton(onClick = { decide(false) }) { Text("Discard") } },
    )
}

/** What was done on the phone and is not back from the server yet, followed as it comes and goes. */
@Composable
fun rememberChanges(api: Api): List<Waiting> {
    val changes by api.waiting.collectAsState()
    return changes
}
