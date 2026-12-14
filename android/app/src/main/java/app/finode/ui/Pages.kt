package app.finode.ui

import app.finode.lock.AppLock
import android.Manifest
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import app.finode.remind.BillReminders
import androidx.compose.ui.platform.LocalContext
import androidx.compose.material3.Switch
import androidx.compose.foundation.background
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.Dp
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Icon
import androidx.compose.ui.res.painterResource
import app.finode.R
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import app.finode.api.CategoryRowRead
import androidx.compose.material3.AlertDialog
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.sp
import app.finode.api.AccountCard
import app.finode.api.AccountsView
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.BudgetView
import app.finode.api.savedCopy
import app.finode.api.CategoriesView
import app.finode.money.Sign
import app.finode.money.formatMoney
import app.finode.money.shortDate
import app.finode.money.signOf
import app.finode.money.signedMoney
import app.finode.money.withCurrency

/** Reads a view (again whenever [keys] change) and shows it. The copy the phone kept of it shows at once, and the
 * server's answer replaces it when it comes (2026-12-13: pages open instantly); placeholder shapes only when the phone
 * has no copy yet, the error with Try again only when there is nothing to show. [fresh] waits for the server: for a
 * form whose fields start from what it reads. */
@Composable
fun <T : Any> Loaded(vararg keys: Any?, load: suspend () -> T, modifier: Modifier = Modifier, fresh: Boolean = false, content: @Composable (T) -> Unit) {
    var value by remember { mutableStateOf<T?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(*keys, attempt) {
        error = null
        if (!fresh) savedCopy(load)?.let { value = it }
        try {
            value = load()
        } catch (e: ApiError) {
            // What is showing stays (the phone's copy, offline); the error only where there is nothing.
            if (value == null) error = e.message
        }
    }
    val v = value
    if (v == null) {
        Box(modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
            val message = error
            if (message != null) LoadError(message) { attempt++ } else Placeholder()
        }
    } else {
        content(v)
    }
}

/** A page's scrolling list, with room at the bottom for the Add button. */
@Composable
fun PageList(modifier: Modifier, content: LazyListScope.() -> Unit) {
    LazyColumn(modifier.fillMaxSize()) {
        content()
        item { Spacer(Modifier.height(96.dp)) }
    }
}

/** A balance signed as it stands for the person: "+" held, "−" owed (and the other way once past zero). */
fun owedSign(balance: String, owed: Boolean): Sign {
    val sign = signOf(balance)
    if (!owed || sign == Sign.NONE) return sign
    return if (sign == Sign.IN) Sign.OUT else Sign.IN
}

// ---------------------------------------------------------------- Budgets

/** Budgets: Ready to assign as the hero, then each category's spent of what there was, with its wavy bar. */
@Composable
fun BudgetsScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, avatar: @Composable () -> Unit, done: Done) {
    var month by rememberSaveable { mutableStateOf<String?>(null) }
    var explaining by remember { mutableStateOf(false) }
    var categorising by remember { mutableStateOf(false) }
    var filed by remember { mutableStateOf(false) }
    val saving = rememberSaving()
    if (categorising) {
        CategoriseSheet(api, books, onFiled = { filed = true }) {
            categorising = false
            if (filed) {
                filed = false
                done("Categorised")
            }
        }
    }
    Loaded(changes, month, load = { api.budget(month) }, modifier = modifier) { v: BudgetView ->
        val t = LocalTokens.current
        val thisMonth = books.today.substring(0, 7)
        PageList(modifier) {
            item { PageTitle("Budgets", actions = { avatar() }) }
            item {
                Column(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("Ready to assign", color = t.muted, fontSize = 15.sp)
                            if (v.sum != null) CaretButton("What Ready to assign is made of") { explaining = true }
                            Spacer(Modifier.weight(1f))
                            // Budgets can look ahead: money is assigned to later months here.
                            MonthChip(v.month, thisMonth) { month = it.takeIf { picked -> picked != thisMonth } }
                        }
                        val negative = v.readyToAssign.startsWith("-")
                        HeroFigure(
                            signedMoney(v.readyToAssign, books.grouping, books.currency, if (negative) Sign.OUT else Sign.NONE),
                            if (negative) t.negative else t.text,
                        )
                        if (signOf(v.overspent) != Sign.NONE) {
                            Text("Overspent " + withCurrency(formatMoney(v.overspent, books.grouping), books.currency) + " in all", color = t.negative, fontSize = 13.sp)
                        }
                        if (!v.hasBudgetAccounts) Text("Add a Cash or Credit account to start a budget.", color = t.muted, fontSize = 13.sp)
                    }
                }
            }
            v.toCategorise?.takeIf { it.count > 0 }?.let { waiting ->
                item {
                    Box(Modifier.padding(horizontal = 16.dp).padding(top = 8.dp)) {
                        CategoriseCard(waiting, books) { categorising = true }
                    }
                }
            }
            item {
                val buttons = buildList {
                    if (signOf(v.copyable) != Sign.NONE) {
                        add(
                            GroupButton("Copy last month's amounts", primary = true) {
                                saving.run {
                                    api.copyBudget(v.month)
                                    done("Copied last month's amounts")
                                }
                            },
                        )
                    }
                    add(GroupButton("Coming up") { open("todo") })
                }
                Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
                    ConnectedButtons(buttons)
                    saving.problem?.let { Text(it, color = t.danger) }
                }
            }
            item { SectionHeading("What's left", Modifier.padding(horizontal = 16.dp)) }
            if (v.rows.isEmpty()) {
                item { Text("No budget yet this month.", color = t.muted, modifier = Modifier.padding(16.dp)) }
            }
            itemsIndexed(v.rows, key = { _, x -> x.categoryId }) { i, row ->
                Column(
                    Modifier.listCardPiece(i, v.rows.size).clickable { open("category/${row.categoryId}") }
                        .padding(horizontal = 18.dp, vertical = 10.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                        IconTile(row.icon.ifEmpty { "circle-dashed" }, 36.dp, tint = row.tint)
                        Text(
                            row.name,
                            color = t.text,
                            fontSize = 16.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f),
                        )
                        // What is left, in words (2026-12-12, as on the web): "₹710 left", or "₹100 over" in red; a row with
                        // nothing to spend shows only what was spent. `available` is the server's, below zero when over.
                        val of = row.of
                        val short = row.available.startsWith("-")
                        Text(
                            if (of == null) formatMoney(row.activity, books.grouping)
                            else withCurrency(formatMoney(row.available.removePrefix("-"), books.grouping), books.currency) +
                                if (short) " over" else " left",
                            color = if (of != null && short) t.negative else t.text,
                            fontFamily = FigureFont,
                            fontSize = 15.sp,
                            fontWeight = FontWeight.SemiBold,
                            maxLines = 1,
                            softWrap = false,
                        )
                    }
                    row.of?.let { of ->
                        // The bar beside what was spent of what there was, quieter.
                        Row(
                            Modifier.padding(start = 50.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(12.dp),
                        ) {
                            Box(Modifier.weight(1f)) { BudgetBar(row.percent, over = row.over) }
                            Text(
                                formatMoney(row.activity, books.grouping) + " of " + formatMoney(of, books.grouping),
                                color = t.muted,
                                fontFamily = FigureFont,
                                fontSize = 13.sp,
                                maxLines = 1,
                                softWrap = false,
                            )
                        }
                    }
                }
            }
        }
        if (explaining) v.sum?.let { sum -> BudgetSumSheet(sum, books) { explaining = false } }
    }
}

