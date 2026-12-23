package app.finode.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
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
import androidx.compose.ui.unit.sp
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.EnvelopeLine
import app.finode.api.EnvelopeMerge
import app.finode.api.EnvelopeMoveBody
import app.finode.api.EnvelopeRowRead
import app.finode.api.EnvelopeView
import app.finode.api.EnvelopesView
import app.finode.api.PickGroup
import app.finode.api.PickOption
import app.finode.money.MINUS
import app.finode.money.Sign
import app.finode.money.cleanAmount
import app.finode.money.formatMoney
import app.finode.money.shortDate
import app.finode.money.signOf
import app.finode.money.signedMoney
import app.finode.money.withCurrency

// Classic envelopes (docs/developer/envelopes.md, approved 2026-12-17): an envelope is a spending category seen as an
// account outside the ledger. What is in it carries on from month to month; a short envelope stays below zero until
// money is moved in. Every figure is the server's (/api/views/envelopes, /api/views/envelope/{id}); the sheets send
// what was typed and show the server's refusal in its own words.

/** Unallocated's id in the pickers: no envelope. */
private const val UNALLOCATED = "unallocated"

/** "Filled ₹5,000 · 1 Dec" / "Spent ₹412 · today": an envelope's last fill or spend. */
fun lastLine(row: EnvelopeRowRead, books: Books): String {
    val kind = row.lastKind
    val amount = row.lastAmount
    val day = row.lastDate
    if (kind == null || amount == null || day == null) return "Nothing in it yet"
    val whenText = if (day == books.today) "today" else shortDate(day, books.today)
    val what = if (kind == "fill") "Filled" else "Spent"
    return "$what ${withCurrency(formatMoney(amount, books.grouping), books.currency)} · $whenText"
}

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

/** An amount as a sheet starts it: the figure without its sign, or empty for nothing. */
private fun startAmount(value: String?): String {
    val clean = cleanAmount((value ?: "").trimStart('-', '−'), 2)
    return if (clean.any { it in '1'..'9' }) clean else ""
}

/** What Cover, Fill and Move offer to take money from or put it in: Unallocated, then every envelope. */
private fun pots(unallocated: String?, rows: List<EnvelopeRowRead>): List<PickGroup> = listOf(
    PickGroup("", listOf(PickOption(UNALLOCATED, "Unallocated", balance = unallocated))),
    PickGroup("Envelopes", rows.map { PickOption(it.envelopeId, it.name, balance = it.balance) }),
)

/** What a move sheet starts with. */
private data class Moving(val title: String, val from: String, val to: String?, val amount: String = "")

/** A quiet heading over a card of envelopes: "Short · ₹2,403 to cover". */
@Composable
private fun EnvelopeHeading(text: String) {
    Text(
        text.uppercase(),
        color = LocalTokens.current.muted,
        fontSize = 13.sp,
        fontWeight = FontWeight.SemiBold,
        modifier = Modifier.padding(start = 20.dp, end = 20.dp, top = 22.dp, bottom = 8.dp).semantics { heading() },
    )
}

/** An envelope's row: its name, last fill or spend and the bar of what is left of the last fill; what is in it at the
 * right, red only when short. No icon: those are a category's (the owner's rule, 2026-12-23). [trailing] is Cover, on a short one;
 * [says] the second line when it is not the last fill or spend (Credit Dues). */
