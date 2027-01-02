package app.finode.ui.entry

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.IconButton
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.MediumFloatingActionButton
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import app.finode.entry.Kind
import app.finode.money.formatMoney
import app.finode.ui.components.AmountField
import app.finode.ui.components.Books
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

/** Something few entries need, in the "…" menu. */
internal data class MenuLine(val label: String, val icon: String, val onClick: () -> Unit)

/** The record page (2026-12-25, the owner's choice, the plain form, project files record-page-slip/), Google's full-screen
 * form in the app's own colours: Close and Save at the top, and under them the switch for the kind, words alone in the
 * owner's order (2027-01-02); the [amount] large; then the [cards] of related rows. What few entries need is behind "…" at
 * the top ([menu]), which is there only when it has something. */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalMaterial3ExpressiveApi::class)
@Composable
internal fun FormPage(
    kind: Kind,
    modifier: Modifier,
    saving: Boolean,
    problem: String?,
    menu: List<MenuLine>,
    onClose: () -> Unit,
    onKind: (Kind) -> Unit,
    onSave: () -> Unit,
    amount: @Composable (room: Dp) -> Unit,
    cards: @Composable () -> Unit,
) {
    val t = LocalTokens.current
    val scroll = rememberScrollState()
    Column(Modifier.fillMaxSize().background(t.bg).then(modifier).imePadding()) {
        TopAppBar(
            title = {},
            navigationIcon = { IconButton(onClick = onClose) { FinIcon("close", size = 24.dp, tint = t.text, label = "Close") } },
            actions = {
                if (menu.isNotEmpty()) MoreMenu(menu)
                Button(enabled = !saving, onClick = onSave, modifier = Modifier.padding(end = 12.dp)) { Text(if (saving) "Saving…" else "Save") }
            },
            windowInsets = WindowInsets(0),
            colors = TopAppBarDefaults.topAppBarColors(containerColor = t.bg),
        )
        BoxWithConstraints(Modifier.weight(1f)) {
            val room = maxWidth - 32.dp
            Column(
                Modifier.fillMaxSize().verticalScroll(scroll).padding(horizontal = 16.dp).padding(bottom = 24.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                KindToggle(SWITCH.map { it.key to it.label }, kind.key) { key -> onKind(SWITCH.first { it.key == key }) }
                Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) { amount(room) }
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
internal fun Figure(amount: String, onChange: (String) -> Unit, dense: Boolean, room: Dp, books: Books, wanted: Boolean, onFocus: () -> Unit, onNext: (() -> Unit)?) {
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
            onNext = onNext,
        )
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
