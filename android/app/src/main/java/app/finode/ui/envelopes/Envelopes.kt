package app.finode.ui.envelopes

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.SuggestionChip
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.data.api.EnvelopeLine
import app.finode.data.api.EnvelopeMerge
import app.finode.data.api.EnvelopeMoveBody
import app.finode.data.api.EnvelopeRowRead
import app.finode.data.api.EnvelopeView
import app.finode.data.api.EnvelopesView
import app.finode.data.api.PickGroup
import app.finode.data.api.PickOption
import app.finode.money.MINUS
import app.finode.money.Sign
import app.finode.money.formatMoney
import app.finode.money.monthLabel
import app.finode.money.signOf
import app.finode.money.signedMoney
import app.finode.money.withCurrency
import app.finode.ui.accounts.NewAccountSheet
import app.finode.ui.components.ActionButton
import app.finode.ui.components.ActionSheet
import app.finode.ui.components.Books
import app.finode.ui.components.BudgetBar
import app.finode.ui.components.CardBars
import app.finode.ui.components.Done
import app.finode.ui.components.EmptyAction
import app.finode.ui.components.EmptyPage
import app.finode.ui.components.FigureFont
import app.finode.ui.components.FinIcon
import app.finode.ui.components.HeroCard
import app.finode.ui.components.HeroFigure
import app.finode.ui.components.ListCell
import app.finode.ui.components.ListPiece
import app.finode.ui.components.ListRow
import app.finode.ui.components.Loaded
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.MoneyField
import app.finode.ui.components.MonthChip
import app.finode.ui.components.Open
import app.finode.ui.components.PageList
import app.finode.ui.components.PickField
import app.finode.ui.components.SaveButton
import app.finode.ui.components.SheetData
import app.finode.ui.components.byDay
import app.finode.ui.components.emptyPage
import app.finode.ui.components.emptyPeriod
import app.finode.ui.components.monthBarsOf
import app.finode.ui.components.periodLine
import app.finode.ui.components.quietMonth
import app.finode.ui.components.rememberSaving
import app.finode.ui.components.startAmount

// Classic envelopes (docs/developer/reference/budget.md, approved 2026-12-17): an envelope is a part of the budget
// seen as an account outside the ledger. What is in it carries on from month to month; a short envelope stays below zero until
// money is moved in. Every figure is the server's (/api/views/envelopes, /api/views/envelope/{id}); the sheets send
// what was typed and show the server's refusal in its own words.

/** Unallocated's id in the pickers: no envelope. */
private const val UNALLOCATED = "unallocated"

/** What Credit Dues (finode's own envelope) says under its name. It keeps money for what is owed on credit; money
 * moved out of it (living on credit for a while) leaves it short, like any envelope, until covered. */
fun creditLine(row: EnvelopeRowRead, money: (String) -> String): String {
    if (row.short) {
        val held = if (signOf(row.balance) == Sign.OUT) "0" else row.balance
        return "Holds ${money(held)} of ${money(row.owed ?: "0")} owed"
    }
    return when (signOf(row.balance)) {
        Sign.OUT -> "You have paid more than you owe"
        Sign.NONE -> "Nothing owed on credit"
        else -> "Kept for what you owe on credit"
    }
}

/** The figure an envelope's row shows: what is in it, or for a short Credit Dues what it is short by (below zero). */
fun rowFigure(row: EnvelopeRowRead): String = if (row.owed != null && row.short) "-${row.toCover}" else row.balance

/** A balance with its sign before the currency; no + for money in an envelope (as on the web). */
private fun balanceText(value: String, books: Books): String =
    signedMoney(value, books.grouping, books.currency, if (signOf(value) == Sign.OUT) Sign.OUT else Sign.NONE)

private fun plainMoney(value: String, books: Books): String =
    withCurrency(formatMoney(value, books.grouping).removePrefix(MINUS), books.currency)

private fun creditLine(row: EnvelopeRowRead, books: Books): String = creditLine(row) { plainMoney(it, books) }

/** What Cover, Fill and Move offer to take money from or put it in: Unallocated, then every envelope. */
private fun pots(unallocated: String?, rows: List<EnvelopeRowRead>): List<PickGroup> = listOf(
    PickGroup("", listOf(PickOption(UNALLOCATED, "Unallocated", balance = unallocated))),
    PickGroup("Envelopes", rows.map { PickOption(it.envelopeId, it.name, balance = it.balance) }),
)

