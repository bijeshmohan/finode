package app.finode.ui.transactions

import android.animation.ValueAnimator
import androidx.compose.foundation.background
import androidx.compose.foundation.basicMarquee
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.LocalMinimumInteractiveComponentSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SuggestionChip
import androidx.compose.material3.SuggestionChipDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.text
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.data.api.TransactionDetails
import app.finode.entry.Kind
import app.finode.entry.LONG_SLIP
import app.finode.entry.SlipGoal
import app.finode.entry.SlipGroup
import app.finode.entry.SlipItem
import app.finode.entry.SlipMark
import app.finode.entry.SlipPlace
import app.finode.entry.slipGroups
import app.finode.money.Sign
import app.finode.money.dateChip
import app.finode.money.formatMoney
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.money.withCurrency
import app.finode.ui.components.Books
import app.finode.ui.components.FigureFont
import app.finode.ui.components.FinIcon
import app.finode.ui.components.HeroFigure
import app.finode.ui.components.IconTile
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Open
import app.finode.ui.components.Page
import app.finode.ui.entry.FormPart
import app.finode.ui.entry.KindDot

/** Everything about one entry, in the cards of related rows that it is recorded in (the owner's choice, 2027-01-02): its
 * kind's mark, the payee over the day and the figure on one line, with who shares it; the accounts and the category; the
 * envelope; the note; the tags; a related entry (entry/Slip.kt). Category and Envelope open their split sheet when tapped. */
@Composable
fun SlipCard(d: TransactionDetails, books: Books, open: Open, split: (SplitWhat) -> Unit) {
    val money = { amount: String -> withCurrency(formatMoney(amount, books.grouping), books.currency) }
    val groups = slipGroups(d, books.today, money)
    val long = groups.sumOf { it.items.size } + (if (d.tags.isEmpty()) 0 else 1) >= LONG_SLIP
    val height = if (long) 36.dp else 48.dp
    val rows = { place: SlipPlace ->
        groups.filter { it.place == place }.map<SlipGroup, @Composable () -> Unit> { group -> { GroupRows(group, d, books, height, open, split) } }
    }
    Column(verticalArrangement = Arrangement.spacedBy(if (long) 8.dp else 12.dp)) {
        SlipPart(listOf<@Composable () -> Unit>({ Box(Modifier.padding(vertical = 14.dp)) { Head(d, books, money) } }) + rows(SlipPlace.TOP))
        SlipPart(rows(SlipPlace.ACCOUNTS))
        SlipPart(rows(SlipPlace.ENVELOPE))
        // The note is its card: no label, plain text as tall as it is.
        d.comment?.takeIf { it.isNotBlank() }?.let { note -> SlipPart(listOf { Words(note, height) }) }
        if (d.tags.isNotEmpty()) SlipPart(listOf { Tags(d.tags, height, open) })
        SlipPart(rows(SlipPlace.RELATED))
    }
}

/** A card of related rows, each a piece of Material's segmented list; nothing at all without any. */
@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
private fun SlipPart(rows: List<@Composable () -> Unit>) {
    if (rows.isEmpty()) return
    Column(verticalArrangement = Arrangement.spacedBy(ListItemDefaults.SegmentedGap)) {
        rows.forEachIndexed { i, row -> FormPart(i, rows.size) { Box(Modifier.padding(horizontal = 16.dp)) { row() } } }
    }
}

@Composable
private fun GroupRows(group: SlipGroup, d: TransactionDetails, books: Books, height: Dp, open: Open, split: (SplitWhat) -> Unit) {
    Fact(group.label, height) {
        group.items.forEach { SlipRow(it, books, height, open, split) }
        val reason = d.categories?.takeIf { group.label == "Category" && !it.editable }?.reason
        if (reason != null) Text(reason, color = LocalTokens.current.muted, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(bottom = 8.dp))
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Tags(tags: List<String>, height: Dp, open: Open) {
    Fact("Tags", height) {
        // Material's chip keeps 48dp for itself, which would part two lines of tags: here it is only as tall as it looks,
        // and Compose still takes a tap just beside it.
        CompositionLocalProvider(LocalMinimumInteractiveComponentSize provides Dp.Unspecified) {
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.padding(vertical = (height - SuggestionChipDefaults.Height) / 2),
            ) {
                tags.forEach { tag -> TagChip(tag) { open("tag/$tag") } }
            }
        }
    }
}

/** The payee stays on one line; a long one rolls (the owner's choice, 2026-12-26), with Compose's own marquee as it comes.
 * The figure keeps its room. At large text sizes it goes under the payee, where both have the width. */
@Composable
private fun Head(d: TransactionDetails, books: Books, money: (String) -> String) {
    val row = d.row
    val kind = Kind.entries.firstOrNull { it.key == row.kind } ?: Kind.TRANSFER
    val figure = @Composable {
        val t = LocalTokens.current
        HeroFigure(
            signedMoney(row.amount, books.grouping, books.currency, signOfKind(row.kind)),
            if (kind == Kind.INCOME) t.positive else t.text,
            style = MaterialTheme.typography.headlineMedium,
        )
        d.sharedWith?.let { Text("Your share ${money(it.yourShare)}", color = t.muted, style = MaterialTheme.typography.bodyMedium, maxLines = 1) }
    }
    val stacked = LocalDensity.current.fontScale >= 1.5f
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            KindDot(kind, size = 44.dp)
            Payee(row.title, dateChip(row.date, books.today), kind, Modifier.weight(1f))
            if (!stacked) Column(Modifier.widthIn(max = 180.dp), horizontalAlignment = Alignment.End) { figure() }
        }
        if (stacked) Column { figure() }
    }
}

