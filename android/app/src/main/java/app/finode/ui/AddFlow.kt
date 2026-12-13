package app.finode.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.CategoryChip
import app.finode.api.ToCategoriseView
import app.finode.api.WaitingEntry
import app.finode.api.WaitingSummary
import app.finode.entry.Kind
import app.finode.money.Sign
import app.finode.money.cleanAmount
import app.finode.money.formatMoney
import app.finode.money.signOf
import app.finode.money.withCurrency
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** The kind sheet's glyph (components/icons.json) and line. */
internal val Kind.glyph: String
    get() = when (this) {
        Kind.EXPENSE -> "money-out"
        Kind.INCOME -> "money-in"
        Kind.TRANSFER -> "between"
    }

private val Kind.hint: String
    get() = when (this) {
        Kind.EXPENSE -> "Shopping, bills, food"
        Kind.INCOME -> "Salary, a refund, interest"
        Kind.TRANSFER -> "Moving money, paying a card"
    }

/** What the + asks first (2026-12-13, the owner's choice): Income, Transfer or Expense, Expense nearest the thumb. A
 * pick opens the Add page in that kind's colour. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun KindSheet(onDismiss: () -> Unit, onPick: (Kind) -> Unit) {
    val t = LocalTokens.current
    val dark = isDarkLook()
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = t.surface) {
        Column(Modifier.padding(horizontal = 16.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("What are you adding?", color = t.text, fontSize = 22.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(bottom = 4.dp))
            listOf(Kind.INCOME, Kind.TRANSFER, Kind.EXPENSE).forEach { kind ->
                val paint = kindPaint(kind, dark)
                Row(
                    Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(24.dp))
                        .background(t.container)
                        .clickable(onClickLabel = kind.label) { onPick(kind) }
                        .padding(12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    Box(Modifier.size(48.dp).clip(CircleShape).background(paint.dot), contentAlignment = Alignment.Center) {
                        FinIcon(kind.glyph, size = 22.dp, tint = paint.dotInk)
                    }
                    Column(Modifier.weight(1f)) {
                        Text(kind.label, color = t.text, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
                        Text(kind.hint, color = t.muted, fontSize = 13.sp)
                    }
                    FinIcon("chevron-right", size = 20.dp, tint = t.faint)
                }
            }
            Text("Hold + to go straight to Expense", color = t.faint, fontSize = 13.sp, modifier = Modifier.align(Alignment.CenterHorizontally))
        }
    }
}

/** finode's own keypad for the amount on the Add page (2026-12-13), drawn in the page's ink; two decimal places. */
@Composable
fun Keypad(amount: String, ink: androidx.compose.ui.graphics.Color, onChange: (String) -> Unit) {
    val haptics = LocalHapticFeedback.current
    val rows = listOf(listOf("1", "2", "3"), listOf("4", "5", "6"), listOf("7", "8", "9"), listOf(".", "0", "⌫"))
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        rows.forEach { keys ->
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                keys.forEach { key ->
                    val label = when (key) {
                        "⌫" -> "Delete a digit"
                        "." -> "Decimal point"
                        else -> key
                    }
                    Box(
                        Modifier
                            .weight(1f)
                            .height(54.dp)
                            .clip(RoundedCornerShape(16.dp))
                            .clickable {
                                haptics.performHapticFeedback(HapticFeedbackType.SegmentTick)
                                onChange(press(amount, key))
                            }
                            .semantics { contentDescription = label },
                        contentAlignment = Alignment.Center,
                    ) {
                        if (key == "⌫") FinIcon("backspace", size = 26.dp, tint = ink)
                        else Text(key, color = ink, fontSize = 28.sp, fontWeight = FontWeight.Medium, fontFamily = FigureFont)
                    }
                }
            }
        }
    }
}

/** The amount after a key: digits and one point, at most two places. */
internal fun press(amount: String, key: String): String {
    if (key == "⌫") return amount.dropLast(1)
    val typed = if (amount == "0" && key != ".") key else amount + key
    val clean = cleanAmount(typed, 2)
    return if (clean.length <= 13) clean else amount
}

/** The amount as typed, grouped, with what was typed after the point kept as it is. */
internal fun typedFigure(amount: String, books: Books): String {
    if (amount.isEmpty()) return "0"
    val whole = amount.substringBefore(".")
    val grouped = formatMoney(whole.ifEmpty { "0" }, books.grouping)
    return if ("." in amount) grouped + "." + amount.substringAfter(".") else grouped
}

