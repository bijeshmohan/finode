package app.finode.ui.app

import android.net.ConnectivityManager
import android.net.Network
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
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
import androidx.compose.ui.unit.dp
import app.finode.data.api.Api
import app.finode.data.api.DetailRow
import app.finode.data.api.Pending
import app.finode.data.api.savedCopy
import app.finode.data.books.ChangeEntry
import app.finode.data.books.OnBooks
import app.finode.data.books.Said
import app.finode.data.books.Waiting
import app.finode.data.books.Why
import app.finode.data.sync.OutboxWorker
import app.finode.money.dateChip
import app.finode.money.shortDate
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.ui.components.Books
import app.finode.ui.components.ListPiece
import app.finode.ui.components.ListRow
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.SectionHeading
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

/** Shown over the pages while there is no network: the screens show the books on the phone, and what is done to them
 * waits there until the network returns. */
@Composable
fun OfflineBar(waiting: Int = 0) {
    val t = LocalTokens.current
    Row(
        Modifier
            .statusBarsPadding()
            .padding(horizontal = 16.dp, vertical = 6.dp)
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(t.text)
            .padding(horizontal = 14.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        val line = when (waiting) {
            0 -> "You're offline. Changes will sync when you're back."
            1 -> "You're offline. 1 change will sync when you're back."
            else -> "You're offline. $waiting changes will sync when you're back."
        }
        Text(line, color = t.onInk, style = MaterialTheme.typography.bodyMedium)
    }
}

/** Shown over the pages while a change made here could not be made on the server: tapping it asks what to do. */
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

/** A change the server would not make: refused by the rules, or what it changes was changed or deleted somewhere else since.
 * Both are shown, and the person picks; nothing is written over without them. */
@Composable
fun StuckDialog(api: Api, books: Books, change: Waiting, onClose: () -> Unit) {
    val scope = rememberCoroutineScope()
    var mine by remember(change.key) { mutableStateOf<Said?>(null) }
    var theirs by remember(change.key) { mutableStateOf<DetailRow?>(null) }
    val why = change.stuck?.why ?: return
    LaunchedEffect(change.key) {
        mine = api.said(change)
        if (why == Why.CLASH) theirs = savedCopy { api.entry(change.action.id) }?.row
    }
    fun entry(name: String?, amount: String?, kind: String, date: String?) = listOfNotNull(
        name,
        amount?.let { signedMoney(it, books.grouping, books.currency, signOfKind(kind)) },
        date?.let { shortDate(it, books.today) },
    ).joinToString(" · ")
    val here = mine?.let { said -> listOf(said.what, entry(said.payee, said.amount, said.kind, said.date)).filter { it.isNotEmpty() }.joinToString("\n") }.orEmpty()
    val again = when (why) {
        Why.REFUSED -> "Try again"
        Why.CLASH -> "Keep mine"
        Why.GONE -> if (change.action is ChangeEntry) "Save it again" else null
    }
    fun decide(again: Boolean) {
        scope.launch {
            api.decide(change, again)
            onClose()
        }
    }
    AlertDialog(
        onDismissRequest = onClose,
        title = {
            Text(
                when (why) {
                    Why.REFUSED -> "This couldn't be saved"
                    Why.CLASH -> "Changed in two places"
                    Why.GONE -> "Deleted somewhere else"
                },
            )
        },
        text = {
            Text(
                when (why) {
                    Why.REFUSED -> "$here\n\n${change.stuck.reason ?: "finode didn't say why."}"
                    Why.CLASH -> "On this phone:\n$here\n\nSomewhere else:\n" +
                        theirs?.let { entry(it.title, it.amount, it.kind, it.date) }.orEmpty()
                    Why.GONE -> "On this phone:\n$here\n\n" +
                        if (change.action is OnBooks) "It was deleted, or merged into another, somewhere else." else "The entry itself was deleted somewhere else."
                },
            )
        },
        confirmButton = { if (again != null) TextButton(onClick = { decide(true) }) { Text(again) } },
        dismissButton = {
            TextButton(onClick = { decide(false) }) {
                Text(
                    when (why) {
                        Why.REFUSED -> "Discard"
                        Why.CLASH -> "Keep the other"
                        Why.GONE -> "Leave it deleted"
                    },
                )
            }
        },
    )
}

/** What was done on the phone and is not back from the server yet, followed as it comes and goes. */
@Composable
fun rememberChanges(api: Api): List<Waiting> {
    val changes by api.waiting.collectAsState()
    return changes
}

/** The entries with people saved on the phone and not yet sent, as rows at the top of a list. One the server refused shows its
 * reason; tapping a row offers Try again and Delete. Nothing shows while nothing waits. */
fun LazyListScope.waitingToSync(books: Books, waiting: List<Pending>, first: Boolean = false, choose: (Pending) -> Unit) {
    if (waiting.isEmpty()) return
    item(key = "waiting-heading") { SectionHeading("Waiting to sync", Modifier.padding(horizontal = 16.dp), first = first) }
    itemsIndexed(waiting, key = { _, x -> "waiting-${x.id}" }) { i, item ->
        val t = LocalTokens.current
        ListPiece(i, waiting.size) {
            ListRow(
                icon = "smartphone",
                title = item.title,
                line = item.problem?.let { "Not saved: $it" } ?: "${dateChip(item.form.date, books.today)} · on this phone",
                figure = signedMoney(item.amount, books.grouping, books.currency, signOfKind(item.kind)),
                figureColor = if (item.kind == "income") t.positive else t.text,
                onClick = { choose(item) },
            )
        }
    }
}

/** What can be done with an entry waiting on the phone: send it again (after a refusal) or delete it for good. */
@Composable
fun WaitingDialog(api: Api, item: Pending, onClose: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text(item.title) },
        text = {
            Text(
                item.problem?.let { "finode didn't save this entry: $it" }
                    ?: "This entry is saved on this phone and will be sent to finode when you're back online.",
            )
        },
        confirmButton = {
            TextButton(onClick = {
                api.outbox?.retry(item.id)
                OutboxWorker.schedule(context)
                scope.launch { api.outbox?.sync(api) }
                onClose()
            }) { Text("Try again") }
        },
        dismissButton = {
            TextButton(onClick = {
                api.outbox?.remove(item.id)
                onClose()
            }) { Text("Delete") }
        },
    )
}

/** The entries waiting on the phone, followed as they come and go. */
@Composable
fun rememberWaiting(api: Api): List<Pending> {
    val outbox = api.outbox ?: return emptyList()
    val items by outbox.items.collectAsState()
    return items
}
