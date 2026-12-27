@file:OptIn(ExperimentalMaterial3Api::class, ExperimentalMaterial3ExpressiveApi::class)

package app.finode.ui.components

import androidx.compose.animation.core.animateDpAsState
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import app.finode.data.api.CardCycle
import app.finode.money.monthLabel
import app.finode.money.monthName
import app.finode.money.pickerYears
import app.finode.money.shortDate

// Choosing a month or a card's billing cycle (the owner's choice, 2026-12-12, replacing the ‹ › arrows): the period
// alone in a tonal chip, "December ▾". Material 3 has no month-only picker (its date picker always shows days), so
// the chip opens a modal bottom sheet of standard parts: years as filter chips, the months as a grid of pill buttons
// whose chosen one takes the rounder square shape. A card's cycles open a dropdown menu instead.

private val MONTHS = listOf("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

/** The tonal button the month or the cycle sits in, with its ▾. */
@Composable
private fun PeriodChip(text: String, description: String, onClick: () -> Unit) {
    FilledTonalButton(
        onClick = onClick,
        contentPadding = PaddingValues(start = 16.dp, end = 12.dp),
        modifier = Modifier.semantics { contentDescription = description },
    ) {
        Text(text)
        Spacer(Modifier.width(4.dp))
        FinIcon("caret", size = 18.dp, tint = LocalTokens.current.muted)
    }
}

/** "December · 7 transactions · ₹7,250 spent": the quiet line under the title of a page that shows a month or a cycle.
 * With nothing in it only "December": the page itself says so. */
fun periodLine(period: String, count: Int, one: String, many: String, vararg more: String?): String =
    (listOf(period, if (count == 0) null else "$count ${if (count == 1) one else many}") + more).filterNotNull().joinToString(" · ")

/** The month in a tonal chip; tapping it opens the month sheet. `max` is the last month that can be chosen
 * ("YYYY-MM"), null for none. `onPick` gets the month chosen, never the one already shown. */
@Composable
fun MonthChip(month: String, thisMonth: String, max: String? = null, onPick: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    PeriodChip(monthLabel(month, thisMonth), "${monthName(month)} ${month.substring(0, 4)}, choose a month") { open = true }
    if (open) {
        MonthSheet(month, thisMonth, max, onDismiss = { open = false }) { picked ->
            open = false
            if (picked != month) onPick(picked)
        }
    }
}

/** The month sheet: years as filter chips, the months in a 3 × 4 grid, and This month when away from it. */
@Composable
fun MonthSheet(month: String, thisMonth: String, max: String?, onDismiss: () -> Unit, onPick: (String) -> Unit) {
    val t = LocalTokens.current
    val years = pickerYears(month, thisMonth, max)
    var shown by remember { mutableIntStateOf(month.substring(0, 4).toInt()) }
    val yearsState = rememberLazyListState()
    LaunchedEffect(Unit) {
        // The chosen year in view: the row starts years back.
        yearsState.scrollToItem(maxOf(0, years.indexOf(shown) - 2))
    }
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = t.bg,
    ) {
        Column(Modifier.fillMaxWidth().padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Text(
                "Choose a month",
                style = MaterialTheme.typography.headlineSmall,
                color = t.text,
                modifier = Modifier.padding(horizontal = 20.dp),
            )
            LazyRow(
                state = yearsState,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                contentPadding = PaddingValues(horizontal = 20.dp),
            ) {
                items(years, key = { it }) { year ->
                    FilterChip(
                        selected = year == shown,
                        onClick = { shown = year },
                        label = { Text("$year") },
                        leadingIcon = if (year == shown) {
                            { FinIcon("check", size = 18.dp, tint = t.onInk) }
                        } else {
                            null
                        },
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = t.text,
                            selectedLabelColor = t.onInk,
                            labelColor = t.text,
                        ),
                    )
                }
            }
            Column(Modifier.padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                MONTHS.chunked(3).forEachIndexed { row, names ->
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        names.forEachIndexed { column, name ->
                            val value = "%04d-%02d".format(shown, row * 3 + column + 1)
                            MonthCell(
                                name = name,
                                full = "${monthName(value)} $shown",
                                chosen = value == month,
                                now = value == thisMonth,
                                enabled = max == null || value <= max,
                                modifier = Modifier.weight(1f),
                            ) { onPick(value) }
                        }
                    }
                }
            }
            if (month != thisMonth && (max == null || thisMonth <= max)) {
                Box(Modifier.fillMaxWidth().padding(horizontal = 12.dp), contentAlignment = Alignment.CenterEnd) {
                    TextButton(onClick = { onPick(thisMonth) }) { Text("This month", fontWeight = FontWeight.SemiBold) }
                }
            }
        }
    }
}

/** One month of the grid: a pill, the chosen one morphing to a rounded square (Material 3 Expressive's shape
 * change), this month outlined, months that cannot be chosen greyed. */
@Composable
private fun MonthCell(
    name: String,
    full: String,
    chosen: Boolean,
    now: Boolean,
    enabled: Boolean,
    modifier: Modifier,
    onClick: () -> Unit,
) {
    val t = LocalTokens.current
    val corner by animateDpAsState(if (chosen) 16.dp else 28.dp, label = "month shape")
    FilledTonalButton(
        onClick = onClick,
        enabled = enabled,
        shape = RoundedCornerShape(corner),
        border = if (now && !chosen) BorderStroke(2.dp, t.text) else null,
        colors = ButtonDefaults.filledTonalButtonColors(
            containerColor = if (chosen) t.text else t.container,
            contentColor = if (chosen) t.onInk else t.text,
            disabledContainerColor = Color.Transparent,
            disabledContentColor = t.faint,
        ),
        modifier = modifier.height(56.dp).semantics { contentDescription = full },
    ) {
        Text(name, style = MaterialTheme.typography.bodyLarge, fontWeight = if (chosen) FontWeight.SemiBold else FontWeight.Medium)
    }
}

/** "2 Nov – 1 Dec", and "16 Nov – Today" for the cycle still open. */
fun cycleLabel(start: String, end: String, current: Boolean, today: String): String =
    "${shortDate(start, today)} – " + if (current) "Today" else shortDate(end, today)

/** A card's billing cycle in a tonal chip; tapping it opens a dropdown of every cycle with what it billed. `onPick`
 * gets the statement date of the cycle chosen, null for this one. */
@Composable
fun CycleChip(cycle: CardCycle, today: String, money: (String) -> String, onPick: (String?) -> Unit) {
    val t = LocalTokens.current
    var open by remember { mutableStateOf(false) }
    val shown = cycleLabel(cycle.start, cycle.end, cycle.current, today)
    Box {
        PeriodChip(shown, "$shown, choose a cycle") { open = true }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            cycle.cycles.forEach { choice ->
                val on = choice.end == cycle.end
                DropdownMenuItem(
                    text = {
                        Column {
                            Text(cycleLabel(choice.start, choice.end, choice.current, today), color = t.text, fontWeight = if (on) FontWeight.SemiBold else FontWeight.Normal)
                            Text(
                                choice.statementBalance?.let { "Statement ${money(it)}" } ?: "This cycle · ${money(choice.spent)} spent so far",
                                color = t.muted,
                                style = MaterialTheme.typography.bodyMedium,
                            )
                        }
                    },
                    trailingIcon = if (on) {
                        { FinIcon("check", size = 20.dp, label = "Shown") }
                    } else {
                        null
                    },
                    onClick = {
                        open = false
                        if (!on) onPick(if (choice.current) null else choice.end)
                    },
                )
            }
        }
    }
}
