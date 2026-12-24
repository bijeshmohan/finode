package app.finode.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.waitForUpOrCancellation
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.FloatingActionButtonMenu
import androidx.compose.material3.FloatingActionButtonMenuItem
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SuggestionChip
import androidx.compose.material3.SuggestionChipDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.material3.ToggleFloatingActionButton
import androidx.compose.material3.ToggleFloatingActionButtonDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.PointerEventTimeoutCancellationException
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.onLongClick
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.entry.Kind
import app.finode.money.cleanAmount
import app.finode.money.formatMoney

/** The kind's glyph in the + menu (components/icons.json). */
internal val Kind.glyph: String
    get() = when (this) {
        Kind.EXPENSE -> "money-out"
        Kind.INCOME -> "money-in"
        Kind.TRANSFER -> "between"
    }

/** The + on every page (2026-12-24, Material's FAB menu, in place of a sheet): it opens Income, Transfer and Expense right
 * above it, Expense nearest the thumb, and a pick opens the Add page in that kind's colour. Holding it goes straight to
 * Expense. */
@Composable
fun AddMenu(modifier: Modifier = Modifier, onPick: (Kind) -> Unit) {
    val t = LocalTokens.current
    val haptics = LocalHapticFeedback.current
    var open by remember { mutableStateOf(false) }
    val pick by rememberUpdatedState(onPick)
    // Registered as the menu opens, so that Back closes it before the page under it.
    if (open) BackHandler { open = false }
    FloatingActionButtonMenu(
        expanded = open,
        modifier = modifier,
        button = {
            ToggleFloatingActionButton(
                checked = open,
                onCheckedChange = { open = it },
                modifier = Modifier
                    .semantics {
                        stateDescription = if (open) "Open" else "Closed"
                        onLongClick("Add an expense") {
                            pick(Kind.EXPENSE)
                            true
                        }
                    }
                    .onHold {
                        haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                        pick(Kind.EXPENSE)
                    },
                containerColor = ToggleFloatingActionButtonDefaults.containerColor(t.text, t.text),
                containerSize = ToggleFloatingActionButtonDefaults.containerSizeMedium(),
                containerCornerRadius = ToggleFloatingActionButtonDefaults.containerCornerRadiusMedium(),
            ) {
                val closing = checkedProgress > 0.5f
                FinIcon(if (closing) "close" else "plus", size = if (closing) 20.dp else 28.dp, tint = t.onInk, label = if (open) "Close" else "New transaction")
            }
        },
    ) {
        listOf(Kind.INCOME, Kind.TRANSFER, Kind.EXPENSE).forEach { kind ->
            FloatingActionButtonMenuItem(
                onClick = {
                    open = false
                    onPick(kind)
                },
                text = { Text(kind.label) },
                icon = { FinIcon(kind.glyph) },
            )
        }
    }
}

/** A press that lasts, seen before the button under it sees the finger lift, so that lifting is not a tap. Material's
 * toggling button has no long press of its own. */
