package app.finode.ui.accounts

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import app.finode.data.api.AccountCard
import app.finode.data.api.AccountsView
import app.finode.data.api.Api
import app.finode.money.Sign
import app.finode.money.signOf
import app.finode.money.signedMoney
import app.finode.ui.components.ActionButton
import app.finode.ui.components.ActionSheet
import app.finode.ui.components.Books
import app.finode.ui.components.CaretButton
import app.finode.ui.components.Done
import app.finode.ui.components.FigureFont
import app.finode.ui.components.FinIcon
import app.finode.ui.components.HeroCard
import app.finode.ui.components.HeroFigure
import app.finode.ui.components.ListCell
import app.finode.ui.components.ListPiece
import app.finode.ui.components.ListRow
import app.finode.ui.components.Loaded
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Open
import app.finode.ui.components.PageList
import app.finode.ui.components.SectionHeading
import app.finode.ui.components.owedSign

/** What each type holds, said before the first account. */
private val TYPE_SAYS = mapOf(
    "assets.cash" to "Bank accounts, cash and wallets",
    "liabilities.cards" to "Credit cards",
    "assets.investment" to "Funds, shares, deposits, EPF",
    "liabilities.loan" to "Home, car and other loans",
)

/** No account at all, closed ones and people's included. */
private fun isNew(v: AccountsView) = v.pinned.isEmpty() && v.kinds.all { it.cards.isEmpty() && signOf(it.people ?: "0") == Sign.NONE }

/** Accounts: net worth as the hero, then the accounts under their types in the person's order. Before the first account
 * the four types stand there instead, each saying what it holds and opening the form on it (the owner's choice,
 * 2026-12-25). */
@Composable
fun AccountsScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, avatar: @Composable () -> Unit, done: Done) {
    // The type a new account's form starts on; empty: none yet; null: no form.
    var adding by rememberSaveable { mutableStateOf<String?>(null) }
    var showClosed by rememberSaveable { mutableStateOf(false) }
    var explaining by remember { mutableStateOf(false) }
    adding?.let { type -> NewAccountSheet(api, { adding = null }, done, startType = type.ifEmpty { null }) }
    Loaded(changes, load = { api.accounts() }, modifier = modifier) { v: AccountsView ->
        val t = LocalTokens.current
        PageList(
            modifier,
            "Accounts",
            actions = {
                ActionButton("plus", "New account") { adding = "" }
                avatar()
            },
        ) {
            if (isNew(v)) {
                item {
                    Text(
                        "Add the places your money is. Pick one to start; you can add the rest later.",
                        color = t.muted,
                        style = MaterialTheme.typography.bodyLarge,
                        modifier = Modifier.padding(start = 16.dp, end = 16.dp, bottom = 16.dp),
                    )
                }
                itemsIndexed(v.kinds, key = { _, kind -> "new-${kind.type}" }) { i, kind ->
                    ListPiece(i, v.kinds.size) {
                        ListCell(
                            onClick = { adding = kind.type },
                            leading = { TypeIcon(kind.icon, kind.inBudget ?: true) },
                            supporting = { Text(TYPE_SAYS[kind.type].orEmpty()) },
                            trailing = { FinIcon("plus", tint = t.muted) },
                        ) { Text(kind.name) }
                    }
                }
                return@PageList
            }
            item {
                Column(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("Net worth", color = t.muted, style = MaterialTheme.typography.bodyLarge)
                            if (v.netWorthLines.isNotEmpty()) CaretButton("How net worth is worked out") { explaining = true }
                        }
                        HeroFigure(signedMoney(v.netWorth, books.grouping, books.currency, signOf(v.netWorth)))
                        val inBudget = v.inBudget
                        val outside = v.outsideBudget
                        if (inBudget != null && outside != null) {
                            // The key (the owner's choice, 2026-12-14): a blue dot for the budget, a grey one for
                            // Reserve and Loan; the type icons below take the same colours.
                            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                KeyLine(budgetColour(true), "Budget " + signedMoney(inBudget, books.grouping, books.currency, signOf(inBudget)))
                                KeyLine(budgetColour(false), "Savings and loans " + signedMoney(outside, books.grouping, books.currency, signOf(outside)))
                            }
                        } else {
                            val held = signedMoney(v.inAccounts, books.grouping, books.currency, signOf(v.inAccounts)) + " in your accounts"
                            val cards = if (signOf(v.owedOnCards) == Sign.NONE) "" else
                                " · " + signedMoney(v.owedOnCards, books.grouping, books.currency, owedSign(v.owedOnCards, true)) + " on cards"
                            Text(held + cards, color = t.muted, style = MaterialTheme.typography.bodyMedium)
                        }
                    }
                }
            }
            // Transactions has no tab: this is the way to it (2026-12-23, when Home was put off).
            item(key = "transactions") {
                ListPiece(0, 1, Modifier.padding(top = 12.dp)) {
                    ListRow(icon = null, title = "All transactions", line = null, onClick = { open("transactions") })
                }
            }
            if (v.pinned.isNotEmpty()) {
                item(key = "pinned") { SectionHeading("Pinned", Modifier.padding(horizontal = 16.dp)) }
                itemsIndexed(v.pinned, key = { _, x -> "p-" + x.id }) { i, card ->
                    ListPiece(i, v.pinned.size) { AccountRow(card, books, withIcon = true) { open("account/${card.id}") } }
                }
            }
            v.kinds.filter { showClosed || !it.allClosed }.forEach { kind ->
                item(key = "k-${kind.type}") {
                    // The type's Material Symbol leads its heading, once, blue for the budget's types and grey for the
                    // rest (the owner's choice, 2026-12-14); the accounts under it are just names and balances.
                    SectionHeading(kind.name, Modifier.padding(horizontal = 16.dp), leading = { TypeIcon(kind.icon, kind.inBudget ?: true) }) {
                        Text(
                            signedMoney(kind.total, books.grouping, books.currency, owedSign(kind.total, kind.owed)),
                            color = t.muted,
                            fontFamily = FigureFont,
                            style = MaterialTheme.typography.bodyMedium,
                        )
                    }
                }
                val cards = kind.cards.filter { showClosed || !it.closed }
                // What people owe you (or you owe them) counts in the total: one last row that opens People, so the rows
                // add up (the owner's choice, 2026-12-22).
                val people = kind.people?.takeUnless { signOf(it) == Sign.NONE }
                val rows = cards.size + if (people == null) 0 else 1
                itemsIndexed(cards, key = { _, x -> x.id }) { i, card ->
                    ListPiece(i, rows) { AccountRow(card, books) { open("account/${card.id}") } }
                }
                if (people != null) {
                    item(key = "people-${kind.type}") {
                        ListPiece(cards.size, rows) {
                            ListRow(
                                icon = null,
                                title = "People",
                                line = null,
                                figure = signedMoney(people, books.grouping, books.currency, owedSign(people, kind.owed)),
                                onClick = { open("people") },
                            )
                        }
                    }
                }
            }
            if (v.hasClosed) {
                item(key = "closed") {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center) {
                        TextButton(onClick = { showClosed = !showClosed }) { Text(if (showClosed) "Hide closed accounts" else "Load more") }
                    }
                }
            }
        }
        if (explaining) NetWorthSheet(v, books) { explaining = false }
    }
}