/** What a move sheet starts with. */
private data class Moving(val title: String, val from: String, val to: String?, val amount: String = "")

/** A quiet heading over the card of envelopes, with what they hold together at the right. */
@Composable
private fun EnvelopeHeading(text: String, total: String, first: Boolean) {
    val muted = LocalTokens.current.muted
    Row(
        Modifier
            .fillMaxWidth()
            .padding(start = 16.dp, end = 16.dp, top = if (first) 0.dp else 22.dp, bottom = 8.dp)
            .semantics(mergeDescendants = true) { heading() },
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Text(text, color = muted, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
        Text(total, color = muted, fontFamily = FigureFont, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
    }
}

/** A line on the Envelopes page: a name over an optional [bar], the figure at the right, red only when [short], and the
 * line's one action ([trailing]). */
@Composable
private fun EnvelopeLineRow(
    name: String,
    figure: String?,
    short: Boolean = false,
    bar: Int? = null,
    onClick: (() -> Unit)? = null,
    trailing: (@Composable () -> Unit)? = null,
) {
    val t = LocalTokens.current
    ListCell(
        onClick = onClick,
        // One length for every envelope, so the bars compare whatever the figure beside them.
        supporting = bar?.let { left -> { Box(Modifier.widthIn(max = 132.dp).padding(top = 2.dp)) { BudgetBar(maxOf(left, 2)) } } },
        trailing = if (figure == null && trailing == null) null else ({
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                if (figure != null) {
                    Text(
                        figure,
                        color = if (short) t.negative else t.text,
                        fontFamily = FigureFont,
                        style = MaterialTheme.typography.bodyLarge,
                        fontWeight = FontWeight.SemiBold,
                        maxLines = 1,
                        softWrap = false,
                    )
                }
                trailing?.invoke()
            }
        }),
    ) { Text(name, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis) }
}

/** An envelope's row (2026-12-23): its name over a short bar of what is left of the last fill, and what is in it. No
 * icon: those are a category's (the owner's rule, 2026-12-23). [trailing] is Cover, on a short one. */
@Composable
fun EnvelopeRowView(row: EnvelopeRowRead, books: Books, onClick: () -> Unit, trailing: (@Composable () -> Unit)? = null) {
    EnvelopeLineRow(
        row.name,
        balanceText(rowFigure(row), books),
        short = row.short,
        bar = if (row.short) null else row.percent,
        onClick = onClick,
        trailing = trailing,
    )
}

/** A line's one action: filled for the lead (Fill, Take back), tonal for the rest. [says] is what it is called aloud. */
@Composable
private fun LineButton(text: String, lead: Boolean = false, says: String = text, onClick: () -> Unit) {
    val modifier = Modifier.widthIn(min = 76.dp).semantics { contentDescription = says }
    val padding = PaddingValues(horizontal = 16.dp)
    if (lead) {
        Button(onClick, modifier, contentPadding = padding) { Text(text, maxLines = 1) }
    } else {
        FilledTonalButton(onClick, modifier, contentPadding = padding) { Text(text, maxLines = 1) }
    }
}

/** What needs the person on the Envelopes page, a line each with its one action. */
sealed interface EnvelopeNeed {
    data class Unallocated(val amount: String) : EnvelopeNeed
    data class Short(val row: EnvelopeRowRead) : EnvelopeNeed
    data class ToSort(val count: Int, val total: String) : EnvelopeNeed
}

/** In this order; empty when nothing needs the person (the owner's choice, 2026-12-23: no card saying ₹0). */
fun envelopeNeeds(v: EnvelopesView): List<EnvelopeNeed> = buildList {
    if (signOf(v.unallocated) != Sign.NONE) add(EnvelopeNeed.Unallocated(v.unallocated))
    // Credit Dues goes short once money was moved out of it: it is covered with the other short envelopes.
    v.credit?.takeIf { it.short }?.let { add(EnvelopeNeed.Short(it)) }
    v.short.forEach { add(EnvelopeNeed.Short(it)) }
    if (v.toSort > 0) add(EnvelopeNeed.ToSort(v.toSort, v.toFileTotal))
}

/** The envelope holding most, when one holds anything (the server sends the fullest first): where Take back starts, and
 * Cover when nothing is unallocated. */
fun fullestEnvelope(v: EnvelopesView): EnvelopeRowRead? = v.rows.firstOrNull { signOf(it.balance) == Sign.IN }

/** Credit Dues on its own line: while it holds anything and is not short. */
fun creditRow(v: EnvelopesView): EnvelopeRowRead? = v.credit?.takeIf { !it.short && signOf(it.balance) != Sign.NONE }

// ---------------------------------------------------------------- Envelopes page

/** Envelopes ("Just the envelopes", the owner's choice, 2026-12-23): no hero. One card at the top holds only what needs
 * the person and is not there when nothing does; then every other envelope with what is in it, then Credit Dues while it
 * holds anything. A row opens the envelope's own page. */
@Composable
fun EnvelopesScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, done: Done) {
    var filling by remember { mutableStateOf(false) }
    var moving by remember { mutableStateOf<Moving?>(null) }
    // The name a new envelope's form starts with; empty: none yet; null: no form.
    var adding by rememberSaveable { mutableStateOf<String?>(null) }
    var addingAccount by rememberSaveable { mutableStateOf(false) }
    adding?.let { name -> EnvelopeFormSheet(api, { adding = null }, done, startName = name) }
    // Until the phone has books of its own or is signed in: someone with a new phone may have theirs on the server.
    val begun by produceState(true, changes) { value = api.begun() }
    if (addingAccount) NewAccountSheet(api, { addingAccount = false }, done)
    Loaded(changes, load = { api.envelopes() }, modifier = modifier) { v: EnvelopesView ->
        val t = LocalTokens.current
        val all = v.short + v.rows
        if (filling) FillEnvelopesSheet(api, books, v.unallocated, all, { filling = false }, done)
        moving?.let { m ->
            EnvelopeMoveSheet(api, books, m, pots(v.unallocated, all + listOfNotNull(v.credit)), { moving = null }, done)
        }
        PageList(
            modifier,
            "Envelopes",
            actions = {
                ActionButton("plus", "New envelope") { adding = "" }
                ActionButton("bell", "Coming up") { open("todo") }
            },
        ) {
            val needs = envelopeNeeds(v)
            itemsIndexed(needs) { i, need ->
                ListPiece(i, needs.size) {
                    when (need) {
                        is EnvelopeNeed.Unallocated -> {
                            val over = signOf(need.amount) == Sign.OUT
                            val fullest = fullestEnvelope(v)
                            EnvelopeLineRow("Unallocated", balanceText(need.amount, books), short = over) {
                                if (over && fullest != null) {
                                    LineButton("Take back", lead = true) {
                                        moving = Moving("Take back", fullest.envelopeId, UNALLOCATED, startAmount(need.amount))
                                    }
                                } else if (!over && v.hasBudgetAccounts && all.isNotEmpty()) {
                                    LineButton("Fill", lead = true, says = "Fill envelopes") { filling = true }
                                }
                            }
                        }
                        is EnvelopeNeed.Short -> EnvelopeRowView(need.row, books, onClick = { open("envelope/${need.row.envelopeId}") }) {
                            LineButton("Cover", says = "Cover ${need.row.name}") {
                                // With nothing in Unallocated the money has to come out of an envelope: the fullest, to begin with.
                                val from = if (signOf(v.unallocated) == Sign.IN) null else fullestEnvelope(v)?.envelopeId
                                moving = Moving("Cover ${need.row.name}", from ?: UNALLOCATED, need.row.envelopeId, startAmount(need.row.toCover))
                            }
                        }
                        is EnvelopeNeed.ToSort -> EnvelopeLineRow(
                            if (need.count == 1) "1 entry to sort" else "${need.count} entries to sort",
                            if (signOf(need.total) == Sign.NONE) null else plainMoney(need.total, books),
                            onClick = { open("to-sort") },
                        ) { LineButton("Sort") { open("to-sort") } }
                    }
                }
            }
            // The first step: an account to share out the money of, then an envelope.
            val alone = needs.isEmpty() && v.rows.isEmpty() && creditRow(v) == null
            if (!v.hasBudgetAccounts) {
                emptyPage(alone) {
                    EmptyPage(
                        "mail",
                        "Add your first account",
                        "Envelopes share out the money in your accounts. Start with your bank account or the cash you have.",
                        EmptyAction("Add account") { addingAccount = true },
                        other = if (begun) null else EmptyAction("I already use finode") { open("sign-in") },
                    )
                }
            } else if (v.rows.isEmpty() && v.short.isEmpty()) {
                emptyPage(alone) { FirstEnvelope { adding = it } }
            }
            if (v.showIntro && v.rows.isNotEmpty()) {
                item {
                    Text(
                        "Put money in an envelope for each thing you spend on. Spending comes out of it.",
                        color = t.muted,
                        style = MaterialTheme.typography.bodyMedium,
                        modifier = Modifier.padding(horizontal = 20.dp, vertical = 12.dp),
                    )
                }
            }
            if (v.rows.isNotEmpty()) {
                item { EnvelopeHeading("In envelopes", plainMoney(v.inEnvelopes, books), first = needs.isEmpty() && !v.showIntro) }
                itemsIndexed(v.rows, key = { _, x -> x.envelopeId }) { i, row ->
                    ListPiece(i, v.rows.size) {
                        EnvelopeRowView(row, books, onClick = { open("envelope/${row.envelopeId}") })
                    }
                }
            }
            // finode's own: entries fill and empty it; its page moves money in and out.
            creditRow(v)?.let { credit ->
                item {
                    ListPiece(0, 1, Modifier.padding(top = 12.dp)) {
                        EnvelopeRowView(credit, books, onClick = { open("envelope/${credit.envelopeId}") })
                    }
                }
            }
        }
    }
}

