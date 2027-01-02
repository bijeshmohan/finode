package app.finode.ui.entry

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ElevatedSuggestionChip
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.HorizontalFloatingToolbar
import androidx.compose.material3.IconButton
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.MediumFloatingActionButton
import androidx.compose.material3.SuggestionChip
import androidx.compose.material3.SuggestionChipDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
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
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import app.finode.data.api.PickOption
import app.finode.entry.Kind
import app.finode.money.formatMoney
import app.finode.ui.accounts.TypeIcon
import app.finode.ui.components.AmountField
import app.finode.ui.components.Books
import app.finode.ui.components.Done
import app.finode.ui.components.FigureFont
import app.finode.ui.components.FinIcon
import app.finode.ui.components.KindToggle
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Saving
import app.finode.ui.components.isDarkLook
import app.finode.ui.components.kindDot

/** The kind's glyph on its round mark (shared/icons/icons.json). */
private val Kind.glyph: String
    get() = when (this) {
        Kind.EXPENSE -> "money-out"
        Kind.INCOME -> "money-in"
        Kind.TRANSFER -> "between"
    }

/** The + on every page: straight to a new entry, which starts as an expense (the owner's choice, 2027-01-02, in place of
 * the menu of kinds); its page has the switch for the others. */
@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
fun AddButton(onAdd: () -> Unit) {
    val t = LocalTokens.current
    MediumFloatingActionButton(onClick = onAdd, containerColor = t.text, contentColor = t.onInk) {
        FinIcon("plus", size = 28.dp, tint = t.onInk, label = "New transaction")
    }
}

/** The amount as typed, grouped, with what was typed after the point kept as it is. */
internal fun typedFigure(amount: String, books: Books): String {
    if (amount.isEmpty()) return "0"
    val whole = amount.substringBefore(".")
    val grouped = formatMoney(whole.ifEmpty { "0" }, books.grouping)
    return if ("." in amount) grouped + "." + amount.substringAfter(".") else grouped
}

private val SWITCH = listOf(Kind.INCOME, Kind.EXPENSE, Kind.TRANSFER)

/** Something an entry may also say, on the toolbar or in its "…" menu. */
internal data class MenuLine(val label: String, val icon: String, val onClick: () -> Unit)

/** The record page (2026-12-25, the owner's choice, the plain form, project files record-page-slip/), Google's full-screen
 * form in the app's own colours: Close and Save at the top, and under them the switch for the kind, words alone in the
 * owner's order (2027-01-02); the [amount] large, with [payee] right under it; then the [cards] of labelled rows. What the
 * entry does not say yet waits on Material's floating toolbar: [tools], and the rest behind "…" ([menu]); while the amount
 * is typed the [usual] accounts stand there instead. */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalMaterial3ExpressiveApi::class)
@Composable
internal fun FormPage(
    kind: Kind,
    modifier: Modifier,
    saving: Boolean,
    problem: String?,
    /** Nothing waits while the payee is typed. */
    quiet: Boolean,
    tools: List<MenuLine>,
    menu: List<MenuLine>,
    onClose: () -> Unit,
    onKind: (Kind) -> Unit,
    onSave: () -> Unit,
    usual: (@Composable (Modifier) -> Unit)?,
    amount: @Composable (room: Dp) -> Unit,
    payee: @Composable () -> Unit,
    cards: @Composable () -> Unit,
) {
    val t = LocalTokens.current
    val scroll = rememberScrollState()
    Column(Modifier.fillMaxSize().background(t.bg).then(modifier).imePadding()) {
        TopAppBar(
            title = {},
            navigationIcon = { IconButton(onClick = onClose) { FinIcon("close", size = 24.dp, tint = t.text, label = "Close") } },
            actions = { Button(enabled = !saving, onClick = onSave, modifier = Modifier.padding(end = 12.dp)) { Text(if (saving) "Saving…" else "Save") } },
            windowInsets = WindowInsets(0),
            colors = TopAppBarDefaults.topAppBarColors(containerColor = t.bg),
        )
        BoxWithConstraints(Modifier.weight(1f)) {
            val room = maxWidth - 32.dp
            Column(
                // The last row scrolls clear of the toolbar over it.
                Modifier.fillMaxSize().verticalScroll(scroll).padding(horizontal = 16.dp).padding(bottom = 96.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                KindToggle(SWITCH.map { it.key to it.label }, kind.key) { key -> onKind(SWITCH.first { it.key == key }) }
                Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
                    amount(room)
                    payee()
                }
                problem?.let {
                    LaunchedEffect(it) { scroll.animateScrollTo(0) }
                    Text(
                        it,
                        color = t.danger,
                        style = MaterialTheme.typography.bodyMedium,
                        fontWeight = FontWeight.SemiBold,
                        textAlign = TextAlign.Center,
                        modifier = Modifier.fillMaxWidth().semantics { liveRegion = LiveRegionMode.Polite },
                    )
                }
                cards()
            }
            if (usual != null) {
                usual(Modifier.align(Alignment.BottomCenter))
            } else if (!quiet && (tools.isNotEmpty() || menu.isNotEmpty())) {
                HorizontalFloatingToolbar(
                    expanded = true,
                    modifier = Modifier.align(Alignment.BottomCenter).padding(bottom = 16.dp).semantics { contentDescription = "Add to this entry" },
                ) {
                    tools.forEach { tool ->
                        IconButton(onClick = tool.onClick) { FinIcon(tool.icon, size = 24.dp, tint = LocalContentColor.current, label = tool.label) }
                    }
                    if (menu.isNotEmpty()) MoreMenu(menu)
                }
            }
        }
    }
}

