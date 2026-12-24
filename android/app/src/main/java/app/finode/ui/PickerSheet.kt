package app.finode.ui

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ModalBottomSheet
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
import androidx.compose.ui.unit.sp
import app.finode.api.PickGroup
import app.finode.api.PickOption
import app.finode.entry.envelopeAfter
import app.finode.money.formatMoney
import app.finode.money.withCurrency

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
                    fontSize = 18.sp,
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
            LazyColumn(Modifier.weight(1f, fill = false).padding(bottom = 24.dp)) {
                shown.forEach { group ->
                    // One list needs no heading: the sheet's title says it.
                    if (groups.size > 1) {
                        item(key = "g-${group.title}") {
                            Text(groupTitle(group.title), color = t.muted, fontSize = 13.sp, modifier = Modifier.padding(top = 12.dp, bottom = 4.dp))
                        }
                    }
                    items(group.options, key = { "${group.title}-${it.id}" }) { option ->
                        val hold = if (onMany != null && chosen == null) {
                            {
                                haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                                ticked = listOf(option.id)
                            }
                        } else {
                            null
                        }
                        Row(
                            Modifier
                                .fillMaxWidth()
                                .combinedClickable(onClick = { tap(option.id) }, onLongClick = hold)
                                .heightIn(min = 52.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(12.dp),
                        ) {
                            if (chosen != null) Checkbox(checked = option.id in chosen, onCheckedChange = null)
                            OptionMark(option, holds)
                            Text(option.label, color = t.text, modifier = Modifier.weight(1f))
                            option.balance?.let { Balance(it, holds, books) }
                        }
                        HorizontalDivider(color = t.border)
                    }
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

@Composable
private fun OptionMark(option: PickOption, holds: Boolean) {
    val icon = option.icon
    if (holds) IconTile("mail", 30.dp, "slate") else if (option.balance == null && icon != null) IconTile(icon, 30.dp, option.tint)
}

@Composable
private fun Balance(balance: String, holds: Boolean, books: Books) {
    val t = LocalTokens.current
    val now = envelopeAfter(balance, "0")
    Text(
        if (holds) "${withCurrency(formatMoney(now.amount, books.grouping), books.currency)} ${if (now.short) "short" else "left"}" else formatMoney(balance, books.grouping),
        color = if (holds && now.short) t.negative else t.muted,
        fontFamily = FigureFont,
        fontSize = 14.sp,
    )
}
