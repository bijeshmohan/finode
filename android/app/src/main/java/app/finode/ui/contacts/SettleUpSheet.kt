package app.finode.ui.contacts

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import app.finode.data.api.Api
import app.finode.data.api.ContactView
import app.finode.data.api.PickGroup
import app.finode.entry.BUDGET_GROUPS
import app.finode.money.Sign
import app.finode.money.formatMoney
import app.finode.money.signOf
import app.finode.money.withCurrency
import app.finode.ui.components.ActionSheet
import app.finode.ui.components.Books
import app.finode.ui.components.Done
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.MoneyField
import app.finode.ui.components.PickField
import app.finode.ui.components.SaveButton
import app.finode.ui.components.SheetData
import app.finode.ui.components.rememberSaving
import app.finode.ui.components.startAmount

/** Settle up with a contact: they pay you back what they owe, or you pay back what you owe; the oldest amounts clear
 * first, and never more than is owed. */
@Composable
fun SettleUpSheet(api: Api, books: Books, contact: ContactView, onDismiss: () -> Unit, done: Done) {
    val t = LocalTokens.current
    // What is owed inside the budget; outside it is settled from the Add screen.
    val net = contact.insideNet ?: contact.net
    val theyOwe = signOf(net) == Sign.IN
    var amount by rememberSaveable { mutableStateOf(startAmount(net, books.places)) }
    var account by rememberSaveable { mutableStateOf<String?>(null) }
    val saving = rememberSaving()
    ActionSheet("Settle up", onDismiss) {
        SheetData("settle-" + contact.id, load = { api.entryForm().groups.filter { it.title in BUDGET_GROUPS } }) { groups: List<PickGroup> ->
            Text(
                (if (theyOwe) "${contact.name} pays you back" else "You pay ${contact.name} back") +
                    ". All of it is " + withCurrency(formatMoney(net, books.grouping).trimStart('−'), books.currency) + ".",
                color = t.muted,
                style = MaterialTheme.typography.bodyMedium,
            )
            MoneyField(amount, { amount = it }, "Amount", books)
            PickField(if (theyOwe) "Paid into" else "Paid from", groups, account, books) { account = it }
            SaveButton("Settle up", saving) {
                val a = account
                when {
                    amount.isEmpty() -> saving.problem = "Enter an amount"
                    a == null -> saving.problem = if (theyOwe) "Choose where it came in" else "Choose where it went from"
                    else -> saving.run {
                        api.settle(contact.id, theyPay = theyOwe, amount, a)
                        onDismiss()
                        done("Settled")
                    }
                }
            }
        }
    }
}