/** What Ready to assign is made of. */
@Composable
private fun BudgetSumSheet(sum: app.finode.api.BudgetSum, books: Books, onDismiss: () -> Unit) {
    val t = LocalTokens.current
    ActionSheet("Ready to assign", onDismiss) {
        listOf(
            "Money in your budget's accounts" to signedMoney(sum.moneyInAccounts, books.grouping, books.currency, signOf(sum.moneyInAccounts)),
            "less set aside for card bills" to signedMoney(sum.reservedForCards, books.grouping, books.currency, Sign.NONE),
            "Available to assign" to signedMoney(sum.available, books.grouping, books.currency, signOf(sum.available)),
            "less assigned to later months" to signedMoney(sum.assignedToLaterMonths, books.grouping, books.currency, Sign.NONE),
        ).forEach { (label, value) ->
            Row(Modifier.fillMaxWidth()) {
                Text(label, color = t.text, fontSize = 15.sp, modifier = Modifier.weight(1f))
                Text(value, color = t.text, fontFamily = FigureFont, fontSize = 15.sp)
            }
        }
    }
}

// ---------------------------------------------------------------- Accounts

/** Accounts: net worth as the hero, then the accounts under their types in the person's order. */
@Composable
fun AccountsScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, avatar: @Composable () -> Unit, done: Done) {
    var adding by rememberSaveable { mutableStateOf(false) }
    var showClosed by rememberSaveable { mutableStateOf(false) }
    var explaining by remember { mutableStateOf(false) }
    if (adding) NewAccountSheet(api, { adding = false }, done)
    Loaded(changes, load = { api.accounts() }, modifier = modifier) { v: AccountsView ->
        val t = LocalTokens.current
        PageList(modifier) {
            item {
                PageTitle("Accounts", actions = {
                    ActionButton("plus", "New account") { adding = true }
                    avatar()
                })
            }
            item {
                Column(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("Net worth", color = t.muted, fontSize = 15.sp)
                            if (v.netWorthLines.isNotEmpty()) CaretButton("How net worth is worked out") { explaining = true }
                        }
                        val sign = signOf(v.netWorth)
                        Row(verticalAlignment = Alignment.Bottom) {
                            // The sign is small and grey with the currency (the owner's choice, 2026-12-07).
                            val symbol = withCurrency("", books.currency).takeUnless { it.startsWith(" ") } ?: ""
                            Text(sign.text + symbol, color = t.muted, fontFamily = FigureFont, fontSize = 28.sp, fontWeight = FontWeight.Medium)
                            Text(formatMoney(v.netWorth, books.grouping).removePrefix("−"), color = t.text, fontFamily = FigureFont, fontSize = 46.sp, fontWeight = FontWeight.SemiBold, letterSpacing = (-0.6).sp, maxLines = 1)
                        }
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
                            Text(held + cards, color = t.muted, fontSize = 13.sp)
                        }
                    }
                }
            }
            if (v.pinned.isNotEmpty()) {
                item(key = "pinned") { SectionHeading("Pinned", Modifier.padding(horizontal = 16.dp)) }
                itemsIndexed(v.pinned, key = { _, x -> "p-" + x.id }) { i, card ->
                    Box(Modifier.listCardPiece(i, v.pinned.size)) { AccountRow(card, books, withIcon = true) { open("account/${card.id}") } }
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
                            fontSize = 13.sp,
                        )
                    }
                }
                val cards = kind.cards.filter { showClosed || !it.closed }
                itemsIndexed(cards, key = { _, x -> x.id }) { i, card ->
                    Box(Modifier.listCardPiece(i, cards.size)) { AccountRow(card, books) { open("account/${card.id}") } }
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
        Text("Every account at what was paid, Reserve, Loan and people included.", color = t.muted, fontSize = 14.sp)
        v.netWorthLines.forEach { line ->
            Row(Modifier.fillMaxWidth()) {
                Text((if (line.owed) "less " else "") + line.name, color = t.text, fontSize = 15.sp, modifier = Modifier.weight(1f))
                Text(signedMoney(line.amount, books.grouping, books.currency, if (line.owed) Sign.OUT else signOf(line.amount)), color = t.text, fontFamily = FigureFont, fontSize = 15.sp)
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
    val note = card.note?.let {
        when (it.kind) {
            "overdue" -> "Bill overdue"
            "due" -> "Bill due " + (it.on?.let { on -> shortDate(on, books.today) } ?: "")
            "empty" -> "No entries yet"
            else -> "No entry since " + (it.on?.let { on -> shortDate(on, books.today) } ?: "")
        }
    }
    val icon = card.icon
    ListRow(
        icon = null,
        leading = if (withIcon && icon != null) ({ TypeIcon(icon, card.inBudget ?: true) }) else null,
        title = card.name + if (card.closed) " · closed" else "",
        line = note,
        figure = signedMoney(card.balance, books.grouping, books.currency, owedSign(card.balance, card.owed)),
        onClick = onClick,
        inCard = true,
    )
}

/** The budget's colour and the rest's (the owner's choice, 2026-12-14): the blue tile ink for Cash and Credit, the slate
 * (grey) one for Reserve and Loan. */
@Composable
fun budgetColour(inBudget: Boolean): Color {
    val t = LocalTokens.current
    return t.tints[if (inBudget) "blue" else "slate"]?.second ?: t.muted
}

/** An account type's Material Symbol (res/drawable/ic_type_*), bare, in the budget's colour or the rest's. The server
 * names the type by its icon in the shared set (category-icons.json `types`); here each becomes the platform's own. */
@Composable
fun TypeIcon(icon: String, inBudget: Boolean, size: Dp = 22.dp) {
    val drawable = when (icon) {
        "banknote" -> R.drawable.ic_type_cash
        "credit-card" -> R.drawable.ic_type_credit
        "trending-up" -> R.drawable.ic_type_reserve
        "landmark" -> R.drawable.ic_type_loan
        else -> null
    }
    if (drawable == null) {
        FinIcon(icon, size = size, tint = budgetColour(inBudget))
    } else {
        Icon(painterResource(drawable), contentDescription = null, tint = budgetColour(inBudget), modifier = Modifier.size(size))
    }
}

/** A line of the key under net worth: a small dot in its colour, then what it stands for and its total. */
@Composable
private fun KeyLine(colour: Color, text: String) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Box(Modifier.size(7.dp).clip(CircleShape).background(colour))
        Text(text, color = LocalTokens.current.muted, fontSize = 13.sp)
    }
}

