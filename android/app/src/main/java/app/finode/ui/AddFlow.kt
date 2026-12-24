package app.finode.ui


import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.entry.Kind
import app.finode.money.cleanAmount
import app.finode.money.formatMoney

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

/** The Add page (2026-12-13, the owner's choice): the whole screen in the kind's colour. Close and the kind (a menu) at
 * the top left, the date at the right; the amount large, with the payee under it once there is one; the card of accounts,
 * category and envelope (2026-12-24, ui/EntryCard.kt); the chips, + Payee first; the tag row; a keypad of rounded tonal
 * keys; and the big pill "Save expense". */
@Composable
internal fun BoldEntryPage(
    paint: KindPaint,
    kind: Kind,
    amount: String,
    /** Whether the keypad types into the amount, and not into a row of the card. */
    typing: Boolean,
    payee: String,
    dateLabel: String,
    books: Books,
    modifier: Modifier,
    /** Many rows on the card: the amount and the keypad give them room. */
    dense: Boolean,
    card: @Composable () -> Unit,
    chips: @Composable () -> Unit,
    /** The tag row (2026-12-14), right above the keypad. */
    tagRow: @Composable () -> Unit,
    /** What the keypad types into: the amount, or a row's part of it. */
    keypadAmount: String,
    problem: String?,
    saving: Boolean,
    saveLabel: String,
    onClose: () -> Unit,
    onKind: (Kind) -> Unit,
    onDate: () -> Unit,
    onPayee: () -> Unit,
    onKeypad: (String) -> Unit,
    /** The amount tapped: the keypad goes back to it. */
    onAmountTap: () -> Unit,
    onSave: () -> Unit,
) {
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
        BoxWithConstraints(Modifier.weight(1f).padding(horizontal = 16.dp)) {
            // The amount sits midway above the card; a card longer than the screen scrolls with it.
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).heightIn(min = maxHeight), verticalArrangement = Arrangement.SpaceBetween) {
                Spacer(Modifier.height(4.dp))
                Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
                    Figure(amount, typing, dense, paint, books, onAmountTap)
                    // No line waits for a payee: it is here once there is one.
                    if (payee.isNotEmpty()) {
                        Text(
                            payee,
                            color = paint.ink,
                            fontSize = 18.sp,
                            fontWeight = FontWeight.Medium,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.clip(RoundedCornerShape(12.dp)).clickable(onClickLabel = "Change the payee", onClick = onPayee).padding(horizontal = 12.dp, vertical = 4.dp),
                        )
                    }
                }
                Box(Modifier.padding(vertical = 8.dp)) { card() }
            }
        }
        Column(Modifier.padding(horizontal = 16.dp).padding(bottom = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) { chips() }
            tagRow()
            TonalKeypad(keypadAmount, paint, if (dense) 42.dp else 50.dp, onKeypad)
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

/** The amount, large, with the cursor beside it while the keypad types into it. */
@Composable
private fun Figure(amount: String, typing: Boolean, dense: Boolean, paint: KindPaint, books: Books, onTap: () -> Unit) {
    val size = if (amount.length > 9) 48 else if (dense) 56 else 76
    Row(
        Modifier
            .clip(RoundedCornerShape(16.dp))
            .clickable(onClickLabel = "Type the amount", onClick = onTap)
            .semantics { contentDescription = "Amount " + typedFigure(amount, books) },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (books.currency == "INR") {
            Text("₹", color = paint.ink, fontFamily = FigureFont, fontSize = (size * 0.4f).sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(end = 2.dp, bottom = (size * 0.2f).dp))
        }
        Text(
            typedFigure(amount, books),
            color = if (amount.isEmpty()) paint.faint else paint.ink,
            fontFamily = FigureFont,
            fontSize = size.sp,
            fontWeight = FontWeight.Bold,
            maxLines = 1,
            softWrap = false,
        )
        val cursor = if (typing) paint.ink.copy(alpha = 0.7f) else Color.Transparent
        Box(Modifier.padding(start = 3.dp).width(3.dp).height((size * 0.84f).dp).clip(RoundedCornerShape(2.dp)).background(cursor))
    }
}

/** Who shares the entry, on a card of its own under it: "Asha and Ravi owe ₹2,000". A tap changes it. */
@Composable
internal fun WithCard(says: String, quiet: String?, paint: KindPaint, onClick: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(24.dp))
            .background(paint.field)
            .clickable(onClickLabel = "Change who shares it", onClick = onClick)
            .heightIn(min = 48.dp)
            .padding(horizontal = 14.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Text("With", color = paint.muted, fontSize = 13.sp)
        Box(Modifier.size(30.dp).clip(CircleShape).background(paint.field), contentAlignment = Alignment.Center) { FinIcon("user", size = 16.dp, tint = paint.ink) }
        Column(Modifier.weight(1f)) {
            Text(says, color = paint.ink, fontSize = 15.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
            quiet?.let { Text(it, color = paint.muted, fontSize = 12.sp) }
        }
        FinIcon("chevron-right", size = 18.dp, tint = paint.muted)
    }
}

/** An outlined chip on the page: + Payee, Split, Note, More; filled when it holds something. */
@Composable
internal fun PageChip(label: String, icon: String, on: Boolean, paint: KindPaint, onClick: () -> Unit) {
    Row(
        Modifier
            .clip(RoundedCornerShape(10.dp))
            .background(if (on) paint.ink.copy(alpha = 0.2f) else Color.Transparent)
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
internal fun TonalKeypad(amount: String, paint: KindPaint, keyHeight: Dp = 50.dp, onChange: (String) -> Unit) {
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
                            .height(keyHeight)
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
