package app.finode.ui.components

import app.finode.money.shortDate
import java.time.YearMonth

// How a page says the month or the card's billing cycle it shows. They are chosen on the months' bars (PeriodBars).

/** "December · 7 transactions · ₹7,250 spent": the quiet line under the title of a page that shows a month or a cycle.
 * With nothing in it only "December": the page itself says so. */
fun periodLine(period: String, count: Int, one: String, many: String, vararg more: String?): String =
    (listOf(period, if (count == 0) null else "$count ${if (count == 1) one else many}") + more).filterNotNull().joinToString(" · ")

/** "2 Nov – 1 Dec", and "16 Nov – Today" for the cycle still open. */
fun cycleLabel(start: String, end: String, current: Boolean, today: String): String =
    "${shortDate(start, today)} – " + if (current) "Today" else shortDate(end, today)

/** "On 30 Nov", before what a month that is over came to: its figure is that day's. Nothing for this month's, which is today's. */
fun asOf(month: String, current: Boolean, today: String): List<Fact> =
    if (current) emptyList() else listOf(Fact(null, "On ${shortDate(YearMonth.parse(month).atEndOfMonth().toString(), today)}"))