private fun Modifier.onHold(held: () -> Unit): Modifier = pointerInput(Unit) {
    awaitEachGesture {
        awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
        try {
            withTimeout(viewConfiguration.longPressTimeoutMillis) { waitForUpOrCancellation(PointerEventPass.Initial) }
        } catch (_: PointerEventTimeoutCancellationException) {
            held()
            do {
                val event = awaitPointerEvent(PointerEventPass.Initial)
                event.changes.forEach { it.consume() }
            } while (event.changes.any { it.pressed })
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

/** One line of the page's "…" menu; [on]: ticked, for what is simply on or off. */
internal data class MenuLine(val label: String, val icon: String, val on: Boolean = false, val onClick: () -> Unit)

/** The Add page (2026-12-13, the owner's choice): the whole screen in the kind's colour, and quiet (2026-12-24, project
 * files record-page-payee/). Close, the kind (a menu) and the date at the top; the amount large, with [payee] right under
 * it; the [rows] of accounts, category and envelope (ui/EntryCard.kt); finode's keypad; and at the bottom "…", a menu with
 * all an entry may also say, beside Save. While the payee is typed the phone's keyboard takes the place of what is below. */
@Composable
internal fun BoldEntryPage(
    paint: KindPaint,
    kind: Kind,
    amount: String,
    /** Whether the keypad types into the amount, and not into a row. */
    typing: Boolean,
    /** The payee is being typed. */
    naming: Boolean,
    dateLabel: String,
    books: Books,
    modifier: Modifier,
    /** Many rows: the amount and the keypad give them room. */
    dense: Boolean,
    payee: @Composable () -> Unit,
    rows: @Composable () -> Unit,
    /** The tag row (2026-12-14), right above the keypad, once Tags is picked in the menu. */
    tagRow: (@Composable () -> Unit)?,
    /** What the keypad types into: the amount, or a row's part of it. */
    keypadAmount: String,
    problem: String?,
    saving: Boolean,
    saveLabel: String,
    menu: List<MenuLine>,
    onClose: () -> Unit,
    onKind: (Kind) -> Unit,
    onDate: () -> Unit,
    onKeypad: (String) -> Unit,
    /** The amount tapped: the keypad goes back to it. */
    onAmountTap: () -> Unit,
    onSave: () -> Unit,
) {
    Column(Modifier.fillMaxSize().background(paint.page).then(modifier).imePadding()) {
        Row(Modifier.fillMaxWidth().padding(start = 4.dp, end = 4.dp, top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = onClose) { FinIcon("close", size = 24.dp, tint = paint.ink, label = "Close") }
            KindMenu(kind, paint, onKind)
            Spacer(Modifier.weight(1f))
            TextButton(onClick = onDate, modifier = Modifier.semantics { contentDescription = "Date: $dateLabel" }) {
                Text(dateLabel, color = paint.ink, style = MaterialTheme.typography.titleMedium)
            }
        }
        BoxWithConstraints(Modifier.weight(1f).padding(horizontal = 16.dp)) {
            // The amount sits midway above the rows; more than the screen holds scrolls with it.
            Column(
                Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).heightIn(min = maxHeight),
                verticalArrangement = if (naming) Arrangement.Center else Arrangement.SpaceBetween,
            ) {
                if (!naming) Spacer(Modifier.height(4.dp))
                Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
                    Figure(amount, typing, dense, this@BoxWithConstraints.maxWidth, paint, books, onAmountTap)
                    payee()
                }
                if (!naming) Box(Modifier.padding(vertical = 8.dp)) { rows() }
            }
        }
        if (naming) return@Column
        Column(Modifier.padding(horizontal = 16.dp).padding(bottom = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            tagRow?.invoke()
            TonalKeypad(keypadAmount, paint, if (dense) 42.dp else 50.dp, bare = true, onChange = onKeypad)
            problem?.let {
                Text(it, color = paint.ink, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyMedium, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth())
            }
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                MoreMenu(menu, paint)
                Button(
                    enabled = !saving,
                    colors = ButtonDefaults.buttonColors(containerColor = paint.button, contentColor = paint.buttonInk),
                    shape = RoundedCornerShape(18.dp),
                    modifier = Modifier.weight(1f).height(56.dp),
                    onClick = onSave,
                ) { Text(if (saving) "Saving…" else saveLabel, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold) }
            }
        }
    }
}

/** The kind, plain text with its arrow: a menu of the three. */
@Composable
private fun KindMenu(kind: Kind, paint: KindPaint, onKind: (Kind) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        TextButton(onClick = { open = true }, modifier = Modifier.semantics { contentDescription = "Kind: ${kind.label}" }, contentPadding = PaddingValues(horizontal = 8.dp)) {
            Text(kind.label, color = paint.ink, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.width(4.dp))
            FinIcon("caret", size = 20.dp, tint = paint.ink)
        }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            listOf(Kind.INCOME, Kind.TRANSFER, Kind.EXPENSE).forEach { k ->
                DropdownMenuItem(
                    text = { Text(k.label) },
                    leadingIcon = { FinIcon(k.glyph, size = 20.dp) },
                    onClick = {
                        open = false
                        onKind(k)
                    },
                )
            }
        }
    }
}