/** Budgets' "N entries to categorise" (2026-12-13): entries saved without a category wait until they are filed. */
@Composable
fun CategoriseCard(waiting: WaitingSummary, books: Books, onClick: () -> Unit) {
    val t = LocalTokens.current
    val money = listOf(waiting.spent, waiting.earned).filter { signOf(it) != Sign.NONE }
        .map { withCurrency(formatMoney(it, books.grouping), books.currency) }
    Row(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(24.dp))
            .background(t.surface)
            .clickable(onClick = onClick)
            .padding(14.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        IconTile("circle-dashed", 40.dp, tint = "slate")
        Column(Modifier.weight(1f)) {
            Text(
                if (waiting.count == 1) "1 entry to categorise" else "${waiting.count} entries to categorise",
                color = t.text,
                fontSize = 16.sp,
                fontWeight = FontWeight.SemiBold,
            )
            Text((money + "not in a category yet").joinToString(" · "), color = t.muted, fontSize = 13.sp)
        }
        FinIcon("chevron-right", size = 20.dp, tint = t.faint)
    }
}

/** One waiting entry at a time, newest first: its payee's usual categories first, then the rest of its kind by use.
 * A tap files it and moves on; "Skip for now" leaves it. */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun CategoriseSheet(api: Api, books: Books, onFiled: () -> Unit, onDismiss: () -> Unit) {
    val t = LocalTokens.current
    val haptics = LocalHapticFeedback.current
    val scope = rememberCoroutineScope()
    var view by remember { mutableStateOf<ToCategoriseView?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    var skipped by remember { mutableStateOf(setOf<String>()) }
    var filing by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(attempt) {
        error = null
        try {
            view = api.toCategorise()
        } catch (e: ApiError) {
            error = e.message
        }
    }
    fun file(entry: WaitingEntry, chip: CategoryChip) {
        if (filing) return
        filing = true
        problem = null
        scope.launch {
            try {
                api.categorise(entry.row.id, chip.id)
                haptics.performHapticFeedback(HapticFeedbackType.Confirm)
                view = view?.let { v -> v.copy(entries = v.entries.filter { it.row.id != entry.row.id }) }
                onFiled()
            } catch (e: ApiError) {
                haptics.performHapticFeedback(HapticFeedbackType.Reject)
                problem = e.message
            } finally {
                filing = false
            }
        }
    }
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = t.bg) {
        Column(Modifier.padding(horizontal = 16.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("Categorise", color = t.text, fontSize = 22.sp, fontWeight = FontWeight.SemiBold)
            val v = view
            val message = error
            when {
                message != null -> LoadError(message) { attempt++ }
                v == null -> CircularProgressIndicator(Modifier.align(Alignment.CenterHorizontally))
                else -> {
                    val left = v.entries.filter { it.row.id !in skipped }
                    val entry = left.firstOrNull()
                    if (entry == null) {
                        Text("Everything has a category", color = t.text, fontSize = 17.sp, modifier = Modifier.padding(vertical = 24.dp))
                        LaunchedEffect(Unit) {
                            delay(900)
                            onDismiss()
                        }
                    } else {
                        val byId = v.categories.associateBy { it.id }
                        val suggested = entry.suggested.mapNotNull { byId[it] }
                        val rest = v.categories.filter { it.kind == entry.kind && it.id !in entry.suggested }
                        Box(Modifier.clip(RoundedCornerShape(20.dp)).background(t.surface).padding(horizontal = 12.dp)) {
                            EntryRowView(entry.row, books)
                        }
                        suggested.firstOrNull()?.let {
                            Text("${entry.row.title} usually goes to ${it.name}", color = t.muted, fontSize = 13.sp)
                        }
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            suggested.forEach { chip -> Chip(chip, strong = true) { file(entry, chip) } }
                            rest.forEach { chip -> Chip(chip, strong = false) { file(entry, chip) } }
                        }
                        problem?.let { Text(it, color = t.danger, fontSize = 13.sp) }
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            TextButton(onClick = { skipped = skipped + entry.row.id }) { Text("Skip for now", color = t.muted) }
                            Spacer(Modifier.weight(1f))
                            val done = v.entries.size - left.size
                            Text("${done + 1} of ${v.entries.size}", color = t.faint, fontSize = 13.sp)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun Chip(chip: CategoryChip, strong: Boolean, onClick: () -> Unit) {
    val t = LocalTokens.current
    Row(
        Modifier
            .clip(CircleShape)
            .background(if (strong) t.surface else t.container)
            .then(if (strong) Modifier.border(BorderStroke(1.dp, t.muted), CircleShape) else Modifier)
            .clickable(onClick = onClick)
            .padding(start = 6.dp, end = 14.dp, top = 6.dp, bottom = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        IconTile(chip.icon, 26.dp, tint = chip.tint)
        Spacer(Modifier.width(8.dp))
        Text(chip.name, color = t.text, fontSize = 15.sp, fontWeight = FontWeight.Medium)
    }
}