// ---------------------------------------------------------------- Categories

/** Categories: spending and earning, each a plain list by name. */
@Composable
fun CategoriesScreen(api: Api, changes: Int, modifier: Modifier, open: Open, avatar: @Composable () -> Unit, done: Done) {
    var tab by rememberSaveable { mutableStateOf("expense") }
    var adding by rememberSaveable { mutableStateOf(false) }
    var chosen by remember { mutableStateOf<CategoryRowRead?>(null) }
    if (adding) NewCategorySheet(api, tab, { adding = false }, done)
    chosen?.let { c -> CategorySheet(api, c, tab, { chosen = null }, open, done) }
    Column(modifier.fillMaxSize()) {
        PageTitle("Categories", actions = {
            ActionButton("plus", "New category") { adding = true }
            avatar()
        })
        KindToggle(
            listOf("expense" to "Spending", "income" to "Earning"),
            tab,
            Modifier.padding(horizontal = 16.dp),
        ) { tab = it }
        Loaded(tab, changes, load = { api.categories(tab) }) { v: CategoriesView ->
            val t = LocalTokens.current
            PageList(Modifier) {
                if (v.rows.isEmpty()) item { Text("None yet.", color = t.muted, modifier = Modifier.padding(16.dp)) }
                itemsIndexed(v.rows, key = { _, x -> x.id }) { i, c ->
                    Box(Modifier.listCardPiece(i, v.rows.size)) {
                        ListRow(icon = c.icon.ifEmpty { null }, title = c.name, line = c.details, onClick = { chosen = c }, tint = c.tint, inCard = true)
                    }
                }
            }
        }
    }
}