// ---------------------------------------------------------------- One envelope

/** One envelope's page, one month at a time (the owner's choice, 2026-12-25), chosen in the top bar and said under the
 * title as on a tag's list: what was in it at the month's end (today for this month), what the month started with, its
 * fills, spending and moves out, Fill and Move (this month only: they move money now), then that month's register by
 * day, each line with what was left in the envelope after it. The money carries over: a month only chooses what is looked
 * at. A spend opens its entry. */
@Composable
fun EnvelopeScreen(api: Api, books: Books, id: String, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit, done: Done) {
    var moving by remember { mutableStateOf<Moving?>(null) }
    // The envelope's name and note are edited here, and it is deleted here: envelopes are apart from categories
    // (2026-12-19).
    var menu by remember { mutableStateOf(false) }
    var editing by rememberSaveable { mutableStateOf(false) }
    var asking by remember { mutableStateOf(false) }
    var merging by rememberSaveable { mutableStateOf(false) }
    val saving = rememberSaving()
    if (editing) EnvelopeFormSheet(api, { editing = false }, done, envelopeId = id)
    // Which months the bars show.
    val bars = rememberLazyListState()
    // The month chosen; null: this one.
    var month by rememberSaveable(id) { mutableStateOf<String?>(null) }
    Loaded(id, changes, month, load = { api.envelope(id, month) }, modifier = modifier, gone = "envelope" to onBack) { v: EnvelopeView ->
        val t = LocalTokens.current
        val me = v.envelope
        val shown = v.month
        val thisMonth = books.today.substring(0, 7)
        // A short Credit Dues is not below zero: it holds less than is owed.
        // Nothing ever went in or out: no month to choose and no ₹0 card, only the first step (2026-12-27).
        val unused = v.lines.isEmpty() && v.nearest == null && signOf(me.balance) == Sign.NONE
        val below = signOf(shown.closing) == Sign.OUT || (shown.current && me.short)
        moving?.let { m ->
            EnvelopeMoveSheet(api, books, m, pots(null, listOf(me) + v.others + listOfNotNull(v.credit)), { moving = null }, done)
        }
        if (merging) {
            EnvelopeMergeSheet(api, books, me, v.others, { merging = false }) { said ->
                merging = false
                onBack() // this envelope is gone
                done(said)
            }
        }
        if (asking) {
            AlertDialog(
                onDismissRequest = { asking = false },
                title = { Text("Delete ${me.name}?") },
                text = { Text("An unused envelope goes for good. One with entries is closed instead.") },
                confirmButton = {
                    TextButton(onClick = {
                        asking = false
                        saving.run {
                            val answer = api.deleteEnvelope(id)
                            onBack()
                            done(if (answer.outcome == "deleted") "Envelope deleted" else "Envelope closed: it has entries")
                        }
                    }) { Text("Delete", color = t.danger) }
                },
                dismissButton = { TextButton(onClick = { asking = false }) { Text("Cancel") } },
            )
        }
        val numbered = v.lines.mapIndexed { i, line -> i to line }
        PageList(
            modifier,
            me.name,
            sub = if (unused) (if (v.closed) "closed" else null)
            else periodLine(monthLabel(shown.month, thisMonth), v.lines.size, "entry", "entries", if (v.closed) "closed" else null),
            onBack = onBack,
            actions = {
                if (!unused) MonthChip(shown.month, thisMonth, max = thisMonth) { month = it.takeIf { picked -> picked != thisMonth } }
                if (!v.system) Box {
                    ActionButton("more", "More") { menu = true }
                    DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                        DropdownMenuItem(text = { Text("Edit envelope") }, onClick = { menu = false; editing = true })
                        if (v.others.isNotEmpty()) {
                            DropdownMenuItem(text = { Text("Merge into…") }, onClick = { menu = false; merging = true })
                        }
                        DropdownMenuItem(text = { Text("Delete envelope", color = t.danger) }, onClick = { menu = false; asking = true })
                    }
                }
            },
        ) {
            saving.problem?.let { item { Text(it, color = t.danger, modifier = Modifier.padding(horizontal = 16.dp)) } }
            if (!unused) item {
                Column(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        Text(if (v.system && shown.current) creditLine(me, books) else "In this envelope", color = t.muted, style = MaterialTheme.typography.bodyLarge)
                        HeroFigure(balanceText(shown.closing, books), if (below) t.negative else t.text)
                        Text(
                            (if (shown.current) "Today" else "At the month's end") + " · started at " + balanceText(shown.opening, books),
                            color = t.muted,
                            style = MaterialTheme.typography.bodyMedium,
                        )
                        Fact(if (v.system) "Kept" else "Filled", shown.filled, books)
                        Fact(if (v.system) "Repaid" else "Spent", shown.spent, books)
                        if (signOf(shown.movedOut) != Sign.NONE) Fact("Moved out", shown.movedOut, books)
                        // Credit Dues has Fill and Move too (2026-12-23); a short one is covered by its shortfall.
                        if (!v.closed && shown.current) {
                            val fill = if (v.system && me.short) "Cover" else "Fill"
                            Row(Modifier.fillMaxWidth().padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                Button(
                                    onClick = { moving = Moving("$fill ${me.name}", UNALLOCATED, me.envelopeId, if (me.short) startAmount(me.toCover) else "") },
                                    modifier = Modifier.weight(1f).height(52.dp),
                                ) {
                                    FinIcon("plus", size = 20.dp, tint = t.onInk)
                                    Spacer(Modifier.padding(start = 6.dp))
                                    Text(fill, style = MaterialTheme.typography.bodyLarge)
                                }
                                OutlinedButton(
                                    onClick = { moving = Moving("Move from ${me.name}", me.envelopeId, v.others.firstOrNull()?.envelopeId) },
                                    modifier = Modifier.weight(1f).height(52.dp),
                                ) { Text("Move", style = MaterialTheme.typography.bodyLarge, color = t.text) }
                            }
                        }
                        CardBars(monthBarsOf(v.months), shown.month, books, bars) { month = it.takeIf { picked -> picked != thisMonth } }
                    }
                }
            }
            if (v.lines.isEmpty()) {
                val near = v.nearest
                when {
                    near != null -> emptyPeriod(quietMonth(shown.month, near, books.today, "entry")) {
                        month = near.substring(0, 7).takeIf { it != thisMonth }
                    }
                    !unused -> item {
                        // Only something dated in a month to come.
                        Text("Nothing in ${monthLabel(shown.month, thisMonth)}.", color = t.muted, modifier = Modifier.padding(horizontal = 20.dp, vertical = 16.dp))
                    }
                    v.system -> emptyPage {
                        EmptyPage("mail", "Nothing owed on credit", "When you spend on a credit card, the money for its bill is kept here until you pay it.")
                    }
                    else -> emptyPage {
                        EmptyPage(
                            "mail",
                            "This envelope is empty",
                            if (v.closed) "It was closed before anything went in or out."
                            else "Fill it to set money aside for ${me.name}. What you spend from it shows here.",
                            if (v.closed) null else EmptyAction("Fill envelope") { moving = Moving("Fill ${me.name}", UNALLOCATED, me.envelopeId, "") },
                        )
                    }
                }
            }
            byDay(numbered, books, date = { it.second.date }, key = { "line-${it.first}" }) { (_, line) ->
                LineRow(line, books, open)
            }
        }
    }
}

