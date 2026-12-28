package app.finode.data.books

import app.finode.data.api.MonthBar
import java.math.BigDecimal
import java.time.LocalDate
import java.time.YearMonth

/** Each month's figure, oldest first, a month with nothing in it included: what its days came to or, [running], what they
 * left. A day still to come is not counted. With only one month there is nowhere to go: no bars
 * (services/pages/month_bars.py). */
fun monthBars(figures: List<Pair<String, BigDecimal>>, today: LocalDate, running: Boolean = false): List<MonthBar> {
    val totals = figures.filter { (day, _) -> day <= today.toString() }
        .groupingBy { (day, _) -> day.take(7) }
        .fold(ZERO) { sum, (_, amount) -> sum + amount }
    val first = totals.keys.minOrNull() ?: return emptyList()
    var held = ZERO
    val bars = generateSequence(YearMonth.parse(first)) { it.plusMonths(1) }.takeWhile { it <= YearMonth.from(today) }.map { month ->
        val came = totals[month.toString()] ?: ZERO
        held += came
        MonthBar(month.toString(), (if (running) held else came).toPlainString())
    }.toList()
    return bars.takeIf { it.size > 1 }.orEmpty()
}