/** The sum behind net worth: what is owned, less what is owed. */
@Composable
private fun NetWorthSheet(v: AccountsView, books: Books, onDismiss: () -> Unit) {
    val t = LocalTokens.current
    ActionSheet("Net worth", onDismiss) {
        Text("Every account at what was paid, Reserve, Loan and people included.", color = t.muted, style = MaterialTheme.typography.bodyMedium)
        v.netWorthLines.forEach { line ->
            Row(Modifier.fillMaxWidth()) {
                Text((if (line.owed) "less " else "") + line.name, color = t.text, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
                Text(signedMoney(line.amount, books.grouping, books.currency, if (line.owed) Sign.OUT else signOf(line.amount)), color = t.text, fontFamily = FigureFont, style = MaterialTheme.typography.bodyLarge)
            }
        }
        HorizontalDivider()
        Row(Modifier.fillMaxWidth()) {
            Text("Net worth", color = t.text, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
            Text(signedMoney(v.netWorth, books.grouping, books.currency, signOf(v.netWorth)), color = t.text, fontFamily = FigureFont, fontWeight = FontWeight.SemiBold)
        }
    }
}

@Composable
private fun AccountRow(card: AccountCard, books: Books, withIcon: Boolean = false, onClick: () -> Unit) {
    val icon = card.icon
    ListRow(
        icon = null,
        leading = if (withIcon && icon != null) ({ TypeIcon(icon, card.inBudget ?: true) }) else null,
        title = card.name + if (card.closed) " · closed" else "",
        line = null, // name and balance only: a card's bill is on its own page (the owner's choice, 2026-12-15)
        figure = signedMoney(card.balance, books.grouping, books.currency, owedSign(card.balance, card.owed)),
        onClick = onClick,
    )
}

/** A line of the key under net worth: a small dot in its colour, then what it stands for and its total. */
@Composable
private fun KeyLine(colour: Color, text: String) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Box(Modifier.size(7.dp).clip(CircleShape).background(colour))
        Text(text, color = LocalTokens.current.muted, style = MaterialTheme.typography.bodyMedium)
    }
}
