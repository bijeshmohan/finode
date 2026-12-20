package app.finode.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.HomePace
import app.finode.api.HomeShare
import app.finode.api.HomeSoon
import app.finode.api.HomeSoonRow
import app.finode.api.HomeView
import app.finode.api.HomeWorth
import app.finode.money.Sign
import app.finode.money.friendlyDate
import app.finode.money.monthName
import app.finode.money.signOf
import app.finode.money.signOfKind
import app.finode.money.signedMoney

// Home's tiles under the hero (the owner's choice, 2026-12-13: the blend of directions A and B): Next 7 days, Where
// it went with the categories worth a look and one comparison with last month, and net worth as one slim row, joined
// as one Material 3 Expressive group (the group's ends round, the joins tight). Every figure is the server's.

/** A card of the group: its big corners only where the group starts or ends. */
@Composable
private fun GroupCard(first: Boolean, last: Boolean, content: @Composable () -> Unit) {
    val t = LocalTokens.current
    val big = 28.dp
    val small = 8.dp
    val shape = RoundedCornerShape(
        topStart = if (first) big else small, topEnd = if (first) big else small,
        bottomStart = if (last) big else small, bottomEnd = if (last) big else small,
    )
    Column(Modifier.fillMaxWidth().clip(shape).background(t.container).padding(horizontal = 20.dp, vertical = 14.dp)) {
        content()
    }
}

@Composable
private fun CardHead(title: String, link: String? = null, onLink: () -> Unit = {}) {
    val t = LocalTokens.current
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(title, color = t.muted, fontSize = 15.sp, modifier = Modifier.weight(1f))
        if (link != null) TextButton(onClick = onLink) { Text(link, fontWeight = FontWeight.SemiBold) }
    }
}

@Composable
private fun Foot(icon: String, color: Color, text: androidx.compose.ui.text.AnnotatedString) {
    val t = LocalTokens.current
    HorizontalDivider(color = t.border)
    Row(Modifier.fillMaxWidth().padding(top = 12.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        FinIcon(icon, size = 18.dp, tint = color)
        Text(text, color = t.muted, fontSize = 13.sp)
    }
}

/** The tiles, in a connected group: whichever are there. */
@Composable
fun HomeTiles(view: HomeView, books: Books, open: Open) {
    val soon = view.soon?.takeIf { it.rows.isNotEmpty() }
    val where = view.where.takeIf { it.isNotEmpty() }
    val worth = view.worth
    val cards = listOfNotNull(soon?.let { "soon" }, where?.let { "where" }, worth?.let { "worth" })
    if (cards.isEmpty()) return
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        cards.forEachIndexed { i, card ->
            GroupCard(first = i == 0, last = i == cards.lastIndex) {
                when (card) {
                    "soon" -> NextDays(soon!!, books, open)
                    "where" -> WhereItWent(view, books, open)
                    else -> NetWorthRow(worth!!, books)
                }
            }
        }
    }
}

@Composable
private fun NextDays(soon: HomeSoon, books: Books, open: Open) {
    val t = LocalTokens.current
    CardHead("Next 7 days", "Coming up") { open("todo") }
    soon.rows.forEach { r ->
        ListRow(
            icon = r.icon,
            title = r.title,
            line = soonLine(r, books),
            figure = signedMoney(r.amount, books.grouping, books.currency, signOfKind(r.kind)),
            figureColor = if (r.kind == "income") t.positive else t.text,
            onClick = r.accountId?.takeIf { r.bill }?.let { id -> { open("account/$id") } },
            tint = r.tint,
        )
    }
    if (signOf(soon.goingOut) != Sign.NONE) {
        Foot(
            "check",
            t.muted,
            buildAnnotatedString {
                append("Your bank and cash will still hold ")
                withStyle(SpanStyle(color = t.text, fontWeight = FontWeight.SemiBold)) { append(money(soon.cashAfter, books)) }
            },
        )
    }
}

private fun soonLine(r: HomeSoonRow, books: Books): String {
    val day = friendlyDate(r.date, books.today)
    if (r.bill) return if (r.date < books.today) "Was due $day" else "Due $day"
    val line = lineText(r.line)
    return if (line.isEmpty()) day else "$day · $line"
}

private fun money(value: String, books: Books) = signedMoney(value, books.grouping, books.currency, Sign.NONE)

