package app.finode.ui.transactions

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.data.api.TransactionDetails
import app.finode.money.shortDate
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.ui.components.ActionButton
import app.finode.ui.components.Books
import app.finode.ui.components.Loaded
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Open
import app.finode.ui.components.PageList
import kotlinx.coroutines.launch

/** One entry: everything about it in cards of related rows ([SlipCard]), Edit and a menu with the rest above it; Delete asks first. */
@Composable
fun EntryScreen(api: Api, books: Books, id: String, modifier: Modifier, onBack: () -> Unit, open: Open, onDeleted: () -> Unit) {
    var asking by remember { mutableStateOf(false) }
    var menu by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<String?>(null) }
    var splitting by remember { mutableStateOf<SplitWhat?>(null) }
    var reread by remember { mutableIntStateOf(0) }
    val scope = rememberCoroutineScope()
    Loaded(id, reread, load = { api.entrySeen(id) }, modifier = modifier, gone = "transaction" to onBack) { (seen, d): Pair<String?, TransactionDetails> ->
        val t = LocalTokens.current
        val row = d.row
        splitting?.let { what -> SplitSheet(api, books, what, d, seen, { splitting = null }) { reread++ } }
        PageList(
            modifier,
            "",
            onBack = onBack,
            actions = {
                // What was done with a contact is changed and reversed from their page; only the bill itself is
                // edited here.
                val contact = d.contact
                if (contact != null && !d.loanLike) {
                    TextButton(onClick = { open("contact/${contact.id}") }) { Text("Open ${contact.name}") }
                } else {
                    TextButton(onClick = { open("edit/$id") }) { Text("Edit") }
                    if (contact == null) Box {
                        ActionButton("more", "More") { menu = true }
                        DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                            // Repeat starts a new entry from this one; Related one that names it (a refund of a purchase).
                            DropdownMenuItem(text = { Text("Repeat") }, onClick = { menu = false; open("add/repeat=$id") })
                            DropdownMenuItem(text = { Text("Related") }, onClick = { menu = false; open("add/related=$id") })
                            DropdownMenuItem(text = { Text("Delete", color = t.danger) }, onClick = { menu = false; asking = true })
                        }
                    }
                }
            },
        ) {
            item { Box(Modifier.padding(horizontal = 16.dp)) { SlipCard(d, books, open) { splitting = it } } }
            problem?.let { item { Text(it, color = t.danger, modifier = Modifier.padding(16.dp)) } }
        }
        if (asking) {
            AlertDialog(
                onDismissRequest = { asking = false },
                title = { Text("Delete this entry?") },
                text = {
                    Text("${row.title}, ${signedMoney(row.amount, books.grouping, books.currency, signOfKind(row.kind))} on ${shortDate(row.date, books.today)}, is deleted for good. This can't be undone.")
                },
                confirmButton = {
                    TextButton(onClick = {
                        asking = false
                        scope.launch {
                            try {
                                api.deleteEntry(id, seen)
                                onDeleted()
                            } catch (e: ApiError) {
                                problem = e.message
                            }
                        }
                    }) { Text("Delete", color = t.danger) }
                },
                dismissButton = { TextButton(onClick = { asking = false }) { Text("Cancel") } },
            )
        }
    }
}
