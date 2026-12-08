package app.finode.ui

import app.finode.lock.AppLock
import androidx.compose.ui.platform.LocalContext
import androidx.compose.material3.Switch
import androidx.compose.foundation.background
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
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Text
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
import androidx.compose.ui.unit.sp
import app.finode.api.AccountCard
import app.finode.api.AccountsView
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.BudgetView
import app.finode.api.CategoriesView
import app.finode.money.Sign
import app.finode.money.formatMoney
import app.finode.money.monthName
import app.finode.money.shortDate
import app.finode.money.signOf
import app.finode.money.signedMoney
import app.finode.money.withCurrency

/** Reads a view (again whenever [keys] change) and shows it; a spinner meanwhile, the error with Try again on failure. */
@Composable
fun <T : Any> Loaded(vararg keys: Any?, load: suspend () -> T, modifier: Modifier = Modifier, content: @Composable (T) -> Unit) {
    var value by remember { mutableStateOf<T?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(*keys, attempt) {
        error = null
        try {
            value = load()
        } catch (e: ApiError) {
            error = e.message
        }
    }
    val v = value
    if (v == null) {
        Box(modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            val message = error
            if (message != null) LoadError(message) { attempt++ } else CircularProgressIndicator()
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
fun BudgetsScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, avatar: @Composable () -> Unit) {
    Loaded(changes, load = { api.budget() }, modifier = modifier) { v: BudgetView ->
        val t = LocalTokens.current
        PageList(modifier) {
            item { PageTitle("Budgets", actions = { avatar() }) }
            item {
                Column(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("Ready to assign", color = t.muted, fontSize = 15.sp, modifier = Modifier.weight(1f))
                            Pill(monthName(v.month))
                        }
                        val negative = v.readyToAssign.startsWith("-")
                        HeroFigure(
                            signedMoney(v.readyToAssign, books.grouping, books.currency, if (negative) Sign.OUT else Sign.NONE),
                            if (negative) t.negative else t.text,
                        )
                        Text("Assign and move money on the web for now.", color = t.muted, fontSize = 13.sp)
                    }
                }
            }
            item { SectionHeading("What's left", Modifier.padding(horizontal = 16.dp)) }
            if (v.rows.isEmpty()) {
                item { Text("No budget yet this month.", color = t.muted, modifier = Modifier.padding(16.dp)) }
            }
            items(v.rows, key = { it.categoryId }) { row ->
                Column(
                    Modifier.clickable { open("category/${row.categoryId}") }.padding(horizontal = 16.dp, vertical = 6.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                        IconTile(row.icon.ifEmpty { "circle-dashed" }, 36.dp)
                        Text(row.name, color = t.text, fontSize = 16.sp, modifier = Modifier.weight(1f))
                        Row {
                            Text(
                                formatMoney(row.activity, books.grouping),
                                color = if (row.over) t.negative else t.text,
                                fontFamily = FigureFont,
                                fontSize = 15.sp,
                            )
                            row.of?.let { Text(" / " + formatMoney(it, books.grouping), color = t.muted, fontFamily = FigureFont, fontSize = 15.sp) }
                        }
                    }
                    if (row.of != null) BudgetBar(row.percent, over = row.over)
                }
            }
        }
    }
}

// ---------------------------------------------------------------- Accounts

/** Accounts: net worth as the hero, then the accounts under their types in the person's order. */
@Composable
fun AccountsScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, avatar: @Composable () -> Unit, done: Done) {
    var adding by rememberSaveable { mutableStateOf(false) }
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
                        Text("Net worth", color = t.muted, fontSize = 15.sp)
                        val sign = signOf(v.netWorth)
                        Row(verticalAlignment = Alignment.Bottom) {
                            // The sign is small and grey with the currency (the owner's choice, 2026-12-07).
                            val symbol = withCurrency("", books.currency).takeUnless { it.startsWith(" ") } ?: ""
                            Text(sign.text + symbol, color = t.muted, fontFamily = FigureFont, fontSize = 22.sp)
                            Text(formatMoney(v.netWorth, books.grouping).removePrefix("−"), color = t.text, fontFamily = FigureFont, fontSize = 38.sp, maxLines = 1)
                        }
                        val held = signedMoney(v.inAccounts, books.grouping, books.currency, signOf(v.inAccounts)) + " in your accounts"
                        val cards = if (signOf(v.owedOnCards) == Sign.NONE) "" else
                            " · " + signedMoney(v.owedOnCards, books.grouping, books.currency, owedSign(v.owedOnCards, true)) + " on cards"
                        Text(held + cards, color = t.muted, fontSize = 13.sp)
                    }
                }
            }
            v.kinds.filter { !it.allClosed }.forEach { kind ->
                item(key = "k-${kind.type}") {
                    val outside = kind.type == "assets.investment" || kind.type == "liabilities.loan"
                    SectionHeading(kind.name + if (outside) " · outside the budget" else "", Modifier.padding(horizontal = 16.dp)) {
                        Text(
                            signedMoney(kind.total, books.grouping, books.currency, owedSign(kind.total, kind.owed)),
                            color = t.muted,
                            fontFamily = FigureFont,
                            fontSize = 13.sp,
                        )
                    }
                }
                items(kind.cards.filter { !it.closed }, key = { it.id }) { card ->
                    Box(Modifier.padding(horizontal = 16.dp)) { AccountRow(card, books) { open("account/${card.id}") } }
                }
            }
        }
    }
}