@Composable
fun EnvelopeRowView(
    row: EnvelopeRowRead,
    books: Books,
    onClick: () -> Unit,
    says: String? = null,
    trailing: (@Composable () -> Unit)? = null,
) {
    val t = LocalTokens.current
    Row(
        Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 18.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(row.name, color = t.text, fontSize = 16.sp, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(says ?: if (row.short) "Overspent" else lastLine(row, books), color = t.muted, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            val percent = row.percent
            if (!row.short && percent != null) {
                Box(Modifier.padding(top = 4.dp)) { BudgetBar(maxOf(percent, 2)) }
            }
        }
        Text(
            balanceText(rowFigure(row), books),
            color = if (row.short) t.negative else t.text,
            fontFamily = FigureFont,
            fontSize = 15.sp,
            fontWeight = FontWeight.SemiBold,
            maxLines = 1,
            softWrap = false,
        )
        trailing?.invoke()
    }
}

// ---------------------------------------------------------------- Envelopes page

/** Envelopes: Unallocated as the hero with Fill envelopes, the short envelopes (each with Cover), then every other
 * envelope with what is in it. A row opens the envelope's own page. */
@Composable
fun EnvelopesScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, avatar: @Composable () -> Unit, done: Done) {
    var filling by remember { mutableStateOf(false) }
    var moving by remember { mutableStateOf<Moving?>(null) }
    var adding by rememberSaveable { mutableStateOf(false) }
    if (adding) EnvelopeFormSheet(api, { adding = false }, done)
    Loaded(changes, load = { api.envelopes() }, modifier = modifier) { v: EnvelopesView ->
        val t = LocalTokens.current
        val all = v.short + v.rows
        // Credit Dues goes short when money was moved out of it: it is listed, and covered, with the other short ones.
        val creditShort = v.credit?.takeIf { it.short }
        val short = listOfNotNull(creditShort) + v.short
        if (filling) FillEnvelopesSheet(api, books, v.unallocated, all, { filling = false }, done)
        moving?.let { m ->
            EnvelopeMoveSheet(api, books, m, pots(v.unallocated, all + listOfNotNull(v.credit)), { moving = null }, done)
        }
        PageList(modifier) {
            item {
                PageTitle("Envelopes", actions = {
                    ActionButton("plus", "New envelope") { adding = true }
                    ActionButton("bell", "Coming up") { open("todo") }
                    avatar()
                })
            }
            item {
                Column(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        Text("Unallocated", color = t.muted, fontSize = 15.sp)
                        val over = signOf(v.unallocated) == Sign.OUT
                        HeroFigure(balanceText(v.unallocated, books), if (over) t.negative else t.text)
                        Text(
                            if (over) "Over-allocated by ${plainMoney(v.unallocated, books)} · take some back from an envelope"
                            else "In your accounts and not in any envelope yet.",
                            color = if (over) t.negative else t.muted,
                            fontSize = 13.sp,
                        )
                        if (v.hasBudgetAccounts) {
                            Button(onClick = { filling = true }, modifier = Modifier.fillMaxWidth().padding(top = 6.dp).height(56.dp)) {
                                FinIcon("budget", size = 20.dp, tint = t.onInk)
                                Spacer(Modifier.padding(start = 8.dp))
                                Text("Fill envelopes", fontSize = 16.sp)
                            }
                        } else {
                            Text("No Cash or Credit account yet: envelopes hold the money in them. Add one on Accounts.", color = t.muted, fontSize = 13.sp)
                        }
                    }
                }
            }
            // finode's own: entries fill and empty it; its page moves money in and out.
            v.credit?.takeIf { !it.short }?.let { credit ->
                item {
                    Box(Modifier.padding(top = 12.dp).listCardPiece(0, 1)) {
                        EnvelopeRowView(credit, books, onClick = { open("envelope/${credit.envelopeId}") }, says = creditLine(credit, books))
                    }
                }
            }
            if (v.toSort > 0) {
                item {
                    Box(Modifier.padding(horizontal = 16.dp).padding(top = 8.dp)) {
                        ToSortCard(v.toSort, v.toFileTotal, books) { open("to-sort") }
                    }
                }
            }
            if (v.showIntro && v.hasBudgetAccounts) {
                item {
                    Text(
                        "Put money in an envelope for each thing you spend on. Spending comes out of it.",
                        color = t.muted,
                        fontSize = 14.sp,
                        modifier = Modifier.padding(horizontal = 20.dp, vertical = 12.dp),
                    )
                }
            }
            if (short.isNotEmpty()) {
                item { EnvelopeHeading("Short · ${plainMoney(v.shortTotal, books)} to cover") }
                itemsIndexed(short, key = { _, x -> "short-${x.envelopeId}" }) { i, row ->
                    Box(Modifier.listCardPiece(i, short.size)) {
                        val says = if (row.owed != null) creditLine(row, books) else null
                        EnvelopeRowView(row, books, onClick = { open("envelope/${row.envelopeId}") }, says = says) {
                            Button(
                                onClick = { moving = Moving("Cover ${row.name}", UNALLOCATED, row.envelopeId, startAmount(row.toCover)) },
                                modifier = Modifier.semantics { contentDescription = "Cover ${row.name}" },
                            ) { Text("Cover") }
                        }
                    }
                }
            }
            if (v.rows.isNotEmpty()) {
                item { EnvelopeHeading("In envelopes · ${plainMoney(v.inEnvelopes, books)}") }
                itemsIndexed(v.rows, key = { _, x -> x.envelopeId }) { i, row ->
                    Box(Modifier.listCardPiece(i, v.rows.size)) {
                        EnvelopeRowView(row, books, onClick = { open("envelope/${row.envelopeId}") })
                    }
                }
            } else if (short.isEmpty() && v.hasBudgetAccounts) {
                item {
                    Text(
                        "There are no envelopes yet. Add one with +.",
                        color = t.muted,
                        fontSize = 14.sp,
                        modifier = Modifier.padding(horizontal = 20.dp, vertical = 12.dp),
                    )
                }
            }
        }
    }
}

