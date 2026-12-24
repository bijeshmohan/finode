package app.finode.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.zIndex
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
import androidx.compose.material3.MaterialTheme

/** The row the keypad types into; none: the amount. */
internal data class TypingRow(val part: Part, val id: String)

/** From this many rows the card draws them closer, so the page still fits with its keypad. */
internal const val DENSE_CARD = 5

/** The Add screen's card (2026-12-24, the owner's choice, project files record-page/): laid out like an entry's own page
 * (ui/Slip.kt). The accounts, the category and the envelope, a row each; several of one part have an amount each, typed
 * on the page's keypad, and the last takes the rest. What the rows come to is entry/Card.kt's. */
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
    onSwap: () -> Unit,
) {
    val dense = laid.count >= DENSE_CARD
    val height = if (dense) 38.dp else 48.dp
    val money = { amount: String -> withCurrency(formatMoney(amount, books.grouping), books.currency) }
    val parts = partsShown(card.kind, laid)
    Column(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(24.dp)).background(paint.field).padding(horizontal = 14.dp, vertical = if (dense) 2.dp else 4.dp),
    ) {
        parts.forEach { part ->
            if (part != parts.first()) Box(Modifier.fillMaxWidth().height(1.dp).background(paint.ink.copy(alpha = 0.18f)))
            Box(Modifier.zIndex(if (part == Part.FROM) 1f else 0f)) {
                PartRows(card, laid, part, groups, envelopes, books, paint, height, money, typing, onType, onPick)
                if (card.kind == Kind.TRANSFER && part == Part.FROM) SwapButton(paint, Modifier.align(Alignment.BottomEnd), onSwap)
            }
        }
    }
}

@Composable
private fun SwapButton(paint: KindPaint, modifier: Modifier, onSwap: () -> Unit) {
    Box(
        modifier
            .offset(x = (-30).dp, y = 18.dp)
            .size(36.dp)
            .clip(CircleShape)
            .background(paint.page)
            .border(1.dp, paint.ink.copy(alpha = 0.4f), CircleShape)
            .clickable(onClickLabel = "Swap", onClick = onSwap),
        contentAlignment = Alignment.Center,
    ) { FinIcon("swap", size = 18.dp, tint = paint.ink, label = "Swap") }
}

/** One part: its label in the quiet column, its rows beside it, and what they take beyond what there is. */
@Composable
private fun PartRows(
    card: EntryCard,
    laid: CardLayout,
    part: Part,
    groups: List<PickGroup>,
    envelopes: List<PickOption>,
    books: Books,
    paint: KindPaint,
    height: Dp,
    money: (String) -> String,
    typing: TypingRow?,
    onType: (TypingRow) -> Unit,
    onPick: (Part, LaidRow) -> Unit,
) {
    val title = side(card.kind, part).title
    val rows = laid.rows.getValue(part)
    val several = rows.size > 1
    // As wide as the longest label at the person's own text size.
    val column = with(LocalDensity.current) { 68.sp.toDp() }
    Row(Modifier.fillMaxWidth()) {
        Box(Modifier.width(column).heightIn(min = height), contentAlignment = Alignment.CenterStart) {
            Text(title, color = paint.muted, style = MaterialTheme.typography.bodyMedium)
        }
        Column(Modifier.weight(1f)) {
            rows.forEach { row ->
                val option = if (part == Part.ENVELOPES) envelopes.firstOrNull { it.id == row.choice } else optionOf(row.choice, groups)
                val name = option?.label ?: openWords(card.kind, laid, part, several)
                // One row is the whole amount and says nothing of it, except where it covers only a part of the entry.
                val partly = row.choice != null && row.value.isNotEmpty() &&
                    formatMoney(row.value, Grouping.WESTERN) != formatMoney(card.total, Grouping.WESTERN)
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(
                        Modifier
                            .weight(1f)
                            .clip(RoundedCornerShape(12.dp))
                            .clickable(onClickLabel = "Choose") { onPick(part, row) }
                            .semantics(mergeDescendants = true) { contentDescription = "$title: $name" }
                            .heightIn(min = height),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        RowMark(card.kind, laid, part, row, option, groupOf(row.choice, groups), paint, if (height < 44.dp) 26.dp else 30.dp)
                        RowWords(name, row, part, option, laid.way, books, paint, money)
                    }
                    when {
                        several && row.choice != null -> RowAmount(row, name, part != Part.ENVELOPES && row.rest, typing == TypingRow(part, row.id), paint, height, money) { onType(TypingRow(part, row.id)) }
                        several || partly -> Text(money(row.value), color = paint.ink, fontFamily = FigureFont, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.SemiBold, maxLines = 1)
                        else -> FinIcon("chevron-right", size = 18.dp, tint = paint.muted)
                    }
                }
            }
            laid.over(part)?.let {
                Text("${money(it)} over", color = paint.ink, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(bottom = 6.dp))
            }
        }
    }
}