/** "…": everything an entry may also say, a line each. */
@Composable
private fun MoreMenu(lines: List<MenuLine>, paint: KindPaint) {
    var open by remember { mutableStateOf(false) }
    Box {
        FilledTonalIconButton(
            onClick = { open = true },
            shape = RoundedCornerShape(18.dp),
            colors = IconButtonDefaults.filledTonalIconButtonColors(containerColor = paint.field, contentColor = paint.ink),
            modifier = Modifier.size(56.dp),
        ) { FinIcon("more", size = 24.dp, tint = paint.ink, label = "More") }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            lines.forEach { line ->
                DropdownMenuItem(
                    text = { Text(line.label) },
                    leadingIcon = { FinIcon(line.icon, size = 20.dp) },
                    trailingIcon = if (line.on) ({ FinIcon("check", size = 20.dp, label = "On") }) else null,
                    onClick = {
                        open = false
                        line.onClick()
                    },
                )
            }
        }
    }
}

/** The amount, large, with the cursor beside it while the keypad types into it. */
@Composable
private fun Figure(amount: String, typing: Boolean, dense: Boolean, room: Dp, paint: KindPaint, books: Books, onTap: () -> Unit) {
    val density = LocalDensity.current
    val figure = typedFigure(amount, books)
    // As large as its digits leave room for, whatever the phone's text size; a comma or a point is under half a digit wide.
    val digits = figure.sumOf { if (it.isDigit()) 1.0 else 0.4 }.toFloat()
    val size = minOf(if (dense) 56f else 84f, (room.value - 14) / (0.68f * digits + 0.3f))
    fun Float.text() = with(density) { this@text.dp.toSp() }
    Row(
        Modifier
            .clip(RoundedCornerShape(16.dp))
            .clickable(onClickLabel = "Type the amount", onClick = onTap)
            .semantics { contentDescription = "Amount $figure" },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (books.currency == "INR") {
            Text("₹", color = paint.ink, fontFamily = FigureFont, fontSize = (size * 0.4f).text(), fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(end = 2.dp, bottom = (size * 0.3f).dp))
        }
        Text(
            figure,
            color = if (amount.isEmpty()) paint.faint else paint.ink,
            fontFamily = FigureFont,
            fontSize = size.text(),
            fontWeight = FontWeight.Bold,
            maxLines = 1,
            softWrap = false,
        )
        val cursor = if (typing) paint.ink.copy(alpha = 0.7f) else Color.Transparent
        Box(Modifier.padding(start = 3.dp).width(3.dp).height((size * 0.84f).dp).clip(RoundedCornerShape(2.dp)).background(cursor))
    }
}

/** The payee has one place, right under the amount (the owner's choice, 2026-12-24): + Payee, which turns into the field,
 * which turns into the name; a tap changes it. */
@Composable
internal fun PayeeLine(
    payee: String,
    naming: Boolean,
    dense: Boolean,
    paint: KindPaint,
    /** The names paid before as they are typed, or after an "@" the people, each with what taking it does. */
    suggested: List<Pair<String, () -> Unit>>,
    onOpen: () -> Unit,
    onType: (String) -> Unit,
    onDone: () -> Unit,
) {
    when {
        naming -> PayeeField(payee, paint, suggested, onType, onDone)
        payee.isEmpty() -> FilledTonalButton(
            onClick = onOpen,
            shape = RoundedCornerShape(12.dp),
            colors = ButtonDefaults.filledTonalButtonColors(containerColor = paint.field, contentColor = paint.ink),
            contentPadding = PaddingValues(start = 12.dp, end = 16.dp),
            modifier = Modifier.height(if (dense) 32.dp else 40.dp).semantics { contentDescription = "Add a payee" },
        ) {
            FinIcon("plus", size = 18.dp, tint = paint.ink)
            Spacer(Modifier.width(6.dp))
            Text("Payee", style = MaterialTheme.typography.titleSmall)
        }
        else -> Text(
            payee,
            color = paint.ink,
            style = if (dense) MaterialTheme.typography.titleMedium else MaterialTheme.typography.titleLarge,
            fontWeight = FontWeight.SemiBold,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.clip(RoundedCornerShape(12.dp)).clickable(onClickLabel = "Change the payee", onClick = onOpen).padding(horizontal = 12.dp, vertical = if (dense) 2.dp else 6.dp),
        )
    }
}

