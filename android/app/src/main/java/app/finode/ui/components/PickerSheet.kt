package app.finode.ui.components

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.SegmentedListItem
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import app.finode.data.api.PickGroup
import app.finode.data.api.PickOption
import app.finode.entry.envelopeAfter
import app.finode.money.formatMoney
import app.finode.money.withCurrency
import app.finode.ui.entry.FilledField

/** What one row of the Add screen can be, in a sheet: accounts by type with their balances, categories with their icons,
 * or envelopes with what each [holds] ("₹6,000 left", "₹120 short"). The search box also makes a new one of the name
 * typed. Where a part may hold several ([onMany]), Select ticks more than one (2026-12-15); touching and holding a row
 * starts it too. */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalFoundationApi::class)
@Composable
internal fun PickerSheet(
    title: String,
    groups: List<PickGroup>,
    books: Books,
    holds: Boolean,
    /** What can be made from here: "account", "envelope" or "category". */
    noun: String,
    /** Chosen elsewhere on the entry: not offered again. */
    taken: Set<String>,
    /** What is ticked from the start, when the part already has several. */
    startTicked: List<String>?,
    onDismiss: () -> Unit,
    onNew: (String) -> Unit,
    onMany: ((List<String>) -> Unit)?,
    onPick: (String) -> Unit,
) {
    val t = LocalTokens.current
    val haptics = LocalHapticFeedback.current
    var ticked by remember { mutableStateOf(startTicked) }
    var typed by remember { mutableStateOf("") }
    val wanted = typed.trim()
    val chosen = ticked
    val shown = groups.map { group ->
        PickGroup(group.title, group.options.filter { (chosen != null || it.id !in taken) && it.label.contains(wanted, ignoreCase = true) })
    }.filter { it.options.isNotEmpty() }

    fun tap(id: String) {
        val now = ticked
        if (now == null) onPick(id) else ticked = if (id in now) now - id else now + id
    }

    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = t.bg) {
        Column(Modifier.imePadding().padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(Modifier.heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    if (chosen == null) title else "${chosen.size} selected",
                    color = t.text,
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.weight(1f),
                )
                if (onMany != null) {
                    if (chosen == null) {
                        TextButton(onClick = { ticked = emptyList() }) { Text("Select") }
                    } else {
                        // In the list's order, whatever the order they were ticked in.
                        Button(onClick = { onMany(groups.flatMap { g -> g.options.map { it.id } }.filter { it in chosen }) }) { Text("Done") }
                    }
                }
            }
            FilledField(typed, { typed = it }, label = { Text("Search or add new") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            LazyColumn(Modifier.weight(1f, fill = false).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(ListItemDefaults.SegmentedGap)) {
                shown.forEach { group ->
                    // One list needs no heading: the sheet's title says it.
                    if (groups.size > 1) {
                        item(key = "g-${group.title}") {
                            Text(groupTitle(group.title), color = t.muted, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 12.dp, bottom = 4.dp))
                        }
                    }
                    itemsIndexed(group.options, key = { _, x -> "${group.title}-${x.id}" }) { i, option ->
                        val hold = if (onMany != null && chosen == null) {
                            {
                                haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                                ticked = listOf(option.id)
                            }
                        } else {
                            null
                        }
                        Piece(i, group.options.size) {
                            val name: @Composable () -> Unit = { Text(option.label) }
                            val trailing: (@Composable () -> Unit)? = option.balance?.let { { Balance(it, holds, books) } }
                            if (chosen == null) {
                                SegmentedListItem(
                                    onClick = { tap(option.id) },
                                    shapes = pieceShapes(),
                                    colors = pieceColors(),
                                    onLongClick = hold,
                                    onLongClickLabel = "Select several",
                                    leadingContent = optionMark(option, holds),
                                    trailingContent = trailing,
                                    content = name,
                                )
                            } else {
                                val on = option.id in chosen
                                val mark = optionMark(option, holds)
                                SegmentedListItem(
                                    checked = on,
                                    onCheckedChange = { tap(option.id) },
                                    shapes = pieceShapes(),
                                    colors = pieceColors(),
                                    leadingContent = {
                                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                            Checkbox(checked = on, onCheckedChange = null)
                                            mark?.invoke()
                                        }
                                    },
                                    trailingContent = trailing,
                                    content = name,
                                )
                            }
                        }
                    }
                }
                if (shown.isEmpty() && wanted.isNotEmpty() && chosen != null) {
                    item(key = "none") { Text("No match for “$wanted”.", color = t.muted, modifier = Modifier.padding(vertical = 16.dp)) }
                }
                if (chosen == null) {
                    item(key = "new") {
                        TextButton(onClick = { onNew(wanted) }, modifier = Modifier.padding(top = 4.dp)) {
                            Text(if (wanted.isEmpty()) "+ New $noun" else "+ New $noun “$wanted”")
                        }
                    }
                }
            }
        }
    }
}

/** What leads an option: the envelopes' one mark, or a category's icon; an account has none. */
private fun optionMark(option: PickOption, holds: Boolean): (@Composable () -> Unit)? {
    val icon = option.icon
    return when {
        holds -> ({ IconTile("mail", 32.dp, "slate") })
        option.balance == null && icon != null -> ({ IconTile(icon, 32.dp, option.tint) })
        else -> null
    }
}

@Composable
private fun Balance(balance: String, holds: Boolean, books: Books) {
    val t = LocalTokens.current
    val now = envelopeAfter(balance, "0")
    Text(
        if (holds) "${withCurrency(formatMoney(now.amount, books.grouping), books.currency)} ${if (now.short) "short" else "left"}" else formatMoney(balance, books.grouping),
        color = if (holds && now.short) t.negative else t.muted,
        fontFamily = FigureFont,
        style = MaterialTheme.typography.bodyMedium,
    )
}
