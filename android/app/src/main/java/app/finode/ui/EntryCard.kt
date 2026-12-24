package app.finode.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.LocalMinimumInteractiveComponentSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import app.finode.api.PickGroup
import app.finode.api.PickOption
import app.finode.entry.CardLayout
import app.finode.entry.EntryCard
import app.finode.entry.Kind
import app.finode.entry.LaidRow
import app.finode.entry.Part
import app.finode.entry.Way
import app.finode.entry.categoryPart
import app.finode.entry.envelopeAfter
import app.finode.entry.groupOf
import app.finode.entry.optionOf
import app.finode.entry.partsShown
import app.finode.entry.side
import app.finode.money.Grouping
import app.finode.money.formatMoney
import app.finode.money.shortDate
import app.finode.money.withCurrency

/** The row the keypad types into; none: the amount. */
internal data class TypingRow(val part: Part, val id: String)

/** From this many rows the page draws them closer, so it still fits with its keypad. */
internal const val DENSE_CARD = 6

/** What the Add screen is about (2026-12-24, the owner's choice, the quiet page, project files record-page-payee/): the
 * accounts, the category and the envelope, a row each, in Material's segmented list; several of one part have an amount
 * each, typed on the page's keypad, and the last takes the rest. What the rows come to is entry/Card.kt's. */
@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
internal fun EntryCardView(
    card: EntryCard,
    laid: CardLayout,
    groups: List<PickGroup>,
    envelopes: List<PickOption>,
    books: Books,
    paint: KindPaint,
    typing: TypingRow?,
    onType: (TypingRow) -> Unit,
    onPick: (Part, LaidRow) -> Unit,
) {
    val money = { amount: String -> withCurrency(formatMoney(amount, books.grouping), books.currency) }
    val parts = partsShown(card.kind, laid)
    val count = parts.sumOf { laid.rows.getValue(it).size }
    var index = 0
    // Many rows are a little lower than Material's 48, so that they fit above the keypad.
    CompositionLocalProvider(LocalMinimumInteractiveComponentSize provides if (laid.count >= DENSE_CARD) 44.dp else 48.dp) {
        Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(ListItemDefaults.SegmentedGap)) {
            parts.forEach { part ->
                val rows = laid.rows.getValue(part)
                rows.forEachIndexed { i, row ->
                    Surface(
                        onClick = { onPick(part, row) },
                        shape = ListItemDefaults.segmentedShapes(index++, count).shape,
                        color = paint.field,
                        contentColor = paint.ink,
                    ) { EntryLine(card, laid, part, row, first = i == 0, several = rows.size > 1, groups, envelopes, books, paint, money, typing, onType) }
                }
                laid.over(part)?.let {
                    Text("${money(it)} over", color = paint.ink, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp))
                }
            }
        }
    }
}

