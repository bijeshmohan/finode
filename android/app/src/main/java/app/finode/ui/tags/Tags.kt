package app.finode.ui.tags

import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import app.finode.data.api.Api
import app.finode.data.api.TagRead
import app.finode.money.shortDate
import app.finode.ui.app.RECORD
import app.finode.ui.components.ActionButtons
import app.finode.ui.components.ActionSheet
import app.finode.ui.components.Books
import app.finode.ui.components.Done
import app.finode.ui.components.EmptyAction
import app.finode.ui.components.EmptyPage
import app.finode.ui.components.GroupButton
import app.finode.ui.components.ListCell
import app.finode.ui.components.ListPiece
import app.finode.ui.components.Loaded
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Open
import app.finode.ui.components.PageList
import app.finode.ui.components.SaveButton
import app.finode.ui.components.Saving
import app.finode.ui.components.emptyPage
import app.finode.ui.components.rememberSaving
import app.finode.ui.entry.FilledField

/** Tags: each with how many entries carry it, on one line (the owner's ask, 2026-12-25); its sheet says when it was last used, views the entries, renames (or merges) and deletes it. */
@Composable
fun TagsScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, avatar: @Composable () -> Unit, done: Done) {
    var chosen by remember { mutableStateOf<TagRead?>(null) }
    Loaded(changes, load = { api.tags() }, modifier = modifier) { tags: List<TagRead> ->
        PageList(
            modifier,
            "Tags",
            actions = { avatar() },
        ) {
            if (tags.isEmpty()) {
                emptyPage {
                    EmptyPage(
                        "hash",
                        "No tags yet",
                        "Tags group transactions across categories, such as goa-trip or reimbursable. Add them as you record.",
                        EmptyAction("Record a transaction", quiet = true) { open(RECORD) },
                    )
                }
            }
            itemsIndexed(tags, key = { _, x -> x.tag }) { i, tag ->
                ListPiece(i, tags.size) {
                    ListCell(
                        onClick = { chosen = tag },
                        trailing = {
                            Text(
                                "${tag.uses}",
                                Modifier.semantics { contentDescription = entries(tag.uses) },
                                color = LocalTokens.current.muted,
                                style = MaterialTheme.typography.bodyMedium,
                            )
                        },
                    ) { Text(tag.tag, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis) }
                }
            }
        }
    }
    chosen?.let { tag -> TagSheet(api, books, tag, { chosen = null }, open, done) }
}

private fun entries(uses: Int) = "$uses ${if (uses == 1) "entry" else "entries"}"

@Composable
private fun TagSheet(api: Api, books: Books, tag: TagRead, onDismiss: () -> Unit, open: Open, done: Done) {
    val t = LocalTokens.current
    val saving = rememberSaving()
    var asking by remember { mutableStateOf(false) }
    ActionSheet(tag.tag, onDismiss) {
        Text("${entries(tag.uses)} · last used ${shortDate(tag.lastUsed, books.today)}", color = t.muted, style = MaterialTheme.typography.bodyMedium)
        ActionButtons(
            listOf(
                GroupButton("View entries", primary = true) {
                    onDismiss()
                    open("tag/${tag.tag}")
                },
            ),
        )
        RenameTagFields(tag.tag, saving) { to ->
            saving.run {
                api.renameTag(tag.tag, to)
                onDismiss()
                done("Tag renamed")
            }
        }
        TextButton(onClick = { asking = true }, modifier = Modifier.fillMaxWidth()) { Text("Delete tag", color = t.danger) }
    }
    if (asking) {
        DeleteTagDialog(tag.tag, { asking = false }) {
            asking = false
            saving.run {
                api.deleteTag(tag.tag)
                onDismiss()
                done("Tag deleted")
            }
        }
    }
}

/** A tag's new name and Rename; [onRename] only with a name that is another one. */
@Composable
internal fun RenameTagFields(tag: String, saving: Saving, onRename: (String) -> Unit) {
    var name by remember { mutableStateOf(tag) }
    FilledField(name, { name = it }, label = { Text("Name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
    Text("Naming another of your tags merges the two.", color = LocalTokens.current.muted, style = MaterialTheme.typography.bodyMedium)
    SaveButton("Rename", saving) {
        val to = name.trim()
        if (to.isNotEmpty() && to != tag) onRename(to)
    }
}

/** Asks before a tag is deleted. */
@Composable
internal fun DeleteTagDialog(tag: String, onDismiss: () -> Unit, onDelete: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Delete $tag?") },
        text = { Text("It comes off every entry that carries it. The entries stay as they are.") },
        confirmButton = { TextButton(onClick = onDelete) { Text("Delete", color = LocalTokens.current.danger) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}