/** What a row still open says: that it can be left out, or what nobody has taken yet. */
private fun openWords(kind: Kind, laid: CardLayout, part: Part, several: Boolean): String = when {
    part == Part.ENVELOPES && laid.way == Way.INTO -> "Unallocated"
    part != Part.ENVELOPES && part != categoryPart(kind) -> "Choose"
    several -> "None yet"
    else -> "Optional"
}

/** The name, with its few quiet words after it: what an envelope would hold, the day an account posts. */
@Composable
private fun RowWords(name: String, row: LaidRow, part: Part, option: PickOption?, way: Way?, books: Books, paint: KindPaint, money: (String) -> String) {
    val chosen = row.choice != null
    val after = if (part == Part.ENVELOPES && option != null) envelopeAfter(option.balance, row.value, back = way == Way.INTO) else null
    Text(
        buildAnnotatedString {
            withStyle(SpanStyle(color = if (chosen) paint.ink else paint.muted, fontWeight = if (chosen) FontWeight.SemiBold else FontWeight.Normal)) { append(name) }
            if (after != null) {
                val style = if (after.short) SpanStyle(paint.ink, 12.sp, FontWeight.Bold) else SpanStyle(paint.muted, 12.sp)
                withStyle(style) { append("  ${money(after.amount)} ${if (after.short) "short" else "left"}") }
            }
            row.postsOn?.let { withStyle(SpanStyle(paint.muted, 12.sp)) { append("  Posts ${shortDate(it, books.today)}") } }
        },
        style = MaterialTheme.typography.bodyLarge,
        maxLines = 1,
        overflow = TextOverflow.Ellipsis,
    )
}

/** A row's own amount: a tap gives it the keypad, and it is underlined while it has it. An envelope's row does not say
 * "the rest": its room is for what the envelope has left. */
@Composable
private fun RowAmount(row: LaidRow, name: String, rest: Boolean, active: Boolean, paint: KindPaint, height: Dp, money: (String) -> String, onType: () -> Unit) {
    val words = if (row.value.isEmpty()) "Amount" else money(row.value)
    Row(
        Modifier
            .clip(RoundedCornerShape(8.dp))
            .clickable(onClickLabel = "Type the amount for $name", onClick = onType)
            .semantics(mergeDescendants = true) {
                contentDescription = "Amount for $name: ${if (row.value.isEmpty()) "none" else words}"
                selected = active
            }
            .heightIn(min = height)
            .padding(start = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        if (rest) Text("the rest", color = paint.muted, style = MaterialTheme.typography.bodySmall)
        Text(
            words,
            color = if (row.value.isEmpty()) paint.faint else paint.ink,
            fontFamily = FigureFont,
            style = MaterialTheme.typography.bodyLarge,
            fontWeight = FontWeight.SemiBold,
            maxLines = 1,
            modifier = Modifier
                .drawBehind {
                    val line = 2.5.dp.toPx()
                    if (active) drawRect(paint.ink, androidx.compose.ui.geometry.Offset(0f, size.height - line), androidx.compose.ui.geometry.Size(size.width, line))
                }
                .padding(vertical = 4.dp),
        )
    }
}

/** A category's own tile, an account type's sign, the one mark every envelope has; dashed while nothing is chosen. */
@Composable
private fun RowMark(kind: Kind, laid: CardLayout, part: Part, row: LaidRow, option: PickOption?, group: String?, paint: KindPaint, size: Dp) {
    val category = part == categoryPart(kind)
    val icon = option?.icon
    if (category && icon != null) {
        IconTile(icon, size, option.tint)
        return
    }
    val settled = row.choice != null || (part == Part.ENVELOPES && laid.way == Way.INTO)
    Box(
        Modifier.size(size).clip(CircleShape).then(if (settled) Modifier.background(paint.field) else Modifier.dashedRing(paint.ink.copy(alpha = 0.6f))),
        contentAlignment = Alignment.Center,
    ) {
        val ink: Color = if (settled) paint.ink else paint.muted
        when {
            part == Part.ENVELOPES -> FinIcon("mail", size = size / 2, tint = ink)
            row.choice == null -> FinIcon(if (category) "tag" else "plus", size = size / 2, tint = ink)
            group == "People" -> FinIcon("user", size = size / 2, tint = ink)
            else -> TypeIcon(icon ?: "accounts", option?.budget == true, size = size * 0.6f, tint = ink)
        }
    }
}