/** A category's sheet, as on the web: its icon, name, kind and note, then Edit and Delete (asked first; one with
 * entries or a rule is closed instead). The built-in Uncategorised has no Delete. */
@Composable
private fun CategorySheet(api: Api, c: CategoryRowRead, tab: String, onDismiss: () -> Unit, open: Open, done: Done) {
    val t = LocalTokens.current
    var editing by remember { mutableStateOf(false) }
    var asking by remember { mutableStateOf(false) }
    val saving = rememberSaving()
    if (editing) {
        CategoryFormSheet(api, tab, { editing = false; onDismiss() }, done, categoryId = c.id)
        return
    }
    ActionSheet(c.name, onDismiss) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            if (c.icon.isNotEmpty()) IconTile(c.icon, tint = c.tint)
            Text(if (tab == "income") "Earning" else "Spending", color = t.muted, fontSize = 14.sp)
        }
        c.details?.let { Text(it, color = t.text, fontSize = 15.sp) }
        ConnectedButtons(
            listOf(
                GroupButton("Edit", primary = true) { editing = true },
                GroupButton("Entries") {
                    onDismiss()
                    open("category/${c.id}")
                },
            ),
        )
        saving.problem?.let { Text(it, color = t.danger) }
        if (!c.builtIn) TextButton(onClick = { asking = true }, modifier = Modifier.fillMaxWidth()) { Text("Delete", color = t.danger) }
    }
    if (asking) {
        AlertDialog(
            onDismissRequest = { asking = false },
            title = { Text("Delete ${c.name}?") },
            text = { Text("An unused category goes for good. One with entries or a recurring rule is closed instead; Restore brings it back.") },
            confirmButton = {
                TextButton(onClick = {
                    asking = false
                    saving.run {
                        val answer = api.deleteCategory(c.id)
                        onDismiss()
                        done(if (answer.outcome == "deleted") "Category deleted" else "Category closed: it has entries")
                    }
                }) { Text("Delete", color = t.danger) }
            },
            dismissButton = { TextButton(onClick = { asking = false }) { Text("Cancel") } },
        )
    }
}

