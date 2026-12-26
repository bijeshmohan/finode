package app.finode.money

import java.time.LocalDate
import java.time.format.TextStyle
import java.util.Locale

// Days in the app's words. `today` always comes from the server (/api/auth/session, in FINODE_TIMEZONE), never the
// phone's clock. The cases live in shared/examples/format_cases.json.

private fun month(d: LocalDate) = d.month.getDisplayName(TextStyle.SHORT, Locale.UK).take(3)

private fun weekday(d: LocalDate) = d.dayOfWeek.getDisplayName(TextStyle.SHORT, Locale.UK).take(3)

/** Today / Yesterday / Mon, 28 Sep / 28 Sep 2025. */
fun friendlyDate(iso: String, today: String): String {
    val d = LocalDate.parse(iso)
    val t = LocalDate.parse(today)
    if (d == t) return "Today"
    if (d == t.minusDays(1)) return "Yesterday"
    return if (d.year == t.year) "${weekday(d)}, ${d.dayOfMonth} ${month(d)}" else "${d.dayOfMonth} ${month(d)} ${d.year}"
}

/** 1 Nov / 1 Nov 2027. */
fun shortDate(iso: String, today: String): String {
    val d = LocalDate.parse(iso)
    val text = "${d.dayOfMonth} ${month(d)}"
    return if (d.year == LocalDate.parse(today).year) text else "$text ${d.year}"
}

/** 25 November / 25 November 2025: a day in a sentence. */
fun longDate(iso: String, today: String): String {
    val d = LocalDate.parse(iso)
    val text = "${d.dayOfMonth} ${monthName(iso)}"
    return if (d.year == LocalDate.parse(today).year) text else "$text ${d.year}"
}

/** The Add screen's date chip: Today, 13 Nov / Wed, 21 Oct / 21 Oct 2025. */
fun dateChip(iso: String, today: String): String {
    val d = LocalDate.parse(iso)
    val t = LocalDate.parse(today)
    if (d == t) return "Today, ${d.dayOfMonth} ${month(d)}"
    return if (d.year == t.year) "${weekday(d)}, ${d.dayOfMonth} ${month(d)}" else "${d.dayOfMonth} ${month(d)} ${d.year}"
}

private val MONTH_NAMES = listOf(
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

/** "2026-12" is "December". */
fun monthName(month: String): String = MONTH_NAMES.getOrElse(month.substring(5, 7).toInt() - 1) { "" }

/** "December", with the year when it is not this year's: "March 2025". */
fun monthLabel(month: String, thisMonth: String): String =
    monthName(month) + if (month.substring(0, 4) != thisMonth.substring(0, 4)) " ${month.substring(0, 4)}" else ""

/** The years the month sheet offers, oldest first: five before this year (or the chosen one, if earlier), up to the
 * last one `max` allows ("YYYY-MM"), or the year after this one (or the chosen one) when nothing stops it. */
fun pickerYears(month: String, thisMonth: String, max: String?): List<Int> {
    val chosen = month.substring(0, 4).toInt()
    val now = thisMonth.substring(0, 4).toInt()
    val first = maxOf(1900, minOf(chosen, now) - 5)
    val last = minOf(max?.substring(0, 4)?.toInt() ?: 2999, maxOf(chosen, now + 1))
    return (first..last).toList()
}
