package app.finode.ui.accounts

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.finode.data.api.AccountFormView
import app.finode.data.api.AccountUpdate
import app.finode.data.api.Api
import app.finode.data.api.NewAccount
import app.finode.ui.components.ActionSheet
import app.finode.ui.components.DayField
import app.finode.ui.components.Books
import app.finode.ui.components.Done
import app.finode.ui.components.KindToggle
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.MoneyField
import app.finode.ui.components.SaveButton
import app.finode.ui.components.SheetData
import app.finode.ui.components.rememberSaving
import app.finode.ui.entry.FilledField

/** A new account. */
@Composable
fun NewAccountSheet(api: Api, books: Books, onDismiss: () -> Unit, done: Done, startType: String? = null) = AccountSheet(api, books, onDismiss, done, startType = startType)

/**
 * The account form: a new account picks its type (kept for good: it decides the budget); editing keeps it. A name, a
 * note, what is in it or owed today (a change is recorded as an adjustment), and a card's bill days and rounding.
 */
@Composable
fun AccountSheet(api: Api, books: Books, onDismiss: () -> Unit, done: Done, accountId: String? = null, startType: String? = null) {
    ActionSheet(if (accountId == null) "New account" else "Edit account", onDismiss) {
        SheetData("account-form-$accountId", load = { api.accountForm(accountId) }) { form: AccountFormView ->
            AccountFields(api, books, form, accountId, startType, onDismiss, done)
        }
    }
}

@Composable
private fun AccountFields(api: Api, books: Books, form: AccountFormView, accountId: String?, startType: String?, onDismiss: () -> Unit, done: Done) {
    val t = LocalTokens.current
    var type by rememberSaveable { mutableStateOf(form.type ?: startType) }
    var name by rememberSaveable { mutableStateOf(form.name) }
    var details by rememberSaveable { mutableStateOf(form.details ?: "") }
    val startBalance = form.balance?.let { b -> if ('.' in b) b.trimEnd('0').trimEnd('.') else b } ?: ""
    var balance by rememberSaveable { mutableStateOf(startBalance) }
    var statementDay by rememberSaveable { mutableStateOf(form.statementDay?.toString() ?: "") }
    var dueDay by rememberSaveable { mutableStateOf(form.dueDay?.toString() ?: "") }
    var rounding by rememberSaveable { mutableStateOf(form.billRounding) }
    val saving = rememberSaving()
    if (!form.editing) KindToggle(form.types.map { it.key to it.name }, type ?: "") { type = it }
    val owed = type == "liabilities.cards" || type == "liabilities.loan"
    val card = type == "liabilities.cards"
    Text(
        when (type) {
            null -> "Choose its type. An account keeps its type for good."
            "assets.cash", "liabilities.cards" -> "Part of your budget."
            else -> "Outside your budget: money moving in or out of it says what it was for."
        },
        color = t.muted,
        style = MaterialTheme.typography.bodyMedium,
    )
    FilledField(name, { name = it }, label = { Text("Name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
    FilledField(details, { details = it }, label = { Text("Note") }, modifier = Modifier.fillMaxWidth())
    MoneyField(balance, { balance = it }, if (owed) "Amount you owe now" else "Balance today", books)
    if (form.editing) Text("A new balance is recorded as an adjustment.", color = t.muted, style = MaterialTheme.typography.bodyMedium)
    if (card) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            DayField(statementDay, { statementDay = it }, "Statement day", Modifier.weight(1f))
            DayField(dueDay, { dueDay = it }, "Due day", Modifier.weight(1f))
        }
        Text("The bank rounds the bill", color = t.muted, style = MaterialTheme.typography.bodyMedium)
        KindToggle(listOf("none" to "Not at all", "nearest" to "To nearest", "up" to "Up"), rounding) { rounding = it }
    }
    SaveButton(if (form.editing) "Save changes" else "Add account", saving) {
        val chosen = type
        when {
            chosen == null -> saving.problem = "Choose a type"
            name.isBlank() -> saving.problem = "Give it a name"
            accountId != null -> saving.run {
                val daysChanged = statementDay.toIntOrNull() != form.statementDay || dueDay.toIntOrNull() != form.dueDay
                api.updateAccount(
                    accountId,
                    AccountUpdate(
                        name = name.trim().takeIf { it != form.name },
                        details = details.trim().takeIf { it != (form.details ?: "") },
                        balance = balance.takeIf { it.isNotEmpty() && it != startBalance },
                        // The two days go together.
                        statementDay = statementDay.toIntOrNull().takeIf { card && daysChanged },
                        dueDay = dueDay.toIntOrNull().takeIf { card && daysChanged },
                        billRounding = rounding.takeIf { card && it != form.billRounding },
                    ),
                )
                onDismiss()
                done("Account saved")
            }
            else -> saving.run {
                api.newAccount(
                    NewAccount(
                        name = name.trim(),
                        type = chosen,
                        details = details.trim().ifEmpty { null },
                        balance = balance.ifEmpty { "0" },
                        statementDay = statementDay.toIntOrNull().takeIf { card },
                        dueDay = dueDay.toIntOrNull().takeIf { card },
                    ),
                )
                onDismiss()
                done("Account added")
            }
        }
    }
}
