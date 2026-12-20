package app.finode.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.AcceptBill
import app.finode.api.AccountFormView
import app.finode.api.Api
import app.finode.api.CategoryUpdate
import app.finode.api.CategoryFormView
import app.finode.api.EnvelopeInfo
import app.finode.api.NewEnvelope
import app.finode.api.AccountUpdate
import app.finode.api.ApiError
import app.finode.api.NewAccount
import app.finode.api.NewCategory
import app.finode.api.PersonView
import app.finode.api.PickGroup
import app.finode.api.Proposal
import app.finode.api.ProposalFormView
import app.finode.api.Settle
import app.finode.entry.BUDGET_GROUPS
import app.finode.entry.optionOf
import app.finode.money.Sign
import app.finode.money.cleanAmount
import app.finode.money.formatMoney
import app.finode.money.signOf
import app.finode.money.withCurrency
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

// The actions a page offers, each in a bottom sheet: assign and move budget money, a new account or category, a bill
// sent by a linked person, settling up. Every rule stays on the server: a sheet sends what was typed and shows the
// server's refusal in its own words.

/** Called after a save, with what to say in the snackbar; the pages then read the books again. */
typealias Done = (String) -> Unit

/** A save in progress and its refusal. */
class Saving(private val scope: CoroutineScope, private val refused: () -> Unit = {}) {
    var busy by mutableStateOf(false)
        private set
    var problem by mutableStateOf<String?>(null)

    fun run(block: suspend () -> Unit) {
        if (busy) return
        problem = null
        busy = true
        scope.launch {
            try {
                block()
            } catch (e: ApiError) {
                refused()
                problem = e.message
            } finally {
                busy = false
            }
        }
    }
}

@Composable
fun rememberSaving(): Saving {
    val scope = rememberCoroutineScope()
    // A refusal gives a warning tap under the finger (2026-12-12), as a save gives a firm one (App.kt).
    val haptics = LocalHapticFeedback.current
    return remember { Saving(scope) { haptics.performHapticFeedback(HapticFeedbackType.Reject) } }
}

/** An amount as the sheet starts it: the figure without its sign, or empty for nothing. */
private fun startAmount(value: String?): String {
    val clean = cleanAmount((value ?: "").trimStart('-', '−'), 2)
    return if (clean.any { it in '1'..'9' }) clean else ""
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ActionSheet(title: String, onDismiss: () -> Unit, content: @Composable ColumnScope.() -> Unit) {
    val t = LocalTokens.current
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = t.bg,
    ) {
        Column(
            Modifier.fillMaxWidth().imePadding().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(title, style = MaterialTheme.typography.headlineSmall, color = t.text)
            content()
        }
    }
}

