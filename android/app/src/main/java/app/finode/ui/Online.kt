package app.finode.ui

import android.net.ConnectivityManager
import android.net.Network
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.TextButton
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.collectAsState
import app.finode.api.Api
import app.finode.api.Pending
import app.finode.money.dateChip
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.sync.OutboxWorker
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

/** Shown over the pages while there is no network: the screens show what the phone last saw, and new entries wait on
 * the phone until the network returns. */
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
            0 -> "You're offline. New entries will sync when you're back."
            1 -> "You're offline. 1 entry will sync when you're back."
            else -> "You're offline. $waiting entries will sync when you're back."
        }
        Text(line, color = t.onInk, fontSize = 14.sp)
    }
}

/** The entries saved on the phone and not yet sent, as rows at the top of a list. One the server refused shows its
 * reason; tapping a row offers Try again and Delete. Nothing shows while nothing waits. */
fun LazyListScope.waitingToSync(books: Books, waiting: List<Pending>, choose: (Pending) -> Unit) {
    if (waiting.isEmpty()) return
    item(key = "waiting-heading") { SectionHeading("Waiting to sync", Modifier.padding(horizontal = 16.dp)) }
    items(waiting, key = { "waiting-${it.id}" }) { item ->
        val t = LocalTokens.current
        Box(Modifier.padding(horizontal = 16.dp)) {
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