@Composable
private fun AccountRow(card: AccountCard, books: Books, onClick: () -> Unit) {
    val note = card.note?.let {
        when (it.kind) {
            "overdue" -> "Bill overdue"
            "due" -> "Bill due " + (it.on?.let { on -> shortDate(on, books.today) } ?: "")
            "empty" -> "No entries yet"
            else -> "No entry since " + (it.on?.let { on -> shortDate(on, books.today) } ?: "")
        }
    }
    ListRow(
        icon = card.icon,
        title = card.name,
        line = note,
        figure = signedMoney(card.balance, books.grouping, books.currency, owedSign(card.balance, card.owed)),
        onClick = onClick,
    )
}

// ---------------------------------------------------------------- Categories

/** Categories: spending and earning, each a plain list by name. */
@Composable
fun CategoriesScreen(api: Api, changes: Int, modifier: Modifier, open: Open, avatar: @Composable () -> Unit, done: Done) {
    var tab by rememberSaveable { mutableStateOf("expense") }
    var adding by rememberSaveable { mutableStateOf(false) }
    if (adding) NewCategorySheet(api, tab, { adding = false }, done)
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
                items(v.rows, key = { it.id }) { c ->
                    Box(Modifier.padding(horizontal = 16.dp)) { ListRow(icon = c.icon.ifEmpty { null }, title = c.name, line = c.details, onClick = { open("category/${c.id}") }) }
                }
            }
        }
    }
}

// ---------------------------------------------------------------- Settings

/** Settings: who is signed in, and signing out. The rest of the settings are on the web for now. */
@Composable
fun SettingsScreen(books: Books, email: String?, modifier: Modifier, open: Open, onBack: () -> Unit, onSignOut: () -> Unit) {
    val t = LocalTokens.current
    Column(modifier.fillMaxSize()) {
        PageTitle("Settings", onBack = onBack)
        Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            SettingRow("user", "Signed in as", email ?: "", first = true, last = false)
            SettingRow("tag", "Currency", books.currency ?: "", first = false, last = true)
        }
        Column(Modifier.padding(start = 16.dp, end = 16.dp, top = 12.dp)) {
            SettingRow("repeat", "Recurring", "Entries that repeat", first = true, last = true) { open("recurring") }
        }
        LockSetting()
        Text(
            "Your other settings, import, export and backup are in finode on the web.",
            color = t.muted,
            fontSize = 13.sp,
            modifier = Modifier.padding(16.dp),
        )
        Spacer(Modifier.weight(1f))
        Box(Modifier.padding(16.dp)) { ConnectedButtons(listOf(GroupButton("Sign out", onClick = onSignOut))) }
        Spacer(Modifier.height(24.dp))
    }
}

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
private fun LockSetting() {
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
