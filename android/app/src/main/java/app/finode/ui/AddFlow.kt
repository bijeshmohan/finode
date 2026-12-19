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
import androidx.compose.ui.draw.drawBehind
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.horizontalScroll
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
        Kind.EXPENSE -> "Money going out"
        Kind.INCOME -> "Money coming in"
        Kind.TRANSFER -> "Money between your accounts"
    }

/** What the + asks first (2026-12-13, the owner's choice): Income, Transfer or Expense, Expense nearest the thumb. A
 * pick opens the Add page in that kind's colour. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun KindSheet(onDismiss: () -> Unit, onPick: (Kind) -> Unit) {
    val t = LocalTokens.current
    val dark = isDarkLook()
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = t.surface) {
        Column(Modifier.padding(horizontal = 16.dp).padding(bottom = 16.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Text("What are you adding?", color = t.text, fontSize = 22.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(start = 4.dp, bottom = 13.dp))
            // One connected group, as Material 3 Expressive lists are: round outer corners, tight inner ones.
            val kinds = listOf(Kind.INCOME, Kind.TRANSFER, Kind.EXPENSE)
            kinds.forEachIndexed { index, kind ->
                val paint = kindPaint(kind, dark)
                val outer = 24.dp
                val inner = 6.dp
                val shape = RoundedCornerShape(
                    topStart = if (index == 0) outer else inner,
                    topEnd = if (index == 0) outer else inner,
                    bottomStart = if (index == kinds.lastIndex) outer else inner,
                    bottomEnd = if (index == kinds.lastIndex) outer else inner,
                )
                Row(
                    Modifier
                        .fillMaxWidth()
                        .clip(shape)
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
                }
            }
            Text("Hold + to go straight to Expense", color = t.faint, fontSize = 13.sp, modifier = Modifier.align(Alignment.CenterHorizontally).padding(top = 13.dp))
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

/** Envelopes' "N entries to categorise" (2026-12-13): entries saved without a category wait until they are filed. */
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
            Text((money + "not filed yet").joinToString(" · "), color = t.muted, fontSize = 13.sp)
        }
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
                        Text("Everything is filed", color = t.text, fontSize = 17.sp, modifier = Modifier.padding(vertical = 24.dp))
                        LaunchedEffect(Unit) {
                            delay(900)
                            onDismiss()
                        }
                    } else {
                        val byId = v.categories.associateBy { it.id }
                        val suggested = entry.suggested.mapNotNull { byId[it] }
                        val rest = v.categories.filter { it.kind == entry.kind && it.id !in entry.suggested }
                        Box(Modifier.clip(RoundedCornerShape(20.dp)).background(t.surface).padding(horizontal = 12.dp)) {
                            EntryRowView(entry.row, books, bare = false)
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

/** The Add page (2026-12-13, the owner's choice, drawn as mock-up 4): the whole screen in the kind's colour. Close and
 * the kind (a menu) at the top left, the date at the right; the amount large with the payee under it; tonal tiles for
 * the accounts and the category (dashed and optional while left out); Split and Note chips; the tag row; a keypad of rounded
 * tonal keys; and the big pill "Save expense". What the mock-up leaves out lives behind More. */
@Composable
internal fun BoldEntryPage(
    paint: KindPaint,
    kind: Kind,
    amount: String,
    payee: String,
    dateLabel: String,
    books: Books,
    modifier: Modifier,
    from: app.finode.api.PickOption?,
    to: app.finode.api.PickOption?,
    fromGroup: String?,
    toGroup: String?,
    /** Which side holds the category ("from" on income, "to" on an expense), or null when none is shown. */
    categorySide: String?,
    splitLabel: String?,
    crossing: String?,
    crossingCategory: app.finode.api.PickOption?,
    canSplit: Boolean,
    noteSet: Boolean,
    /** The tag row (2026-12-14), right above the keypad. */
    tagRow: @Composable () -> Unit,
    moreSet: Boolean,
    problem: String?,
    saving: Boolean,
    saveLabel: String,
    onClose: () -> Unit,
    onKind: (Kind) -> Unit,
    onDate: () -> Unit,
    onAmount: (String) -> Unit,
    onPick: (String) -> Unit,
    onSwap: () -> Unit,
    onSplit: () -> Unit,
    onPanel: (String) -> Unit,
    onSave: () -> Unit,
    /** Several accounts on one side (2026-12-15): their card stands in for that side's tile. */
    fromCard: (@Composable () -> Unit)? = null,
    toCard: (@Composable () -> Unit)? = null,
    /** What the keypad types into: the amount, or the share of one of several accounts. */
    keypadAmount: String = amount,
    onKeypad: (String) -> Unit = onAmount,
    /** The amount tapped: the keypad goes back to it. */
    onAmountTap: () -> Unit = {},
) {
    val tile = paint.ink.copy(alpha = 0.14f)
    var kindMenu by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize().background(paint.page).then(modifier).imePadding()) {
        Row(Modifier.fillMaxWidth().padding(start = 4.dp, end = 16.dp, top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            androidx.compose.material3.IconButton(onClick = onClose) { FinIcon("close", size = 24.dp, tint = paint.ink, label = "Close") }
            Box {
                Row(
                    Modifier
                        .clip(RoundedCornerShape(20.dp))
                        .clickable(onClickLabel = "Change the kind") { kindMenu = true }
                        .padding(horizontal = 8.dp, vertical = 8.dp)
                        .semantics { contentDescription = "Kind: ${kind.label}" },
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(kind.label, color = paint.ink, fontSize = 22.sp, fontWeight = FontWeight.SemiBold)
                    Spacer(Modifier.width(4.dp))
                    FinIcon("caret", size = 20.dp, tint = paint.ink)
                }
                androidx.compose.material3.DropdownMenu(expanded = kindMenu, onDismissRequest = { kindMenu = false }) {
                    listOf(Kind.INCOME, Kind.TRANSFER, Kind.EXPENSE).forEach { k ->
                        androidx.compose.material3.DropdownMenuItem(
                            text = { Text(k.label) },
                            leadingIcon = { FinIcon(k.glyph, size = 20.dp) },
                            onClick = {
                                kindMenu = false
                                onKind(k)
                            },
                        )
                    }
                }
            }
            Spacer(Modifier.weight(1f))
            Row(
                Modifier
                    .clip(RoundedCornerShape(10.dp))
                    .border(1.dp, paint.ink.copy(alpha = 0.6f), RoundedCornerShape(10.dp))
                    .clickable(onClickLabel = "Change the date", onClick = onDate)
                    .padding(horizontal = 12.dp, vertical = 7.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                FinIcon("calendar", size = 16.dp, tint = paint.ink)
                Spacer(Modifier.width(6.dp))
                Text(dateLabel, color = paint.ink, fontSize = 14.sp, fontWeight = FontWeight.Medium)
            }
        }
        Spacer(Modifier.weight(1f))
        Column(Modifier.fillMaxWidth().padding(horizontal = 20.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Row(
                Modifier
                    .clip(RoundedCornerShape(16.dp))
                    .clickable(onClickLabel = "Type the amount", onClick = onAmountTap)
                    .semantics { contentDescription = "Amount " + typedFigure(amount, books) },
                verticalAlignment = Alignment.Top,
            ) {
                if (books.currency == "INR") {
                    Text("₹", color = paint.ink, fontFamily = FigureFont, fontSize = 30.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 10.dp, end = 2.dp))
                }
                Text(
                    typedFigure(amount, books),
                    color = if (amount.isEmpty()) paint.ink.copy(alpha = 0.6f) else paint.ink,
                    fontFamily = FigureFont,
                    fontSize = if (amount.length > 9) 52.sp else 76.sp,
                    fontWeight = FontWeight.Bold,
                    maxLines = 1,
                    softWrap = false,
                )
                Box(Modifier.padding(start = 3.dp, top = 14.dp).width(3.dp).height(64.dp).clip(RoundedCornerShape(2.dp)).background(paint.ink.copy(alpha = 0.7f)))
            }
            Text(
                payee.ifEmpty { "Add a payee or note" },
                color = if (payee.isEmpty()) paint.ink.copy(alpha = 0.78f) else paint.ink,
                fontSize = 18.sp,
                fontWeight = FontWeight.Medium,
                maxLines = 1,
                modifier = Modifier.clip(RoundedCornerShape(12.dp)).clickable(onClickLabel = "Add a payee") { onPanel("payee") }.padding(horizontal = 12.dp, vertical = 4.dp),
            )
        }
        Spacer(Modifier.weight(1f))
        Column(Modifier.padding(horizontal = 16.dp).padding(bottom = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            val fromTitle = app.finode.entry.fromSide(kind).title
            val toTitle = app.finode.entry.toSide(kind).title
            when (kind) {
                Kind.EXPENSE -> {
                    if (fromCard != null) fromCard() else EntryTile(fromTitle, from, fromGroup, paint, tile) { onPick("from") }
                    when {
                        splitLabel != null -> MoreTile(splitLabel, paint, tile) { onPanel("more") }
                        categorySide == "to" -> CategoryTile(to, paint, tile, "Envelope") { onPick("to") }
                    }
                }
                Kind.INCOME -> {
                    if (toCard != null) toCard() else EntryTile(toTitle, to, toGroup, paint, tile) { onPick("to") }
                    when {
                        splitLabel != null -> MoreTile(splitLabel, paint, tile) { onPanel("more") }
                        categorySide == "from" -> CategoryTile(from, paint, tile, "Category") { onPick("from") }
                    }
                }
                Kind.TRANSFER -> if (fromCard != null || toCard != null) {
                    if (fromCard != null) fromCard() else EntryTile(fromTitle, from, fromGroup, paint, tile) { onPick("from") }
                    if (toCard != null) toCard() else EntryTile(toTitle, to, toGroup, paint, tile) { onPick("to") }
                } else {
                    Box {
                        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            EntryTile(fromTitle, from, fromGroup, paint, tile) { onPick("from") }
                            EntryTile(toTitle, to, toGroup, paint, tile) { onPick("to") }
                        }
                        Box(
                            Modifier
                                .align(Alignment.CenterEnd)
                                .padding(end = 48.dp)
                                .size(36.dp)
                                .clip(CircleShape)
                                .background(paint.page)
                                .border(1.dp, paint.ink.copy(alpha = 0.4f), CircleShape)
                                .clickable(onClickLabel = "Swap", onClick = onSwap),
                            contentAlignment = Alignment.Center,
                        ) { FinIcon("swap", size = 18.dp, tint = paint.ink) }
                    }
                    if (crossing != null) EntryTile(crossing, crossingCategory, null, paint, tile) { onPick("category") }
                }
            }
            Row(Modifier.horizontalScroll(androidx.compose.foundation.rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (canSplit) PageChip("Split", "user", splitLabel != null, paint, onSplit)
                PageChip("Note", "list", noteSet, paint) { onPanel("note") }
                PageChip("More", "more", moreSet, paint) { onPanel("more") }
            }
            tagRow()
            TonalKeypad(keypadAmount, paint, onKeypad)
            problem?.let {
                Text(it, color = paint.ink, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, textAlign = androidx.compose.ui.text.style.TextAlign.Center, modifier = Modifier.fillMaxWidth())
            }
            androidx.compose.material3.Button(
                enabled = !saving,
                colors = androidx.compose.material3.ButtonDefaults.buttonColors(containerColor = paint.button, contentColor = paint.buttonInk),
                modifier = Modifier.fillMaxWidth().height(60.dp),
                onClick = onSave,
            ) { Text(if (saving) "Saving…" else saveLabel, fontSize = 18.sp, fontWeight = FontWeight.SemiBold) }
        }
    }
}

/** One account of a side with several, as its card shows it. */
internal data class SeveralRow(
    val option: app.finode.api.PickOption?,
    val amount: String,
    val rest: Boolean,
    val active: Boolean,
    val posts: String?,
)

/** Several accounts on one side (2026-12-15, mock-up several-accounts/android.png): one tonal card, a row per account
 * with its share. The keypad types into the underlined share; the last account takes the rest. A row's name opens its
 * own sheet (the day it posts, Remove); "Another account" adds one more. */
@Composable
internal fun SeveralCard(
    title: String,
    rows: List<SeveralRow>,
    paint: KindPaint,
    books: Books,
    onShare: (Int) -> Unit,
    onRow: (Int) -> Unit,
    onAnother: () -> Unit,
) {
    val ink = paint.ink
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(18.dp)).background(ink.copy(alpha = 0.14f)).padding(vertical = 6.dp)) {
        Text("$title · ${rows.size} accounts", color = ink.copy(alpha = 0.8f), fontSize = 12.sp, modifier = Modifier.padding(horizontal = 14.dp, vertical = 4.dp))
        rows.forEachIndexed { index, row ->
            Row(Modifier.fillMaxWidth().height(52.dp).padding(end = 14.dp), verticalAlignment = Alignment.CenterVertically) {
                Row(
                    Modifier
                        .weight(1f)
                        .fillMaxHeight()
                        .clickable(onClickLabel = "Posting day or remove") { onRow(index) }
                        .padding(start = 14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    val icon = row.option?.icon
                    if (icon != null) {
                        IconTile(icon, 28.dp, tint = row.option?.tint)
                    } else {
                        Box(Modifier.size(28.dp).clip(RoundedCornerShape(8.dp)).background(ink.copy(alpha = 0.14f)), contentAlignment = Alignment.Center) {
                            FinIcon("accounts", size = 16.dp, tint = ink)
                        }
                    }
                    Column {
                        Text(row.option?.label ?: "Account", color = ink, fontSize = 16.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
                        row.posts?.let { Text("Posts $it", color = ink.copy(alpha = 0.75f), fontSize = 12.sp) }
                    }
                }
                if (row.rest) {
                    Text("the rest · ", color = ink.copy(alpha = 0.75f), fontSize = 14.sp)
                    Text(formatMoney(row.amount, books.grouping), color = ink, fontFamily = FigureFont, fontSize = 17.sp, fontWeight = FontWeight.Bold)
                } else {
                    Column(
                        Modifier
                            .clip(RoundedCornerShape(8.dp))
                            .clickable(onClickLabel = "Type the amount for ${row.option?.label ?: "this account"}") { onShare(index) }
                            .padding(horizontal = 6.dp, vertical = 4.dp),
                        horizontalAlignment = Alignment.End,
                    ) {
                        Text(
                            if (row.amount.isEmpty()) "Amount" else formatMoney(row.amount, books.grouping),
                            color = if (row.amount.isEmpty()) ink.copy(alpha = 0.6f) else ink,
                            fontFamily = FigureFont,
                            fontSize = 17.sp,
                            fontWeight = FontWeight.Bold,
                        )
                        Box(Modifier.width(48.dp).height(2.5.dp).clip(RoundedCornerShape(2.dp)).background(if (row.active) ink else androidx.compose.ui.graphics.Color.Transparent))
                    }
                }
            }
            if (index < rows.lastIndex) Box(Modifier.padding(start = 54.dp).fillMaxWidth().height(1.dp).background(ink.copy(alpha = 0.18f)))
        }
        Row(
            Modifier.clip(RoundedCornerShape(10.dp)).clickable(onClick = onAnother).padding(horizontal = 14.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            FinIcon("plus", size = 16.dp, tint = ink.copy(alpha = 0.8f))
            Spacer(Modifier.width(6.dp))
            Text("Another account", color = ink.copy(alpha = 0.8f), fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
        }
    }
}

/** An account (or a chosen category) as a tonal tile: its mark, the side's name small, what was chosen, a chevron. */
@Composable
private fun EntryTile(label: String, option: app.finode.api.PickOption?, group: String?, paint: KindPaint, fill: androidx.compose.ui.graphics.Color, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().height(56.dp).clip(RoundedCornerShape(18.dp)).background(fill).clickable(onClickLabel = label, onClick = onClick).padding(horizontal = 14.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        val icon = option?.icon
        if (icon != null) {
            IconTile(icon, 32.dp, tint = option?.tint)
        } else {
            Box(Modifier.size(32.dp).clip(RoundedCornerShape(9.dp)).background(paint.ink.copy(alpha = 0.14f)), contentAlignment = Alignment.Center) {
                FinIcon(if (group == "People") "user" else "accounts", size = 18.dp, tint = paint.ink)
            }
        }
        Column(Modifier.weight(1f)) {
            Text(label, color = paint.ink.copy(alpha = 0.8f), fontSize = 12.sp)
            Text(option?.label ?: "Choose", color = if (option == null) paint.ink.copy(alpha = 0.62f) else paint.ink, fontSize = 16.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
        }
        FinIcon("chevron-right", size = 18.dp, tint = paint.ink.copy(alpha = 0.8f))
    }
}

/** The category: optional, so while it is left out the tile is dashed and says "Later is fine". Spending names it
 * an envelope (envelopes are the spending categories, 2026-12-17); income keeps "Category". */
@Composable
private fun CategoryTile(option: app.finode.api.PickOption?, paint: KindPaint, fill: androidx.compose.ui.graphics.Color, word: String, onClick: () -> Unit) {
    if (option != null) {
        EntryTile(word, option, null, paint, fill, onClick)
        return
    }
    val ink = paint.ink
    Row(
        Modifier
            .fillMaxWidth()
            .height(56.dp)
            .clip(RoundedCornerShape(18.dp))
            .drawBehind {
                drawRoundRect(
                    color = ink.copy(alpha = 0.6f),
                    cornerRadius = androidx.compose.ui.geometry.CornerRadius(18.dp.toPx()),
                    style = androidx.compose.ui.graphics.drawscope.Stroke(
                        width = 1.2.dp.toPx(),
                        pathEffect = androidx.compose.ui.graphics.PathEffect.dashPathEffect(floatArrayOf(10f, 10f)),
                    ),
                )
            }
            .clickable(onClickLabel = "$word, optional", onClick = onClick)
            .padding(horizontal = 14.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Box(Modifier.size(32.dp).clip(CircleShape).background(ink.copy(alpha = 0.14f)), contentAlignment = Alignment.Center) {
            FinIcon("plus", size = 18.dp, tint = ink)
        }
        Column(Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(word, color = ink.copy(alpha = 0.8f), fontSize = 12.sp)
                Spacer(Modifier.width(6.dp))
                Text("optional", color = ink, fontSize = 10.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.clip(CircleShape).background(ink.copy(alpha = 0.16f)).padding(horizontal = 6.dp, vertical = 1.dp))
            }
            Text("Later is fine", color = ink.copy(alpha = 0.8f), fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
        }
        FinIcon("chevron-right", size = 18.dp, tint = ink.copy(alpha = 0.8f))
    }
}

/** A split or a shared bill: the tile says so and opens More, where it is set. */
@Composable
private fun MoreTile(text: String, paint: KindPaint, fill: androidx.compose.ui.graphics.Color, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().height(56.dp).clip(RoundedCornerShape(18.dp)).background(fill).clickable(onClick = onClick).padding(horizontal = 14.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(text, color = paint.ink, fontSize = 16.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
        FinIcon("chevron-right", size = 18.dp, tint = paint.ink)
    }
}

/** An outlined chip on the page: Split, Note, More; filled when it holds something. */
@Composable
private fun PageChip(label: String, icon: String, on: Boolean, paint: KindPaint, onClick: () -> Unit) {
    Row(
        Modifier
            .clip(RoundedCornerShape(10.dp))
            .background(if (on) paint.ink.copy(alpha = 0.2f) else androidx.compose.ui.graphics.Color.Transparent)
            .border(1.dp, paint.ink.copy(alpha = 0.6f), RoundedCornerShape(10.dp))
            .clickable(onClickLabel = label, onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 7.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        FinIcon(icon, size = 16.dp, tint = paint.ink)
        Spacer(Modifier.width(6.dp))
        Text(label, color = paint.ink, fontSize = 14.sp, fontWeight = FontWeight.Medium)
    }
}

/** The keypad of rounded tonal keys (Material 3 Expressive), on the page's colour. */
@Composable
private fun TonalKeypad(amount: String, paint: KindPaint, onChange: (String) -> Unit) {
    val haptics = LocalHapticFeedback.current
    val rows = listOf(listOf("1", "2", "3"), listOf("4", "5", "6"), listOf("7", "8", "9"), listOf(".", "0", "⌫"))
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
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
                            .height(50.dp)
                            .clip(RoundedCornerShape(18.dp))
                            .background(paint.ink.copy(alpha = 0.14f))
                            .clickable {
                                haptics.performHapticFeedback(HapticFeedbackType.SegmentTick)
                                onChange(press(amount, key))
                            }
                            .semantics { contentDescription = label },
                        contentAlignment = Alignment.Center,
                    ) {
                        if (key == "⌫") FinIcon("backspace", size = 24.dp, tint = paint.ink)
                        else Text(key, color = paint.ink, fontSize = 26.sp, fontWeight = FontWeight.Medium, fontFamily = FigureFont)
                    }
                }
            }
        }
    }
}
