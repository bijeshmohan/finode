package app.finode.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.Api
import app.finode.api.RecurringView
import app.finode.api.RuleRow
import app.finode.money.formatMoney
import app.finode.money.shortDate
import app.finode.money.withCurrency

/** Recurring: the rules that record entries on a schedule, live ones first; each opens its actions. */
@Composable
fun RecurringScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit, done: Done) {
    var chosen by remember { mutableStateOf<RuleRow?>(null) }
    Loaded(changes, load = { api.recurring() }, modifier = modifier) { v: RecurringView ->
        val t = LocalTokens.current
        PageList(modifier) {
            item { PageTitle("Recurring", onBack = onBack) }
            item {
                Box(Modifier.padding(horizontal = 16.dp, vertical = 4.dp)) {
                    ConnectedButtons(listOf(GroupButton("New recurring", primary = true) { open("rule/new") }))
                }
            }
            if (v.live.isEmpty() && v.stopped.isEmpty()) {
                item {
                    Text(
                        "Nothing repeats yet. Make a rule here, or choose Repeat on the Add screen.",
                        color = t.muted,
                        modifier = Modifier.padding(16.dp),
                    )
                }
            }
            if (v.live.isNotEmpty()) item { SectionHeading("Live", Modifier.padding(horizontal = 16.dp)) }
            itemsIndexed(v.live, key = { _, x -> x.id }) { i, r -> Box(Modifier.listCardPiece(i, v.live.size)) { RuleRowView(r, books) { chosen = r } } }
            if (v.stopped.isNotEmpty()) item { SectionHeading("Stopped", Modifier.padding(horizontal = 16.dp)) }
            itemsIndexed(v.stopped, key = { _, x -> x.id }) { i, r -> Box(Modifier.listCardPiece(i, v.stopped.size)) { RuleRowView(r, books) { chosen = r } } }
        }
    }
    chosen?.let { rule ->
        RuleSheet(api, rule, { chosen = null }, done) {
            chosen = null
            open("rule/${rule.id}")
        }
    }
}

@Composable
private fun RuleRowView(r: RuleRow, books: Books, onClick: () -> Unit) {
    val t = LocalTokens.current
    val line = when (r.status) {
        "paused" -> "${r.schedule} · paused"
        "ended" -> "${r.schedule} · ended"
        "error" -> r.lastError ?: "Could not record the last one"
        else -> "${r.schedule} · next ${shortDate(r.nextDate, books.today)}"
    }
    ListRow(
        icon = "repeat",
        title = r.title,
        line = line,
        figure = withCurrency(formatMoney(r.amount, books.grouping), books.currency),
        figureColor = if (r.status == "error") t.negative else t.text,
        onClick = onClick,
        inCard = true,
    )
}

/** A rule's actions: change it, skip the next one, pause or resume, delete (asked first; what it recorded stays). */
@Composable
private fun RuleSheet(api: Api, rule: RuleRow, onDismiss: () -> Unit, done: Done, onEdit: () -> Unit) {
    val t = LocalTokens.current
    val saving = rememberSaving()
    var asking by remember { mutableStateOf(false) }
    fun act(action: String, message: String) = saving.run {
        api.ruleAction(rule.id, action)
        onDismiss()
        done(message)
    }
    ActionSheet(rule.title, onDismiss) {
        Text(rule.schedule, color = t.muted, fontSize = 14.sp)
        val buttons = buildList {
            if (rule.status == "active" || rule.status == "error") {
                add(GroupButton("Skip next", primary = true) { act("skip", "Next one skipped") })
                add(GroupButton("Pause") { act("pause", "Paused") })
            }
            if (rule.status == "paused") add(GroupButton("Resume", primary = true) { act("resume", "Resumed") })
        }
        if (buttons.isNotEmpty()) ConnectedButtons(buttons)
        if (rule.status != "ended") TextButton(onClick = onEdit, modifier = Modifier.fillMaxWidth()) { Text("Edit rule") }
        saving.problem?.let { Text(it, color = t.danger) }
        TextButton(onClick = { asking = true }, modifier = Modifier.fillMaxWidth()) { Text("Delete rule", color = t.danger) }
    }
    if (asking) {
        AlertDialog(
            onDismissRequest = { asking = false },
            title = { Text("Delete this rule?") },
            text = { Text("${rule.title} stops repeating. The entries it already recorded stay.") },
            confirmButton = {
                TextButton(onClick = {
                    asking = false
                    saving.run {
                        api.deleteRule(rule.id)
                        onDismiss()
                        done("Rule deleted")
                    }
                }) { Text("Delete", color = t.danger) }
            },
            dismissButton = { TextButton(onClick = { asking = false }) { Text("Cancel") } },
        )
    }
}