@Composable
private fun SheetLoading() {
    Box(Modifier.fillMaxWidth().height(160.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
}

/** What a sheet needs from the server before it can show, with a retry when it could not be read. */
@Composable
internal fun <T : Any> SheetData(key: Any, load: suspend () -> T, content: @Composable (T) -> Unit) {
    var value by remember(key) { mutableStateOf<T?>(null) }
    var error by remember(key) { mutableStateOf<String?>(null) }
    var attempt by remember(key) { mutableStateOf(0) }
    LaunchedEffect(key, attempt) {
        error = null
        try {
            value = load()
        } catch (e: ApiError) {
            error = e.message
        }
    }
    val v = value
    val message = error
    when {
        v != null -> content(v)
        message != null -> LoadError(message) { attempt++ }
        else -> SheetLoading()
    }
}

@Composable
fun MoneyField(value: String, onChange: (String) -> Unit, label: String) {
    FilledField(
        value = value,
        onValueChange = { onChange(cleanAmount(it, 2)) },
        label = { Text(label) },
        singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
        modifier = Modifier.fillMaxWidth(),
    )
}

@Composable
private fun DayField(value: String, onChange: (String) -> Unit, label: String, modifier: Modifier) {
    FilledField(
        value = value,
        onValueChange = { typed -> onChange(typed.filter { it.isDigit() }.take(2)) },
        label = { Text(label) },
        singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
        modifier = modifier,
    )
}

@Composable
fun SaveButton(label: String, saving: Saving, onClick: () -> Unit) {
    val t = LocalTokens.current
    saving.problem?.let { Text(it, color = t.danger) }
    Button(enabled = !saving.busy, onClick = onClick, modifier = Modifier.fillMaxWidth().padding(top = 4.dp).height(56.dp)) {
        Text(if (saving.busy) "Saving…" else label, fontSize = 16.sp)
    }
}

/** A picker group's heading: the categories under Expenses and Income are called what they are. */
internal fun groupTitle(title: String): String = when (title) {
    "Expenses" -> "Expense categories"
    "Income" -> "Income categories"
    else -> title
}

/** A field that opens a list of [groups] to pick one from. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PickField(label: String, groups: List<PickGroup>, selected: String?, books: Books, onPick: (String) -> Unit) {
    val t = LocalTokens.current
    var open by remember { mutableStateOf(false) }
    ChoiceField(label, optionOf(selected, groups)?.label) { open = true }
    if (!open) return
    ModalBottomSheet(onDismissRequest = { open = false }) {
        LazyColumn(Modifier.padding(horizontal = 16.dp).padding(bottom = 24.dp)) {
            groups.forEach { group ->
                item(key = "g-${group.title}") {
                    Text(groupTitle(group.title), color = t.muted, fontSize = 13.sp, modifier = Modifier.padding(top = 12.dp, bottom = 4.dp))
                }
                items(group.options, key = { "${group.title}-${it.id}" }) { option ->
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .clickable {
                                onPick(option.id)
                                open = false
                            }
                            .padding(vertical = 14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(option.label, color = t.text, modifier = Modifier.weight(1f))
                        option.balance?.let { Text(formatMoney(it, books.grouping), color = t.muted, fontFamily = FigureFont, fontSize = 14.sp) }
                    }
                    HorizontalDivider(color = t.border)
                }
            }
            if (groups.all { it.options.isEmpty() }) {
                item { Text("Nothing to choose yet.", color = t.muted, modifier = Modifier.padding(16.dp)) }
            }
        }
    }
}

// ---------------------------------------------------------------- Accounts and categories

/** A new account. */
@Composable
fun NewAccountSheet(api: Api, onDismiss: () -> Unit, done: Done) = AccountSheet(api, onDismiss, done)

/**
 * The account form: a new account picks its type (kept for good: it decides the budget); editing keeps it. A name, a
 * note, what is in it or owed today (a change is recorded as an adjustment), and a card's bill days and rounding.
 */
@Composable
fun AccountSheet(api: Api, onDismiss: () -> Unit, done: Done, accountId: String? = null) {
    ActionSheet(if (accountId == null) "New account" else "Edit account", onDismiss) {
        SheetData("account-form-$accountId", load = { api.accountForm(accountId) }) { form: AccountFormView ->
            AccountFields(api, form, accountId, onDismiss, done)
        }
    }
}

@Composable
private fun AccountFields(api: Api, form: AccountFormView, accountId: String?, onDismiss: () -> Unit, done: Done) {
    val t = LocalTokens.current
    var type by rememberSaveable { mutableStateOf(form.type) }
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
        fontSize = 13.sp,
    )
    FilledField(name, { name = it }, label = { Text("Name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
    FilledField(details, { details = it }, label = { Text("Note") }, modifier = Modifier.fillMaxWidth())
    MoneyField(balance, { balance = it }, if (owed) "Amount you owe now" else "Balance today")
    if (form.editing) Text("A new balance is recorded as an adjustment.", color = t.muted, fontSize = 13.sp)
    if (card) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            DayField(statementDay, { statementDay = it }, "Statement day", Modifier.weight(1f))
            DayField(dueDay, { dueDay = it }, "Due day", Modifier.weight(1f))
        }
        Text("The bank rounds the bill", color = t.muted, fontSize = 13.sp)
        KindToggle(listOf("none" to "Not at all", "nearest" to "To nearest", "up" to "Up"), rounding) { rounding = it }
    }
    SaveButton(if (form.editing) "Save changes" else "Add account", saving) {
        val chosen = type
        when {
            chosen == null -> saving.problem = "Choose a type"
            name.isBlank() -> saving.problem = "Give it a name"
            accountId != null -> saving.run {
                api.updateAccount(
                    accountId,
                    AccountUpdate(
                        name = name.trim(),
                        details = details.trim(),
                        balance = balance.takeIf { it.isNotEmpty() && it != startBalance },
                        statementDay = statementDay.toIntOrNull().takeIf { card },
                        dueDay = dueDay.toIntOrNull().takeIf { card },
                        billRounding = rounding.takeIf { card },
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

/** A new category of one kind (`expense` or `income`, as the Categories tab shows). */
@Composable
fun NewCategorySheet(api: Api, tab: String, onDismiss: () -> Unit, done: Done) = CategoryFormSheet(api, tab, onDismiss, done)

/** The category form: a name, one of finode's icons (the built-in Uncategorised keeps its own) and a note. */
@Composable
fun CategoryFormSheet(api: Api, tab: String, onDismiss: () -> Unit, done: Done, categoryId: String? = null) {
    val kind = if (tab == "income") "income" else "expense"
    val title = if (categoryId != null) "Edit category" else "New $kind category"
    ActionSheet(title, onDismiss) {
        SheetData("category-form-$categoryId", load = { api.categoryForm(categoryId, tab) }) { form: CategoryFormView ->
            NameIconFields(
                form.name, form.details, form.icon, form.tint, form.iconFixed, form.tints,
                button = if (categoryId != null) "Save changes" else "Add category",
            ) { name, note, icon, tint ->
                if (categoryId != null) {
                    api.updateCategory(
                        categoryId,
                        CategoryUpdate(name, note, icon.takeIf { !form.iconFixed }, tint = tint, sendsTint = !form.iconFixed && tint != form.tint),
                    )
                    onDismiss()
                    done("Category saved")
                } else {
                    api.newCategory(NewCategory(name, kind, icon ?: "", tint = tint, details = note.ifEmpty { null }))
                    onDismiss()
                    done("Category added")
                }
            }
        }
    }
}

/** An envelope's form (2026-12-19: envelopes are apart from categories): a name, one of finode's icons, a colour and
 * a note. Opened without an id it adds one. */
@Composable
fun EnvelopeFormSheet(api: Api, onDismiss: () -> Unit, done: Done, envelopeId: String? = null) {
    ActionSheet(if (envelopeId != null) "Edit envelope" else "New envelope", onDismiss) {
        SheetData("envelope-form-$envelopeId", load = { envelopeId?.let { api.envelopeInfo(it) } ?: EnvelopeInfo() }) { info: EnvelopeInfo ->
            NameIconFields(
                info.name, info.details, info.icon.ifEmpty { null }, info.tint, iconFixed = false, tints = CategoryFormView().tints,
                button = if (envelopeId != null) "Save changes" else "Add envelope",
            ) { name, note, icon, tint ->
                if (envelopeId != null) {
                    api.updateEnvelope(envelopeId, CategoryUpdate(name, note, icon, tint = tint, sendsTint = tint != info.tint))
                    onDismiss()
                    done("Envelope saved")
                } else {
                    api.newEnvelope(NewEnvelope(name, icon ?: "", tint = tint, details = note.ifEmpty { null }))
                    onDismiss()
                    done("Envelope added")
                }
            }
        }
    }
}

/** A name, a note, one of finode's icons and a colour: the form of a category and of an envelope. [save] gets the
 * trimmed name and note, the icon and the colour. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun NameIconFields(
    startName: String,
    startDetails: String?,
    startIcon: String?,
    startTint: String?,
    iconFixed: Boolean,
    tints: List<String>,
    button: String,
    save: suspend (String, String, String?, String?) -> Unit,
) {
    val t = LocalTokens.current
    var name by rememberSaveable { mutableStateOf(startName) }
    var details by rememberSaveable { mutableStateOf(startDetails ?: "") }
    var icon by rememberSaveable { mutableStateOf(startIcon) }
    var tint by rememberSaveable { mutableStateOf(startTint) }
    val saving = rememberSaving()
    FilledField(name, { name = it }, label = { Text("Name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
    FilledField(details, { details = it }, label = { Text("Note") }, modifier = Modifier.fillMaxWidth())
    SaveButton(button, saving) {
        when {
            name.isBlank() -> saving.problem = "Give it a name"
            icon == null && !iconFixed -> saving.problem = "Choose an icon"
            else -> saving.run { save(name.trim(), details.trim(), icon, tint) }
        }
    }
    if (iconFixed) return
    // The colour (2026-12-13, the owner's choice): the chosen icon in each tint, after Automatic (the icon's own).
    Text("Colour", color = t.muted, fontSize = 13.sp, modifier = Modifier.padding(top = 4.dp))
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        (listOf<String?>(null) + tints).forEach { each ->
            val on = each == tint
            Box(
                Modifier
                    .size(48.dp)
                    .clip(CircleShape)
                    .border(2.dp, if (on) t.text else Color.Transparent, CircleShape)
                    .clickable(onClickLabel = each?.replaceFirstChar { it.uppercase() } ?: "Automatic") { tint = each },
                contentAlignment = Alignment.Center,
            ) {
                IconTile(icon ?: "tag", size = 38.dp, tint = each)
                if (each == null) {
                    Text(
                        "Auto",
                        color = t.muted,
                        fontSize = 9.sp,
                        fontWeight = FontWeight.SemiBold,
                        modifier = Modifier.align(Alignment.BottomCenter).clip(CircleShape).background(t.surface).padding(horizontal = 3.dp),
                    )
                }
            }
        }
    }
    IconBook.groups.forEach { (group, icons) ->
        Text(group, color = t.muted, fontSize = 13.sp, modifier = Modifier.padding(top = 4.dp))
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            icons.forEach { each ->
                val on = each == icon
                Box(
                    Modifier
                        .size(48.dp)
                        .clip(RoundedCornerShape(if (on) 24.dp else 14.dp))
                        .background(if (on) t.text else t.container)
                        .border(1.dp, if (on) t.text else t.container, RoundedCornerShape(if (on) 24.dp else 14.dp))
                        .clickable(onClickLabel = each) { icon = each },
                    contentAlignment = Alignment.Center,
                ) { FinIcon(each, size = 22.dp, tint = if (on) t.onInk else t.text) }
            }
        }
    }
}

// ---------------------------------------------------------------- People

/** A bill a linked person sent: accept it into your own books with your own category (and account, if you paid some),
 * or decline it quietly. */
@Composable
fun AcceptBillSheet(api: Api, books: Books, proposal: Proposal, onDismiss: () -> Unit, done: Done) {
    val t = LocalTokens.current
    var category by rememberSaveable { mutableStateOf<String?>(null) }
    var account by rememberSaveable { mutableStateOf<String?>(null) }
    val saving = rememberSaving()
    ActionSheet(proposal.description, onDismiss) {
        SheetData(proposal.id, load = { api.proposalForm(proposal.id) }) { form: ProposalFormView ->
            val p = form.proposal
            fun money(v: String) = withCurrency(formatMoney(v, books.grouping), books.currency)
            Text("From ${p.fromName}. Your share is ${money(p.share)}.", color = t.text, fontSize = 15.sp)
            if (signOf(p.paid) != Sign.NONE) Text("You paid ${money(p.paid)} of it.", color = t.muted, fontSize = 14.sp)
            PickField("Spent on", form.categories, category, books) { category = it }
            if (form.accounts.isNotEmpty()) PickField("Paid from", form.accounts, account, books) { account = it }
            SaveButton("Accept", saving) {
                val c = category
                when {
                    c == null -> saving.problem = "Choose what it was spent on"
                    form.accounts.isNotEmpty() && account == null -> saving.problem = "Choose where you paid from"
                    else -> saving.run {
                        api.acceptBill(AcceptBill(p.id, c, account))
                        onDismiss()
                        done("Bill accepted")
                    }
                }
            }
            TextButton(
                enabled = !saving.busy,
                onClick = {
                    saving.run {
                        api.declineBill(p.id)
                        onDismiss()
                        done("Declined")
                    }
                },
                modifier = Modifier.fillMaxWidth(),
            ) { Text("Decline", color = t.danger) }
        }
    }
}

/** Settle up with a person: they pay you back what they owe, or you pay back what you owe; the oldest amounts clear
 * first, and never more than is owed. */
@Composable
fun SettleUpSheet(api: Api, books: Books, person: PersonView, onDismiss: () -> Unit, done: Done) {
    val t = LocalTokens.current
    // What is owed inside the budget; outside it is settled from the Add screen.
    val net = person.insideNet ?: person.net
    val theyOwe = signOf(net) == Sign.IN
    var amount by rememberSaveable { mutableStateOf(startAmount(net)) }
    var account by rememberSaveable { mutableStateOf<String?>(null) }
    val saving = rememberSaving()
    ActionSheet("Settle up", onDismiss) {
        SheetData("settle-" + person.id, load = { api.entryForm().groups.filter { it.title in BUDGET_GROUPS } }) { groups: List<PickGroup> ->
            Text(
                (if (theyOwe) "${person.name} pays you back" else "You pay ${person.name} back") +
                    ". All of it is " + withCurrency(formatMoney(net, books.grouping).trimStart('−'), books.currency) + ".",
                color = t.muted,
                fontSize = 14.sp,
            )
            MoneyField(amount, { amount = it }, "Amount")
            PickField(if (theyOwe) "Paid into" else "Paid from", groups, account, books) { account = it }
            SaveButton("Settle up", saving) {
                val a = account
                when {
                    amount.isEmpty() -> saving.problem = "Enter an amount"
                    a == null -> saving.problem = if (theyOwe) "Choose where it came in" else "Choose where it went from"
                    else -> saving.run {
                        api.settle(person.id, Settle(if (theyOwe) "received" else "sent", amount, a))
                        onDismiss()
                        done("Settled")
                    }
                }
            }
        }
    }
}
