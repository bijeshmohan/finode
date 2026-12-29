package app.finode.data.books

import app.finode.data.api.MonthBar
import java.math.BigDecimal
import java.time.LocalDate
import java.time.YearMonth

/** As many bars as are seen at a time, and the fewest there are once there is an entry (a card's bills too). */
const val LEAST_BARS = 6

/** Each month's figure, oldest first, a month with nothing in it included: what its days came to or, [running], what they
 * left. At least six once there is one. A day still to come is not counted (services/pages/month_bars.py). */
fun monthBars(figures: List<Pair<String, BigDecimal>>, today: LocalDate, running: Boolean = false): List<MonthBar> {
    val totals = figures.filter { (day, _) -> day <= today.toString() }
        .groupingBy { (day, _) -> day.take(7) }
        .fold(ZERO) { sum, (_, amount) -> sum + amount }
    val first = totals.keys.minOrNull() ?: return emptyList()
    var held = ZERO
    return generateSequence(minOf(YearMonth.parse(first), YearMonth.from(today).minusMonths(LEAST_BARS - 1L))) { it.plusMonths(1) }.takeWhile { it <= YearMonth.from(today) }.map { month ->
        val came = totals[month.toString()] ?: ZERO
        held += came
        MonthBar(month.toString(), (if (running) held else came).toPlainString())
    }.toList()
}