// ---------------------------------------------------------------- Settings

/** A row of an expressive segmented list: the group's ends round, the rows between tight. */
@Composable
fun SettingRow(icon: String, label: String, value: String, first: Boolean, last: Boolean, onClick: (() -> Unit)? = null) {
    val t = LocalTokens.current
    val big = 24.dp
    val small = 6.dp
    val shape = RoundedCornerShape(
        topStart = if (first) big else small, topEnd = if (first) big else small,
        bottomStart = if (last) big else small, bottomEnd = if (last) big else small,
    )
    Row(
        Modifier
            .fillMaxWidth()
            .clip(shape)
            .background(t.surface)
            .then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        IconTile(icon)
        Text(label, color = t.text, fontSize = 16.sp, modifier = Modifier.weight(1f))
        Text(value, color = t.muted, fontSize = 15.sp)
    }
}

/** The app lock's switch: shown only where the phone has a fingerprint, face or screen lock to ask for. */
@Composable
internal fun LockSetting() {
    val t = LocalTokens.current
    val context = LocalContext.current
    if (!AppLock.available(context)) return
    var on by remember { mutableStateOf(AppLock.enabled(context)) }
    Row(
        Modifier
            .padding(horizontal = 16.dp, vertical = 12.dp)
            .fillMaxWidth()
            .clip(RoundedCornerShape(24.dp))
            .background(t.surface)
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        IconTile("key")
        Column(Modifier.weight(1f)) {
            Text("Lock finode", color = t.text, fontSize = 16.sp)
            Text("Ask for your fingerprint, face or screen lock when finode opens", color = t.muted, fontSize = 13.sp)
        }
        Switch(
            checked = on,
            onCheckedChange = {
                on = it
                AppLock.setEnabled(context, it)
            },
        )
    }
}

/** Card-bill reminders: a notification each morning for a card bill due within two days or overdue. Turning it on asks
 * the phone for leave to notify (Android 13 and later). */
@Composable
internal fun BillReminderSetting() {
    val t = LocalTokens.current
    val context = LocalContext.current
    var on by remember { mutableStateOf(BillReminders.enabled(context) && BillReminders.allowed(context)) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        on = granted
        BillReminders.setEnabled(context, granted)
    }
    Row(
        Modifier
            .padding(horizontal = 16.dp)
            .fillMaxWidth()
            .clip(RoundedCornerShape(24.dp))
            .background(t.surface)
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        IconTile("bell")
        Column(Modifier.weight(1f)) {
            Text("Card bill reminders", color = t.text, fontSize = 16.sp)
            Text("A morning reminder when a card bill is due within two days or overdue", color = t.muted, fontSize = 13.sp)
        }
        Switch(
            checked = on,
            onCheckedChange = { wanted ->
                if (wanted && !BillReminders.allowed(context) && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    ask.launch(Manifest.permission.POST_NOTIFICATIONS)
                } else {
                    on = wanted
                    BillReminders.setEnabled(context, wanted)
                }
            },
        )
    }
}