/** The kind's round mark. */
@Composable
internal fun KindDot(kind: Kind, size: Dp = 24.dp) {
    val paint = kindDot(kind, isDarkLook())
    Box(Modifier.size(size).clip(CircleShape).background(paint.dot), contentAlignment = Alignment.Center) {
        FinIcon(kind.glyph, size = size * 0.6f, tint = paint.ink)
    }
}

/** The accounts usually picked ([usual]), a tap each, and the whole list behind All: over the number pad while the amount
 * is typed, since an account is what comes next (the owner's choice, 2027-01-02). None is chosen for the person. */
@Composable
internal fun UsualAccountsRow(usual: List<PickOption>, modifier: Modifier, onPick: (String) -> Unit, onAll: () -> Unit) {
    val t = LocalTokens.current
    val colors = SuggestionChipDefaults.elevatedSuggestionChipColors(containerColor = t.surface, labelColor = t.text)
    Row(modifier.fillMaxWidth().background(t.bg).padding(horizontal = 16.dp, vertical = 4.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(Modifier.weight(1f, fill = false).horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            usual.forEach { account ->
                ElevatedSuggestionChip(
                    onClick = { onPick(account.id) },
                    label = { Text(account.label) },
                    icon = { TypeIcon(account.icon ?: "landmark", account.budget, size = 18.dp) },
                    colors = colors,
                )
            }
        }
        ElevatedSuggestionChip(onClick = onAll, label = { Text("All") }, colors = colors, modifier = Modifier.semantics { contentDescription = "All accounts" })
    }
}

/** "…": what few entries say, a line each. */
@Composable
private fun MoreMenu(lines: List<MenuLine>) {
    var open by remember { mutableStateOf(false) }
    Box {
        IconButton(onClick = { open = true }) { FinIcon("more", size = 24.dp, tint = LocalContentColor.current, label = "More") }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            lines.forEach { line ->
                DropdownMenuItem(
                    text = { Text(line.label) },
                    leadingIcon = { FinIcon(line.icon, size = 20.dp) },
                    onClick = {
                        open = false
                        line.onClick()
                    },
                )
            }
        }
    }
}

/** The amount, large, typed on the phone's number pad; a tap anywhere on it brings the pad back. */
@Composable
internal fun Figure(amount: String, onChange: (String) -> Unit, dense: Boolean, room: Dp, books: Books, wanted: Boolean, onFocus: () -> Unit, onLeave: () -> Unit, onNext: (() -> Unit)?) {
    val t = LocalTokens.current
    val density = LocalDensity.current
    val figure = typedFigure(amount, books)
    // As large as its digits leave room for, whatever the phone's text size; a comma or a point is under half a digit wide.
    val digits = figure.sumOf { if (it.isDigit()) 1.0 else 0.4 }.toFloat()
    val size = minOf(if (dense) 48f else 64f, (room.value - 14) / (0.68f * digits + 0.3f))
    fun Float.text() = with(density) { this@text.dp.toSp() }
    Row(verticalAlignment = Alignment.CenterVertically) {
        if (books.currency == "INR") {
            Text("₹", color = t.muted, fontFamily = FigureFont, fontSize = (size * 0.4f).text(), fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(end = 2.dp, bottom = (size * 0.3f).dp).clearAndSetSemantics {})
        }
        AmountField(
            amount,
            onChange,
            books,
            placeholder = "0",
            label = "Amount",
            style = TextStyle(color = t.text, fontFamily = FigureFont, fontFeatureSettings = "tnum", fontSize = size.text(), fontWeight = FontWeight.Bold),
            wanted = wanted,
            onFocus = onFocus,
            onLeave = onLeave,
            onNext = onNext,
        )
    }
}

/** The payee has one place, right under the amount (the owner's choice, 2026-12-24): + Payee, which turns into the field,
 * which turns into the name; a tap changes it. */
@Composable
internal fun PayeeLine(
    payee: String,
    naming: Boolean,
    dense: Boolean,
    /** The names paid before as they are typed, or after an "@" the contacts, each with what taking it does. */
    suggested: List<Pair<String, () -> Unit>>,
    onOpen: () -> Unit,
    onType: (String) -> Unit,
    onDone: () -> Unit,
) {
    val t = LocalTokens.current
    when {
        naming -> PayeeField(payee, suggested, onType, onDone)
        payee.isEmpty() -> FilledTonalButton(
            onClick = onOpen,
            shape = RoundedCornerShape(12.dp),
            colors = ButtonDefaults.filledTonalButtonColors(containerColor = t.container, contentColor = t.text),
            contentPadding = PaddingValues(start = 12.dp, end = 16.dp),
            modifier = Modifier.height(if (dense) 32.dp else 40.dp).semantics { contentDescription = "Add a payee" },
        ) {
            FinIcon("plus", size = 18.dp, tint = t.text)
            Spacer(Modifier.width(6.dp))
            Text("Payee", style = MaterialTheme.typography.titleSmall)
        }
        else -> Text(
            payee,
            color = t.text,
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
private fun PayeeField(payee: String, suggested: List<Pair<String, () -> Unit>>, onType: (String) -> Unit, onDone: () -> Unit) {
    val t = LocalTokens.current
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
                colors = SuggestionChipDefaults.suggestionChipColors(containerColor = t.container, labelColor = t.text),
                border = null,
            )
        }
    }
}

/** What else was said, in quiet text under the payee: a tap changes it. */
@Composable
internal fun QuietLine(text: String, icon: String, modifier: Modifier = Modifier, action: String = "Change", onClick: () -> Unit) {
    val t = LocalTokens.current
    Row(
        modifier.clip(RoundedCornerShape(8.dp)).clickable(onClickLabel = action, onClick = onClick).heightIn(min = 30.dp).padding(horizontal = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        FinIcon(icon, size = 16.dp, tint = t.muted)
        Text(text, color = t.muted, style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}