/** The payee being typed, where its name will stand. Leaving it any way at all closes it: Done, a name taken, Back, or the
 * keyboard put away. */
@Composable
private fun PayeeField(payee: String, paint: KindPaint, suggested: List<Pair<String, () -> Unit>>, onType: (String) -> Unit, onDone: () -> Unit) {
    val focus = remember { FocusRequester() }
    val done by rememberUpdatedState(onDone)
    LaunchedEffect(Unit) { focus.requestFocus() }
    BackHandler { onDone() }
    val keyboard = WindowInsets.ime.getBottom(LocalDensity.current) > 0
    var shown by remember { mutableStateOf(false) }
    LaunchedEffect(keyboard) {
        if (keyboard) shown = true else if (shown) done()
    }
    val words = MaterialTheme.typography.titleLarge.copy(textAlign = TextAlign.Center, fontWeight = FontWeight.SemiBold)
    TextField(
        value = payee,
        onValueChange = onType,
        placeholder = { Text("Payee", style = words, modifier = Modifier.fillMaxWidth()) },
        textStyle = words,
        singleLine = true,
        colors = TextFieldDefaults.colors(
            focusedContainerColor = Color.Transparent,
            unfocusedContainerColor = Color.Transparent,
            focusedIndicatorColor = Color.Transparent,
            unfocusedIndicatorColor = Color.Transparent,
        ),
        keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Words, imeAction = ImeAction.Done),
        keyboardActions = KeyboardActions(onDone = { onDone() }),
        modifier = Modifier.fillMaxWidth().focusRequester(focus).semantics { contentDescription = "Payee" },
    )
    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        suggested.forEach { (name, take) ->
            SuggestionChip(
                onClick = take,
                label = { Text(name) },
                colors = SuggestionChipDefaults.suggestionChipColors(containerColor = paint.field, labelColor = paint.ink),
                border = null,
            )
        }
    }
}

/** What else was said, in quiet text under the payee: a tap changes it. */
@Composable
internal fun QuietLine(text: String, icon: String, paint: KindPaint, modifier: Modifier = Modifier, action: String = "Change", onClick: () -> Unit) {
    Row(
        modifier.clip(RoundedCornerShape(8.dp)).clickable(onClickLabel = action, onClick = onClick).heightIn(min = 30.dp).padding(horizontal = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        FinIcon(icon, size = 16.dp, tint = paint.muted)
        Text(text, color = paint.muted, style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

/** The keypad of rounded tonal keys (Material 3 Expressive), on the page's colour; [bare] on the Add page, where only the
 * digits are drawn. */
@Composable
internal fun TonalKeypad(amount: String, paint: KindPaint, keyHeight: Dp = 50.dp, bare: Boolean = false, onChange: (String) -> Unit) {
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
                            .background(if (bare) Color.Transparent else paint.field)
                            .clickable {
                                haptics.performHapticFeedback(HapticFeedbackType.SegmentTick)
                                onChange(press(amount, key))
                            }
                            .semantics { contentDescription = label },
                        contentAlignment = Alignment.Center,
                    ) {
                        if (key == "⌫") FinIcon("backspace", size = 24.dp, tint = paint.ink)
                        else Text(key, color = paint.ink, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Medium, fontFamily = FigureFont)
                    }
                }
            }
        }
    }
}