/** What went in or out of it in the month. */
@Composable
private fun Fact(label: String, value: String, books: Books) {
    val t = LocalTokens.current
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(label, color = t.muted, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
        Text(plainMoney(value, books), color = t.text, fontFamily = FigureFont, style = MaterialTheme.typography.bodyLarge)
    }
}

/** A register line: what happened and what was left after it; spending stays plain ink, as in every list. */
@Composable
private fun LineRow(line: EnvelopeLine, books: Books, open: Open) {
    val entry = line.transactionId
    ListRow(
        icon = null,
        title = line.title,
        line = "${balanceText(line.balance, books)} left",
        figure = balanceText(line.amount, books),
        onClick = entry?.let { tid -> { open("entry/$tid") } },
    )
}

// ---------------------------------------------------------------- Sheets

/** Cover, Fill and Move: money from one pot to another (Unallocated or an envelope). Taking more than an envelope
 * holds asks first ("it will be short"), then sends it anyway. */
@Composable
private fun EnvelopeMoveSheet(api: Api, books: Books, start: Moving, groups: List<PickGroup>, onDismiss: () -> Unit, done: Done) {
    val t = LocalTokens.current
    var from by rememberSaveable { mutableStateOf<String?>(start.from) }
    var to by rememberSaveable { mutableStateOf(start.to) }
    var amount by rememberSaveable { mutableStateOf(start.amount) }
    var short by rememberSaveable { mutableStateOf(false) }
    val saving = rememberSaving()
    val name = { id: String? -> groups.flatMap { it.options }.firstOrNull { it.id == id }?.label ?: "the envelope" }
    ActionSheet(start.title, onDismiss) {
        PickField("From", groups, from, books) { from = it; short = false }
        PickField("To", groups, to, books) { to = it }
        MoneyField(amount, { amount = it; short = false }, "Amount")
        if (short) Text("That is more than ${name(from)} holds: it will be short. Move it anyway?", color = t.negative, style = MaterialTheme.typography.bodyMedium)
        SaveButton(if (short) "Move anyway" else "Move money", saving) {
            val f = from
            val d = to
            when {
                f == null || d == null -> saving.problem = "Choose where the money comes from and goes"
                f == d -> saving.problem = "Choose two different places"
                amount.isEmpty() -> saving.problem = "Enter an amount"
                else -> saving.run {
                    val body = EnvelopeMoveBody(
                        fromEnvelopeId = f.takeIf { it != UNALLOCATED },
                        toEnvelopeId = d.takeIf { it != UNALLOCATED },
                        amount = amount,
                        allowShort = short,
                    )
                    try {
                        api.moveEnvelopeMoney(body)
                    } catch (e: ApiError) {
                        if (!short && (e.message ?: "").contains("would leave it short")) {
                            short = true
                            throw ApiError("Tap Move anyway to take it all the same.")
                        }
                        throw e
                    }
                    onDismiss()
                    done("Moved")
                }
            }
        }
    }
}

