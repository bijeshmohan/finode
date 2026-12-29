package app.finode.ui.components

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.snapping.SnapPosition
import androidx.compose.foundation.gestures.snapping.rememberSnapFlingBehavior
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.wrapContentWidth
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import app.finode.data.api.CycleChoice
import app.finode.data.api.MonthBar
import app.finode.money.formatMoney
import app.finode.money.monthName
import app.finode.money.shortAmount
import app.finode.money.withCurrency

// A page's months as bars (the owner's choice, 2026-12-28; docs/developer/reference/ui-look.md, "Months as bars"): six at a
// time, swiped sideways for older ones; a tap goes to that month. Swiping only looks: the page stays on its month until a
// bar is tapped, and there is no other way to choose a month. Material has no chart, so this is its own parts: a row that
// scrolls and snaps, one of whose items is selected, in the theme's shapes, type and motion.

/** How many are seen at a time. */
const val BARS_SHOWN = 6

/** One bar: a month, or a card's bill. [id]: the month ("2026-12"), or the statement date of a card's cycle. */
data class PeriodBar(val id: String, val name: String, val year: String, val amount: String)

/** None when the only month is the one [shown]: there is nowhere to go. */
fun monthBarsOf(months: List<MonthBar>, shown: String): List<PeriodBar> =
    months.takeUnless { it.size == 1 && it[0].month == shown }.orEmpty().map { PeriodBar(it.month, monthName(it.month).take(3), it.month.take(4), it.amount) }

/** Each bill by its statement's month; for the cycle still open ("Now"), what was spent so far. */
fun billBarsOf(cycles: List<CycleChoice>): List<PeriodBar> = if (cycles.size < 2) emptyList() else cycles.reversed().map {
    PeriodBar(it.end, if (it.current) "Now" else monthName(it.end).take(3), it.end.take(4), it.statementBalance ?: it.spent)
}

/** The year said under bar [i]: under the first in view and where another starts, and not at all while all in view are
 * this year's (the owner's choice, 2026-12-28). [bars] are oldest first, [seen] the ones in view. */
fun yearUnder(bars: List<PeriodBar>, i: Int, seen: IntRange, thisYear: String): String? = when {
    seen.none { bars[it].year != thisYear } -> null
    i == seen.first || startsYear(bars, i) -> bars[i].year
    else -> null
}

/** Whether the bars of the page on screen have grown: they do once, when it is opened, and not when another month is chosen
 * or on the way back to it. Kept with the page's place (PageStack). */
val LocalBarsGrown = compositionLocalOf { mutableStateOf(false) }

private fun startsYear(bars: List<PeriodBar>, i: Int) = i > 0 && bars[i].year != bars[i - 1].year

/** [state] is kept by the page, whose list is made anew for every month. It counts from the newest, which stands at the
 * right however few there are. [owed]: balances of what is owed (a loan), which are below zero, so a bar stands by how
 * much it is. */