@Composable
private fun Payee(name: String, day: String, kind: Kind, modifier: Modifier) {
    val t = LocalTokens.current
    // The marquee does not stop by itself for "Remove animations", so the name then ends in "…" instead.
    val rolls = ValueAnimator.areAnimatorsEnabled()
    Column(modifier) {
        Text(
            name,
            color = t.text,
            style = MaterialTheme.typography.titleLarge,
            fontWeight = FontWeight.SemiBold,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = (if (rolls) Modifier.basicMarquee() else Modifier).semantics { heading() },
        )
        Text(
            day,
            color = t.muted,
            style = MaterialTheme.typography.bodyMedium,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.semantics { contentDescription = "${kind.label}, $day" },
        )
    }
}

/** A group: its label in the quiet column, its rows beside it. */
@Composable
private fun Fact(label: String, height: Dp, rows: @Composable ColumnScope.() -> Unit) {
    val t = LocalTokens.current
    // As wide as the longest label at the person's own text size.
    val column = with(LocalDensity.current) { 76.sp.toDp() }
    Row(Modifier.fillMaxWidth()) {
        Box(Modifier.width(column).heightIn(min = height), contentAlignment = Alignment.CenterStart) {
            Text(label, color = t.muted, style = MaterialTheme.typography.bodyMedium)
        }
        Column(Modifier.weight(1f), content = rows)
    }
}

@Composable
private fun Words(text: String, height: Dp) {
    Box(Modifier.heightIn(min = height).padding(vertical = 6.dp), contentAlignment = Alignment.CenterStart) {
        Text(text, color = LocalTokens.current.text, style = MaterialTheme.typography.bodyLarge)
    }
}

/** Material's suggestion chip in the soft blue tint (the owner's choice, 2027-01-02), so a tag is not taken for Choose. */
@Composable
private fun TagChip(name: String, onClick: () -> Unit) {
    val (ground, ink) = LocalTokens.current.tints.getValue("blue")
    SuggestionChip(
        onClick = onClick,
        label = { Text(name) },
        colors = SuggestionChipDefaults.suggestionChipColors(containerColor = ground, labelColor = ink),
        border = null,
    )
}

@Composable
private fun ChoosePill() {
    val t = LocalTokens.current
    Text(
        "Choose",
        color = t.text,
        style = MaterialTheme.typography.bodyMedium,
        fontWeight = FontWeight.SemiBold,
        maxLines = 1,
        modifier = Modifier.clip(RoundedCornerShape(16.dp)).background(t.containerHigh).padding(horizontal = 12.dp, vertical = 5.dp),
    )
}

@Composable
private fun SlipRow(item: SlipItem, books: Books, height: Dp, open: Open, split: (SplitWhat) -> Unit) {
    val t = LocalTokens.current
    val missing = item.mark is SlipMark.Missing
    val tap: (() -> Unit)? = when (val goal = item.goal) {
        is SlipGoal.Page -> ({ open(goal.route) })
        SlipGoal.SplitCategories -> ({ split(SplitWhat.CATEGORIES) })
        SlipGoal.SplitEnvelopes -> ({ split(SplitWhat.ENVELOPES) })
        null -> null
    }
    Row(
        Modifier.fillMaxWidth().then(if (tap != null) Modifier.clickable(onClick = tap) else Modifier).heightIn(min = height).padding(vertical = 2.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Mark(item.mark, if (height < 44.dp) 26.dp else 30.dp)
        if (missing && tap != null) {
            Box(Modifier.weight(1f).clearAndSetSemantics { text = AnnotatedString(item.name) }) { ChoosePill() }
        } else {
            Text(
                // The name with its few quiet words after it, wrapping as one line of text.
                buildAnnotatedString {
                    withStyle(SpanStyle(color = if (missing) t.muted else t.text, fontWeight = if (missing) FontWeight.Normal else FontWeight.Medium)) {
                        append(item.name)
                    }
                    item.sub?.let { withStyle(SpanStyle(color = t.muted, fontSize = 13.sp)) { append("  $it") } }
                },
                style = MaterialTheme.typography.bodyLarge,
                modifier = Modifier.weight(1f),
            )
        }
        item.amount?.let {
            Text(
                signedMoney(it, books.grouping, books.currency, item.sign),
                color = if (item.sign == Sign.IN) t.positive else t.text,
                fontFamily = FigureFont,
                style = MaterialTheme.typography.bodyLarge,
                maxLines = 1,
            )
        }
    }
}

@Composable
private fun Mark(mark: SlipMark, size: Dp) {
    val t = LocalTokens.current
    when (mark) {
        is SlipMark.Tile -> IconTile(mark.icon, size, mark.tint)
        is SlipMark.Account -> Box(Modifier.size(size), contentAlignment = Alignment.Center) {
            FinIcon(mark.icon, size = 22.dp, tint = t.tints.getValue(if (mark.inBudget) "blue" else "slate").second)
        }
        SlipMark.Envelope -> IconTile("mail", size, "slate")
        is SlipMark.Missing -> Box(Modifier.size(size).clip(CircleShape).dashedRing(t.faint), contentAlignment = Alignment.Center) {
            // A category waiting to be chosen has the Categories tab's mark.
            FinIcon(if (mark.envelope) "mail" else "tag", size = size / 2, tint = t.muted)
        }
    }
}

/** A dashed circle just inside the edge: a place nothing has been chosen for. */
internal fun Modifier.dashedRing(color: Color): Modifier = drawBehind {
    val line = 1.dp.toPx()
    val dash = 3.dp.toPx()
    drawCircle(color, radius = (size.minDimension - line) / 2, style = Stroke(line, pathEffect = PathEffect.dashPathEffect(floatArrayOf(dash, dash))))
}