// ---------------------------------------------------------------- One envelope

/** One envelope's page: what is in it, this month's fills, spending and moves out, Fill and Move, then its register by
 * day, each line with what was left in the envelope after it (like an account's page). A spend opens its entry. */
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
    Loaded(id, changes, load = { api.envelope(id) }, modifier = modifier) { v: EnvelopeView ->
        val t = LocalTokens.current
        val me = v.envelope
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
        PageList(modifier) {
            item {
                PageTitle(me.name, sub = if (v.closed) "Closed" else null, onBack = onBack, actions = {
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
                })
            }
            saving.problem?.let { item { Text(it, color = t.danger, modifier = Modifier.padding(horizontal = 16.dp)) } }
            item {
                Column(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        Text(if (v.system) creditLine(me, books) else "In this envelope", color = t.muted, fontSize = 15.sp)
                        HeroFigure(balanceText(me.balance, books), if (me.short) t.negative else t.text)
                        Text(facts(v, books), color = t.muted, fontSize = 13.sp)
                        // Credit Dues has Fill and Move too (2026-12-23); a short one is covered by its shortfall.
                        if (!v.closed) {
                            val fill = if (v.system && me.short) "Cover" else "Fill"
                            Row(Modifier.fillMaxWidth().padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                Button(
                                    onClick = { moving = Moving("$fill ${me.name}", UNALLOCATED, me.envelopeId, if (me.short) startAmount(me.toCover) else "") },
                                    modifier = Modifier.weight(1f).height(52.dp),
                                ) {
                                    FinIcon("plus", size = 20.dp, tint = t.onInk)
                                    Spacer(Modifier.padding(start = 6.dp))
                                    Text(fill, fontSize = 16.sp)
                                }
                                OutlinedButton(
                                    onClick = { moving = Moving("Move from ${me.name}", me.envelopeId, v.others.firstOrNull()?.envelopeId) },
                                    modifier = Modifier.weight(1f).height(52.dp),
                                ) { Text("Move", fontSize = 16.sp, color = t.text) }
                            }
                        }
                    }
                }
            }
            if (v.lines.isEmpty()) {
                item {
                    Text(
                        "Nothing has gone in or out of this envelope yet.",
                        color = t.muted,
                        fontSize = 14.sp,
                        modifier = Modifier.padding(horizontal = 20.dp, vertical = 16.dp),
                    )
                }
            }
            byDay(numbered, books, date = { it.second.date }, key = { "line-${it.first}" }) { (_, line) ->
                LineRow(line, books, open)
            }
        }
    }
}

private fun facts(v: EnvelopeView, books: Books): String {
    if (v.system) {
        return "Kept ${plainMoney(v.filledThisMonth, books)} this month · repaid ${plainMoney(v.spentThisMonth, books)}"
    }
    val parts = mutableListOf(
        "Filled ${plainMoney(v.filledThisMonth, books)} this month",
        "spent ${plainMoney(v.spentThisMonth, books)}",
    )
    if (signOf(v.movedOutThisMonth) != Sign.NONE) parts += "moved out ${plainMoney(v.movedOutThisMonth, books)}"
    return parts.joinToString(" · ")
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
        inCard = true,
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
        if (short) Text("That is more than ${name(from)} holds: it will be short. Move it anyway?", color = t.negative, fontSize = 14.sp)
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
            SheetData("envelope-merge-$target", load = { api.mergeEnvelope(envelope.envelopeId, target, dryRun = true) }) { m: EnvelopeMerge ->
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    MergeLine(m.source, balanceText(m.balanceMoved, books))
                    MergeLine(m.into, balanceText(m.intoBalance, books))
                    HorizontalDivider(color = t.border)
                    MergeLine("${m.into} after merging", balanceText(m.balanceAfter, books))
                    Text(m.says, color = t.muted, fontSize = 14.sp)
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
        Text(name, color = t.text, fontSize = 16.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
        Text(figure, color = t.text, fontFamily = FigureFont, fontSize = 15.sp)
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
            Text("Unallocated", color = t.muted, fontSize = 15.sp, modifier = Modifier.weight(1f))
            Text(balanceText(unallocated, books), color = t.text, fontFamily = FigureFont, fontSize = 15.sp)
        }
        if (withLast.isNotEmpty()) {
            TextButton(onClick = { withLast.forEach { e -> amounts[e.envelopeId] = lastFill(e) ?: "" } }) {
                Text("Same as last fill for all")
            }
        }
        envelopes.forEach { e ->
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(e.name, color = t.text, fontSize = 16.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                    Text(balanceText(e.balance, books), color = if (e.short) t.negative else t.muted, fontFamily = FigureFont, fontSize = 13.sp)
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