@Composable
private fun ink(tint: String?, icon: String): Color {
    val t = LocalTokens.current
    IconBook.load(LocalContext.current)
    return (t.tints[tint ?: IconBook.tint(icon)] ?: t.tints.getValue("slate")).second
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun WhereItWent(view: HomeView, books: Books, open: Open) {
    val t = LocalTokens.current
    CardHead("Where it went")
    SplitBar(view.where)
    FlowRow(
        Modifier.fillMaxWidth().padding(top = 12.dp, bottom = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(14.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        view.where.forEach { s ->
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Box(Modifier.size(9.dp).clip(RoundedCornerShape(3.dp)).background(ink(s.tint, s.icon)))
                Text(
                    buildAnnotatedString {
                        append(s.name + " ")
                        withStyle(SpanStyle(color = t.muted)) { append(money(s.amount, books)) }
                    },
                    color = t.text,
                    fontSize = 13.sp,
                )
            }
        }
    }
    if (view.watch.isNotEmpty()) HorizontalDivider(color = t.border)
    view.watch.forEach { w ->
        val over = signOf(w.left) == Sign.OUT
        ListRow(
            icon = w.icon,
            title = w.name,
            line = "${money(w.spent, books)} of ${money(w.of, books)}",
            figure = "${money(w.left, books)} ${if (over) "over" else "left"}",
            figureColor = if (over) t.negative else t.text,
            onClick = { open("envelope/${w.envelopeId}") },
            tint = w.tint,
        )
    }
    view.insight?.let { i ->
        if (view.watch.isEmpty()) HorizontalDivider(color = t.border)
        Row(Modifier.fillMaxWidth().padding(top = 12.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            FinIcon(i.icon, size = 18.dp, tint = ink(i.tint, i.icon))
            Text(
                buildAnnotatedString {
                    append("${i.name} is ")
                    withStyle(SpanStyle(color = t.text, fontWeight = FontWeight.SemiBold)) {
                        append("${money(i.difference, books)} ${if (i.less) "less" else "more"}")
                    }
                    append(" than by this day in ${i.lastMonthName}")
                },
                color = t.muted,
                fontSize = 13.sp,
            )
        }
    }
}

/** Where it went as one bar: each category's piece as wide as its share, in its tint's deep shade. */
@Composable
private fun SplitBar(shares: List<HomeShare>) {
    val colours = shares.map { ink(it.tint, it.icon) }
    Row(
        Modifier.fillMaxWidth().padding(top = 8.dp).height(10.dp).clip(CircleShape),
        horizontalArrangement = Arrangement.spacedBy(2.dp),
    ) {
        shares.forEachIndexed { i, s ->
            Box(Modifier.weight(s.part.coerceAtLeast(4).toFloat()).height(10.dp).background(colours[i]))
        }
    }
}

@Composable
private fun NetWorthRow(worth: HomeWorth, books: Books) {
    val change = signOf(worth.change)
    ListRow(
        icon = "landmark",
        title = "Net worth",
        line = if (change == Sign.NONE) "With Reserve and Loan"
        else "${signedMoney(worth.change, books.grouping, books.currency, change)} this month",
        figure = signedMoney(worth.total, books.grouping, books.currency, if (signOf(worth.total) == Sign.OUT) Sign.OUT else Sign.NONE),
        tint = "slate",
    )
}

/** The pace chart: the month's spending by day in ink, the month before quiet, the budget dotted. The server sends the
 * points already scaled (thousandths of the chart's height). */
@Composable
fun PaceChart(pace: HomePace, month: String, isCurrent: Boolean, showBudget: Boolean, height: Dp = 96.dp) {
    val t = LocalTokens.current
    val year = month.substring(0, 4).toInt()
    val m = month.substring(5, 7).toInt()
    val days = java.time.YearMonth.of(year, m).lengthOfMonth()
    val span = (maxOf(days, pace.lastMonth.size, 2) - 1).toFloat()
    val short = monthName(month).take(3)
    Column(Modifier.fillMaxWidth().semantics { contentDescription = "What ${monthName(month)} spent day by day, against ${pace.lastMonthName}" }) {
        Spacer(Modifier.height(6.dp))
        Canvas(Modifier.fillMaxWidth().height(height)) {
            val w = size.width
            val h = size.height
            fun point(i: Int, v: Int) = Offset(w * i / span, h - h * v / 1000f)
            if (showBudget && pace.budget != null) {
                val y = h - h * pace.budget / 1000f
                drawLine(t.muted, Offset(0f, y), Offset(w, y), strokeWidth = 1.2.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(2.dp.toPx(), 4.dp.toPx())))
            }
            if (pace.lastMonth.size > 1) {
                val last = Path().apply { pace.lastMonth.forEachIndexed { i, v -> point(i, v).let { if (i == 0) moveTo(it.x, it.y) else lineTo(it.x, it.y) } } }
                drawPath(last, t.muted.copy(alpha = 0.5f), style = Stroke(width = 1.8.dp.toPx(), join = StrokeJoin.Round))
            }
            if (pace.thisMonth.size > 1) {
                val area = Path().apply {
                    moveTo(0f, h)
                    pace.thisMonth.forEachIndexed { i, v -> point(i, v).let { lineTo(it.x, it.y) } }
                    lineTo(point(pace.thisMonth.lastIndex, 0).x, h)
                    close()
                }
                drawPath(area, t.text.copy(alpha = 0.07f))
                val now = Path().apply { pace.thisMonth.forEachIndexed { i, v -> point(i, v).let { if (i == 0) moveTo(it.x, it.y) else lineTo(it.x, it.y) } } }
                drawPath(now, t.text, style = Stroke(width = 2.5.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
            }
            pace.thisMonth.lastOrNull()?.let { v ->
                val at = point(pace.thisMonth.lastIndex, v)
                drawCircle(t.container, radius = 7.dp.toPx(), center = at)
                drawCircle(t.text, radius = 5.dp.toPx(), center = at)
            }
        }
        HorizontalDivider(color = t.border, modifier = Modifier.padding(top = 4.dp))
        Row(Modifier.fillMaxWidth().padding(top = 4.dp)) {
            Text("1 $short", color = t.muted, fontSize = 11.sp)
            Spacer(Modifier.weight(1f))
            if (isCurrent) {
                Text("Today", color = t.text, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
                Spacer(Modifier.weight(1f))
            }
            Text("$days $short", color = t.muted, fontSize = 11.sp)
        }
    }
}