/** Merging an envelope into another: the one that stays is picked, the server says what it will hold (a dry run), then
 * it is done. */
@Composable
private fun EnvelopeMergeSheet(
    api: Api,
    books: Books,
    envelope: EnvelopeRowRead,
    others: List<EnvelopeRowRead>,
    onDismiss: () -> Unit,
    merged: Done,
) {
    val t = LocalTokens.current
    var into by rememberSaveable { mutableStateOf<String?>(null) }
    val saving = rememberSaving()
    val groups = listOf(
        PickGroup("Envelopes", others.map { PickOption(it.envelopeId, it.name, balance = it.balance) }),
    )
    ActionSheet("Merge ${envelope.name}", onDismiss) {
        PickField("Into", groups, into, books) { into = it; saving.problem = null }
        val target = into
        if (target != null) {
            SheetData("envelope-merge-$target", load = { api.envelopeMerge(envelope.envelopeId, target) }) { m: EnvelopeMerge ->
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    MergeLine(m.source, balanceText(m.balanceMoved, books))
                    MergeLine(m.into, balanceText(m.intoBalance, books))
                    HorizontalDivider(color = t.border)
                    MergeLine("${m.into} after merging", balanceText(m.balanceAfter, books))
                    Text(m.says, color = t.muted, style = MaterialTheme.typography.bodyMedium)
                    SaveButton("Merge into ${m.into}", saving) {
                        saving.run {
                            api.mergeEnvelope(envelope.envelopeId, target)
                            merged("${m.source} merged into ${m.into}")
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun MergeLine(name: String, figure: String) {
    val t = LocalTokens.current
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(name, color = t.text, style = MaterialTheme.typography.bodyLarge, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
        Text(figure, color = t.text, fontFamily = FigureFont, style = MaterialTheme.typography.bodyLarge)
    }
}

/** Fill envelopes: every envelope with an amount to put in from Unallocated, and "Same as last fill" per envelope and
 * for all of them at once. */
@Composable
private fun FillEnvelopesSheet(
    api: Api,
    books: Books,
    unallocated: String,
    envelopes: List<EnvelopeRowRead>,
    onDismiss: () -> Unit,
    done: Done,
) {
    val t = LocalTokens.current
    val amounts = remember { mutableStateMapOf<String, String>() }
    val saving = rememberSaving()
    val lastFill = { e: EnvelopeRowRead -> if (e.lastKind == "fill") startAmount(e.lastAmount).ifEmpty { null } else null }
    val withLast = envelopes.filter { lastFill(it) != null }
    ActionSheet("Fill envelopes", onDismiss) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Unallocated", color = t.muted, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
            Text(balanceText(unallocated, books), color = t.text, fontFamily = FigureFont, style = MaterialTheme.typography.bodyLarge)
        }
        if (withLast.isNotEmpty()) {
            TextButton(onClick = { withLast.forEach { e -> amounts[e.envelopeId] = lastFill(e) ?: "" } }) {
                Text("Same as last fill for all")
            }
        }
        envelopes.forEach { e ->
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(e.name, color = t.text, style = MaterialTheme.typography.bodyLarge, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                    Text(balanceText(e.balance, books), color = if (e.short) t.negative else t.muted, fontFamily = FigureFont, style = MaterialTheme.typography.bodyMedium)
                }
                MoneyField(amounts[e.envelopeId] ?: "", { amounts[e.envelopeId] = it }, "Fill ${e.name}")
                lastFill(e)?.let { last ->
                    TextButton(onClick = { amounts[e.envelopeId] = last }) { Text("Same as last fill · ${plainMoney(last, books)}") }
                }
            }
            HorizontalDivider(color = t.border)
        }
        SaveButton("Fill envelopes", saving) {
            val fills = amounts.filterValues { it.isNotEmpty() }
            if (fills.isEmpty()) {
                saving.problem = "Enter an amount for at least one envelope"
            } else {
                saving.run {
                    api.fillEnvelopes(fills)
                    onDismiss()
                    done("Filled")
                }
            }
        }
    }
}

/** Before the first envelope: what one is, and a few names to start from. Only names: an idea fills in nothing else (the
 * owner's choice, 2026-12-25). [add] opens the form with the name. */
@Composable
private fun FirstEnvelope(add: (String) -> Unit) {
    EmptyPage(
        "mail",
        "Make your first envelope",
        "An envelope holds money for one thing. What you spend on it comes out of it.",
        EmptyAction("New envelope") { add("") },
        ideas = {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally)) {
                for (name in listOf("Groceries", "Rent", "Eating out", "Travel")) {
                    SuggestionChip(onClick = { add(name) }, label = { Text(name) }, icon = { FinIcon("plus", size = 18.dp) })
                }
            }
        },
    )
}