@Composable
private fun EntryLine(
    card: EntryCard,
    laid: CardLayout,
    part: Part,
    row: LaidRow,
    first: Boolean,
    several: Boolean,
    groups: List<PickGroup>,
    envelopes: List<PickOption>,
    books: Books,
    paint: KindPaint,
    money: (String) -> String,
    typing: TypingRow?,
    onType: (TypingRow) -> Unit,
) {
    val title = side(card.kind, part).title
    val category = part == categoryPart(card.kind)
    val option = if (part == Part.ENVELOPES) envelopes.firstOrNull { it.id == row.choice } else optionOf(row.choice, groups)
    val name = option?.label ?: openWords(card.kind, laid, part, several)
    // Money coming in that no envelope was chosen for is in Unallocated: nothing is left to say.
    val settled = row.choice != null || (part == Part.ENVELOPES && laid.way == Way.INTO)
    // One row is the whole amount and says nothing of it, except where it covers only a part of the entry.
    val partly = row.choice != null && row.value.isNotEmpty() && formatMoney(row.value, Grouping.WESTERN) != formatMoney(card.total, Grouping.WESTERN)
    val figure = several || partly
    // Which way the money goes, where the account's name alone does not say it.
    val way = title.takeIf { first && row.choice != null && part != Part.ENVELOPES && !category && card.kind != Kind.EXPENSE }
    val after = if (part == Part.ENVELOPES && option != null) envelopeAfter(option.balance, row.value, back = laid.way == Way.INTO) else null
    val holds = after?.let { "${money(it.amount)} ${if (it.short) "short" else "left"}" }
    val holdsStyle = if (after?.short == true) SpanStyle(paint.ink, fontWeight = FontWeight.Bold) else SpanStyle(paint.muted)
    val small = MaterialTheme.typography.bodyMedium
    Row(
        Modifier.fillMaxWidth().heightIn(min = if (laid.count >= DENSE_CARD) 44.dp else 52.dp).padding(horizontal = 16.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Box(Modifier.size(28.dp), contentAlignment = Alignment.Center) { RowMark(category, part, option, groupOf(row.choice, groups), if (settled) paint.ink else paint.muted) }
        Text(
            buildAnnotatedString {
                way?.let { withStyle(SpanStyle(paint.muted)) { append("$it ") } }
                withStyle(SpanStyle(if (settled) paint.ink else paint.muted, fontWeight = if (settled) FontWeight.SemiBold else FontWeight.Medium)) { append(name) }
                if (figure && holds != null) withStyle(holdsStyle.copy(fontSize = small.fontSize)) { append("  $holds") }
                row.postsOn?.let { withStyle(SpanStyle(paint.muted, small.fontSize)) { append("  Posts ${shortDate(it, books.today)}") } }
            },
            style = MaterialTheme.typography.bodyLarge,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f).semantics { if (way == null && name != title) contentDescription = "$title: $name" },
        )
        when {
            !figure -> holds?.let { Text(buildAnnotatedString { withStyle(holdsStyle) { append(it) } }, style = small, maxLines = 1) }
            several && row.choice != null -> RowAmount(row, name, typing == TypingRow(part, row.id), paint, money) { onType(TypingRow(part, row.id)) }
            else -> Text(money(row.value), color = paint.ink, fontFamily = FigureFont, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.Bold, maxLines = 1)
        }
    }
}

/** What a row still open says: what goes there, or that nobody has taken what is left. */
private fun openWords(kind: Kind, laid: CardLayout, part: Part, several: Boolean): String = when {
    part == Part.ENVELOPES -> if (laid.way == Way.INTO) "Unallocated" else if (several) "No envelope" else "Envelope"
    part == categoryPart(kind) -> if (several) "No category" else "Category"
    kind == Kind.TRANSFER -> "${side(kind, part).title} account"
    else -> "Account"
}

/** A row's own amount: a tap gives it the keypad, and it is underlined while it has it. */
@Composable
private fun RowAmount(row: LaidRow, name: String, active: Boolean, paint: KindPaint, money: (String) -> String, onType: () -> Unit) {
    val words = if (row.value.isEmpty()) "Amount" else money(row.value)
    Box(
        Modifier
            .clip(RoundedCornerShape(8.dp))
            .clickable(onClickLabel = "Type the amount for $name", onClick = onType)
            .semantics(mergeDescendants = true) {
                contentDescription = "Amount for $name: ${if (row.value.isEmpty()) "none" else words}"
                selected = active
            }
            .heightIn(min = 40.dp),
        contentAlignment = Alignment.CenterEnd,
    ) {
        Text(
            words,
            color = if (row.value.isEmpty()) paint.faint else paint.ink,
            fontFamily = FigureFont,
            style = MaterialTheme.typography.bodyLarge,
            fontWeight = FontWeight.Bold,
            maxLines = 1,
            modifier = Modifier
                .drawBehind {
                    val line = 2.5.dp.toPx()
                    if (active) drawRect(paint.ink, Offset(0f, size.height - line), Size(size.width, line))
                }
                .padding(vertical = 4.dp),
        )
    }
}

/** What stands before a name: a category's own tile, an account type's sign, the one mark every envelope has; a plain sign
 * of what goes there while nothing is chosen. */
@Composable
private fun RowMark(category: Boolean, part: Part, option: PickOption?, group: String?, ink: Color) {
    val icon = option?.icon
    when {
        part == Part.ENVELOPES -> FinIcon("mail", size = 22.dp, tint = ink)
        category -> if (icon != null) IconTile(icon, 28.dp, option.tint) else FinIcon("tag", size = 22.dp, tint = ink)
        option == null -> FinIcon("wallet", size = 22.dp, tint = ink)
        group == "People" -> FinIcon("user", size = 22.dp, tint = ink)
        else -> TypeIcon(icon ?: "accounts", option.budget == true, size = 22.dp, tint = ink)
    }
}
