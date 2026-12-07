package app.finode.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.LinePart
import app.finode.api.TransactionRow
import app.finode.money.Grouping
import app.finode.money.friendlyDate
import app.finode.money.signOfKind
import app.finode.money.signedMoney

/** Who is signed in and how they write money and days: the server's today, the person's one currency. */
data class Books(val today: String, val currency: String?, val grouping: Grouping)

/** A page's hero: its one card. */
@Composable
fun HeroCard(content: @Composable () -> Unit) {
    val t = LocalTokens.current
    Column(
        Modifier
            .fillMaxWidth()
            .background(t.surface, RoundedCornerShape(14.dp))
            .border(1.dp, t.border, RoundedCornerShape(14.dp))
            .padding(16.dp),
    ) { content() }
}

/** The shared row: name, a quiet second line, the figure at the right; rows parted by a hairline. */
@Composable
fun EntryRowView(row: TransactionRow, books: Books, onClick: (() -> Unit)? = null) {
    val t = LocalTokens.current
    Row(
        Modifier
            .fillMaxWidth()
            .then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)
            .padding(vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Column(Modifier.weight(1f)) {
            Text(row.title, color = t.text, fontSize = 16.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(lineText(row.line), color = t.muted, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        Text(
            signedMoney(row.amount, books.grouping, books.currency, signOfKind(row.kind)),
            color = if (row.kind == "income") t.positive else t.text,
            fontFamily = FigureFont,
            fontSize = 15.sp,
        )
    }
    HorizontalDivider(color = t.border)
}

fun lineText(line: List<LinePart>): String = line.joinToString("") { it.joint + it.text }

/** The month's entries under a heading per day. */
@Composable
fun DayHeading(date: String, books: Books) {
    Text(
        friendlyDate(date, books.today),
        color = LocalTokens.current.muted,
        fontSize = 13.sp,
        fontWeight = FontWeight.Medium,
        modifier = Modifier.padding(top = 16.dp, bottom = 4.dp),
    )
}

@Composable
fun LoadError(message: String, onRetry: () -> Unit) {
    Column(Modifier.fillMaxWidth().padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Text(message, color = LocalTokens.current.muted)
        TextButton(onClick = onRetry) { Text("Try again") }
    }
}

@Composable
fun Centered(content: @Composable () -> Unit) {
    Box(Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) { content() }
}
