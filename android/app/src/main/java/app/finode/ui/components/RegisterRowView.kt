package app.finode.ui.components

import androidx.compose.runtime.Composable
import app.finode.data.api.RegisterRow
import app.finode.money.Sign
import app.finode.money.formatMoney
import app.finode.money.signedMoney

/** Where a row leads: a page pushed over the tab, by its route ("account/<id>", "entry/<id>"…). */
typealias Open = (String) -> Unit

/** An account's or a category's entry: in green with a + when money came in, − when it went out; in a day card, led by
 * the bare icon (2026-12-13). */
@Composable
internal fun RegisterRowView(row: RegisterRow, books: Books, open: Open, showBalance: Boolean) {
    val t = LocalTokens.current
    val sign = when {
        row.inflow -> Sign.IN
        row.outflow -> Sign.OUT
        else -> Sign.NONE
    }
    ListRow(
        icon = row.icon,
        title = row.title,
        line = row.sub.ifEmpty { null },
        figure = signedMoney(row.amount, books.grouping, books.currency, sign),
        figureColor = if (sign == Sign.IN) t.positive else t.text,
        subFigure = if (showBalance) row.balance?.let { formatMoney(it, books.grouping) } else null,
        onClick = { open("entry/${row.id}") },
        tint = row.tint,
        bare = true,
    )
}
