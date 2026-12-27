package app.finode.ui.components

import androidx.compose.foundation.lazy.LazyListScope
import app.finode.data.api.CardCycle
import app.finode.data.api.CycleChoice
import app.finode.money.longDate
import app.finode.money.monthLabel

/** What an account's, a category's or an envelope's page says for a month (or a card's billing cycle) with nothing in it:
 * when the nearest entry was, and the way there by its name (the owner's choice, 2026-12-27; ui-look.md, "Empty
 * screens"). [there] is null when there is nowhere to go. The web and the iPhone say the same. */
data class EmptyPeriod(val title: String, val text: String, val there: String?)

/** [nearest]: the day the page's view named. [noun]: an envelope's lines are entries. */
fun quietMonth(month: String, nearest: String, today: String, noun: String = "transaction"): EmptyPeriod {
    val thisMonth = today.substring(0, 7)
    return EmptyPeriod(
        "Nothing in ${monthLabel(month, thisMonth)}",
        nearestWas(nearest, month, month == thisMonth, today, noun),
        monthLabel(nearest.substring(0, 7), thisMonth),
    )
}

fun quietCycle(cycle: CardCycle, nearest: String, today: String) = EmptyPeriod(
    if (cycle.current) "Nothing in this cycle yet" else "Nothing in this cycle",
    nearestWas(nearest, cycle.start, cycle.current, today, "transaction"),
    cycleOf(nearest, cycle)?.let { cycleLabel(it.start, it.end, it.current, today) },
)

/** The card's cycle a day falls in. */
fun cycleOf(day: String, shown: CardCycle): CycleChoice? = shown.cycles.firstOrNull { day in it.start..it.end }

private fun nearestWas(nearest: String, start: String, current: Boolean, today: String, noun: String): String {
    val day = longDate(nearest, today)
    return when {
        // "2026-12-03" sorts after "2026-12": a day in or after the month.
        nearest > start -> "The first $noun was on $day."
        current -> "The last $noun was on $day."
        else -> "The last one before it was on $day."
    }
}

/** An [EmptyPeriod] in a page's list: in the middle when it is all there is ([alone]), else under the page's card. */
fun LazyListScope.emptyPeriod(says: EmptyPeriod, alone: Boolean = false, go: () -> Unit) = emptyPage(alone) {
    EmptyPage("calendar", says.title, says.text, says.there?.let { EmptyAction("Go to $it", quiet = true, go) })
}