@Composable
fun PeriodBars(bars: List<PeriodBar>, selected: String, books: Books, state: LazyListState, modifier: Modifier = Modifier, owed: Boolean = false, onPick: (String) -> Unit) {
    val t = LocalTokens.current
    val thisYear = books.today.take(4)
    val last = bars.lastIndex
    val seen by remember(bars, state) {
        derivedStateOf {
            val end = (last - state.firstVisibleItemIndex).coerceIn(0, last)
            (end - BARS_SHOWN + 1).coerceAtLeast(0)..end
        }
    }
    // Only for drawing: what is written is the amount itself.
    val heights = remember(bars, owed) { bars.map { ((it.amount.toFloatOrNull() ?: 0f) * if (owed) -1 else 1).coerceAtLeast(0f) } }
    // As tall as the tallest in view.
    val top = seen.maxOf { heights[it] }
    // The room for the years stays, so that nothing under the bars moves as they are swiped.
    val years = bars.any { it.year != thisYear }
    // A month gone to another way (an empty month's button) brings its bar into view.
    LaunchedEffect(selected, bars.size) {
        val at = last - bars.indexOfFirst { it.id == selected }
        if (at <= last && at !in state.firstVisibleItemIndex until state.firstVisibleItemIndex + BARS_SHOWN) {
            state.animateScrollToItem((at - BARS_SHOWN / 2).coerceAtLeast(0))
        }
    }
    var grown by LocalBarsGrown.current
    LaunchedEffect(Unit) {
        withFrameNanos {} // drawn flat first
        grown = true
    }
    val figure by animateFloatAsState(if (grown) 1f else 0f, MaterialTheme.motionScheme.defaultEffectsSpec(), label = "figure")
    LazyRow(
        state = state,
        reverseLayout = true,
        flingBehavior = rememberSnapFlingBehavior(state, SnapPosition.Start),
        modifier = modifier.fillMaxWidth().selectableGroup().testTag("months"),
    ) {
        itemsIndexed(bars.asReversed(), key = { _, bar -> bar.id }) { back, bar ->
            val i = last - back
            val on = bar.id == selected
            // Nothing, or less than nothing, is a stub: the month is still there to tap.
            val tall by animateFloatAsState(
                if (!grown) 0f else if (top > 0f) (heights[i] / top).coerceIn(STUB, 1f) else STUB,
                MaterialTheme.motionScheme.defaultSpatialSpec(),
                label = "bar",
            )
            Box(
                Modifier
                    .fillParentMaxWidth(1f / BARS_SHOWN)
                    .then(if (startsYear(bars, i)) Modifier.yearLine(t.muted.copy(alpha = 0.5f)) else Modifier),
            ) {
                Column(Modifier.fillMaxWidth().clearAndSetSemantics {}.padding(bottom = 4.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(
                        if (on) shortAmount(bar.amount, books.currency) else "",
                        color = t.text,
                        fontFamily = FigureFont,
                        style = MaterialTheme.typography.labelMedium,
                        maxLines = 1,
                        softWrap = false,
                        modifier = Modifier.wrapContentWidth(inwards(first = i == seen.first && bars.size >= BARS_SHOWN, last = i == seen.last), unbounded = true).graphicsLayer { alpha = figure },
                    )
                    Box(Modifier.fillMaxWidth().height(72.dp).padding(horizontal = 9.dp), contentAlignment = Alignment.BottomCenter) {
                        Box(
                            Modifier.fillMaxWidth().fillMaxHeight(tall.coerceIn(0f, 1f)).clip(MaterialTheme.shapes.small)
                                .background(if (on) t.text else t.text.copy(alpha = 0.17f)),
                        )
                    }
                    Text(
                        bar.name,
                        color = if (on) t.text else t.muted,
                        fontWeight = if (on) FontWeight.Bold else null,
                        style = MaterialTheme.typography.labelMedium,
                        maxLines = 1,
                        modifier = Modifier.padding(top = 6.dp),
                    )
                    if (years) {
                        Text(yearUnder(bars, i, seen, thisYear).orEmpty(), color = if (on) t.text else t.muted, style = MaterialTheme.typography.labelSmall, maxLines = 1)
                    }
                }
                // Over the bar, not around it: its rounded shape is for the ripple, and would cut a long amount's corners (2026-12-29).
                Box(
                    Modifier.matchParentSize()
                        .clip(MaterialTheme.shapes.medium)
                        .selectable(selected = on, role = Role.Tab) { if (!on) onPick(bar.id) }
                        .semantics {
                            contentDescription = (if (bar.name == "Now") "This cycle" else "${monthName(bar.id)} ${bar.year}") +
                                ", " + withCurrency(formatMoney(bar.amount, books.grouping), books.currency)
                        },
                )
            }
        }
    }
}

private const val STUB = 0.05f

/** Where an amount stands over its bar: in the middle, going over the bars beside it when it is wider; but only inwards from
 * the first and the last in view, or the row would cut it. */
private fun inwards(first: Boolean, last: Boolean) = Alignment.Horizontal { size, space, _ ->
    val room = space - size
    if (room >= 0) room / 2 else if (first) 0 else if (last) room else room / 2
}

/** Between a December and the January after it. */
private fun Modifier.yearLine(color: Color) = drawBehind {
    val dash = 3.dp.toPx()
    drawLine(color, Offset.Zero, Offset(0f, size.height), 1.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(dash, dash)))
}
