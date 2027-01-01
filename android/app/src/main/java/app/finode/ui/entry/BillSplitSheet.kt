package app.finode.ui.entry

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.SegmentedListItem
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.data.api.ExpensePreview
import app.finode.data.api.PickOption
import app.finode.data.api.SharePreviewAsk
import app.finode.entry.BillSplit
import app.finode.entry.Method
import app.finode.entry.ShareDraft
import app.finode.entry.billShare
import app.finode.entry.namesOf
import app.finode.money.formatMoney
import app.finode.money.withCurrency
import app.finode.ui.components.ActionSheet
import app.finode.ui.components.AmountField
import app.finode.ui.components.Books
import app.finode.ui.components.Done
import app.finode.ui.components.EmptyAction
import app.finode.ui.components.EmptyPage
import app.finode.ui.components.FigureFont
import app.finode.ui.components.KindToggle
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Piece
import app.finode.ui.components.pieceColors
import app.finode.ui.components.pieceShapes
import kotlinx.coroutines.delay

/** The split sheet before there is anyone to share with: the way to add the first person (2026-12-27, mock-ups in project
 * files empty-places/). */
@Composable
internal fun NobodySheet(title: String, onDismiss: () -> Unit, onAdd: () -> Unit) {
    ActionSheet(title, onDismiss) {
        Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
            EmptyPage(
                "user",
                "No contacts yet",
                "Add who you share this with, and finode works out who owes what.",
                EmptyAction("Add contact", onClick = onAdd),
            )
        }
    }
}

/** Who shares a bill you paid, and how (2026-12-22, mock-up split-flow/android.png). You are always in it; tick the
 * others. It says only that: what the bill was paid from is the page's own "Paid from", and what your share was for is
 * said later on the entry's page. Every figure is the share preview's. Done keeps it, swiping it away
 * leaves it as it was. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun BillSplitSheet(
    api: Api,
    books: Books,
    contacts: List<PickOption>,
    /** The bill, as typed; empty while there is none. */
    total: String,
    date: String,
    start: BillSplit,
    onDismiss: () -> Unit,
    onDone: (BillSplit) -> Unit,
) {
    val t = LocalTokens.current
    var split by remember { mutableStateOf(start) }
    // Whose box takes the number pad next: a person's id, "" for you.
    var wanted by remember { mutableStateOf<String?>(null) }
    var preview by remember { mutableStateOf<ExpensePreview?>(null) }
    var note by remember { mutableStateOf<String?>(null) }
    val valued = split.method != Method.EQUAL
    val money = { amount: String -> withCurrency(formatMoney(amount, books.grouping), books.currency) }

    // The shares, once there is enough to ask about.
    LaunchedEffect(split) {
        preview = null
        note = null
        when (val d = billShare(total, split)) {
            is ShareDraft.Missing -> note = d.what.takeIf { split.contacts.isNotEmpty() }
            is ShareDraft.Ready -> {
                if (valued) delay(300)
                try {
                    preview = api.sharePreview(SharePreviewAsk(total, date, "", d.share)).expense
                } catch (e: ApiError) {
                    note = e.message
                }
            }
        }
    }

    // A row: the tick and the name, what the share comes to, and, when shares are typed, its box.
    @Composable
    fun ContactRow(id: String?, name: String) {
        val on = id == null || id in split.contacts
        val part = preview?.shares?.firstOrNull { if (id == null) it.isSelf else it.contactId == id }?.shareAmount
        val blue = t.tints["blue"]
        val tick: @Composable () -> Unit = {
            Checkbox(
                checked = on,
                onCheckedChange = null,
                enabled = id != null,
                colors = CheckboxDefaults.colors(checkedColor = blue?.second ?: t.text, checkmarkColor = t.surface),
            )
        }
        val share: @Composable () -> Unit = {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                if (on && part != null && split.method != Method.EXACT) {
                    Text(
                        money(part),
                        color = if (valued) t.muted else t.text,
                        fontFamily = FigureFont,
                        fontSize = if (valued) 14.sp else 16.sp,
                        fontWeight = if (valued) FontWeight.Normal else FontWeight.SemiBold,
                    )
                }
                if (on && valued) {
                    val typed = split.valueOf(id)
                    val label = if (id == null) "Your share" else "$name's share"
                    Box(
                        Modifier
                            .width(104.dp)
                            .clip(RoundedCornerShape(10.dp))
                            .background(t.bg)
                            .border(1.dp, t.outline, RoundedCornerShape(10.dp))
                            .clickable(onClickLabel = "Type this share") { wanted = id.orEmpty() }
                            .padding(horizontal = 10.dp, vertical = 8.dp),
                        contentAlignment = Alignment.CenterEnd,
                    ) {
                        AmountField(
                            typed,
                            { split = split.withValue(id, it) },
                            books,
                            placeholder = "0",
                            label = label,
                            style = MaterialTheme.typography.bodyLarge.copy(color = t.text, fontFamily = FigureFont, fontWeight = FontWeight.SemiBold),
                            places = if (split.method == Method.EXACT) books.places else 2,
                            wanted = wanted == id.orEmpty(),
                            onFocus = { wanted = null },
                        )
                    }
                }
            }
        }
        val title: @Composable () -> Unit = { Text(name, maxLines = 1, overflow = TextOverflow.Ellipsis) }
        if (id == null) {
            SegmentedListItem(shapes = pieceShapes(), colors = pieceColors(), leadingContent = tick, trailingContent = share, content = title)
        } else {
            SegmentedListItem(
                checked = on,
                onCheckedChange = {
                    split = split.toggled(id)
                    wanted = id.takeIf { it in split.contacts }
                },
                shapes = pieceShapes(),
                colors = pieceColors(chosen = blue?.first ?: t.containerHigh),
                leadingContent = tick,
                trailingContent = share,
                content = title,
            )
        }
    }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        containerColor = t.bg,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
    ) {
        Column(Modifier.imePadding().padding(horizontal = 16.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    if (total.isEmpty()) "Split" else "Split ${money(total)}",
                    color = t.text,
                    style = MaterialTheme.typography.titleLarge,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.weight(1f),
                )
                Button(onClick = { onDone(split) }) { Text("Done") }
            }
            KindToggle(Method.entries.map { it.key to it.label }, split.method.key) { key ->
                split = split.using(Method.entries.first { it.key == key })
                wanted = null
            }
            Column(
                Modifier.weight(1f, fill = false).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(ListItemDefaults.SegmentedGap),
            ) {
                Piece(0, contacts.size + 1) { ContactRow(null, "You") }
                contacts.forEachIndexed { i, one -> Piece(i + 1, contacts.size + 1) { ContactRow(one.id, one.label) } }
            }
            Column(Modifier.heightIn(min = 46.dp).padding(horizontal = 4.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                val bill = preview
                if (bill != null) {
                    val names = contacts.filter { it.id in split.contacts }.map { it.label }
                    SummaryLine("Your share", money(bill.userShare))
                    SummaryLine("${namesOf(names)} ${if (names.size == 1) "owes" else "owe"} you", money(bill.othersOwe))
                } else {
                    note?.let { Text(it, color = t.muted, style = MaterialTheme.typography.bodyMedium) }
                }
            }
        }
    }
}

@Composable
private fun SummaryLine(label: String, amount: String) {
    val t = LocalTokens.current
    Row {
        Text(label, color = t.muted, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
        Text(amount, color = t.text, fontFamily = FigureFont, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.SemiBold)
    }
}
