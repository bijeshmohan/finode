package app.finode.ui.transactions

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.data.api.CategoryPartBody
import app.finode.data.api.EnvelopePartBody
import app.finode.data.api.PickGroup
import app.finode.data.api.PickOption
import app.finode.data.api.ToSortView
import app.finode.data.api.TransactionDetails
import app.finode.entry.SplitLine
import app.finode.entry.leftToAllocate
import app.finode.money.MINUS
import app.finode.money.Sign
import app.finode.money.cleanAmount
import app.finode.money.formatMoney
import app.finode.money.signOf
import app.finode.money.withCurrency
import app.finode.ui.components.ActionSheet
import app.finode.ui.components.Books
import app.finode.ui.components.Done
import app.finode.ui.components.EmptyAction
import app.finode.ui.components.EmptyPage
import app.finode.ui.components.EntryRowView
import app.finode.ui.components.ListPiece
import app.finode.ui.components.Loaded
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.MoneyField
import app.finode.ui.components.Open
import app.finode.ui.components.PageList
import app.finode.ui.components.PickField
import app.finode.ui.components.SaveButton
import app.finode.ui.components.emptyPage
import app.finode.ui.components.rememberSaving
import app.finode.ui.envelopes.EnvelopeFormSheet

// Sorting entries (2026-12-20): categories and envelopes are two unrelated things. An entry's expense or income is
// split across zero or more categories (what is left waits behind "Choose"), and money that leaves the budget is
// split across zero or more envelopes (what is left is in no envelope and lowers Unallocated). Both are set from the
// entry's own page; To sort lists the entries that still need either.

private fun plain(value: String, books: Books): String =
    withCurrency(formatMoney(value, books.grouping).replace(MINUS, ""), books.currency)

private fun isZero(value: String): Boolean = signOf(value) == Sign.NONE

/** To sort: every entry that still needs an envelope or a category, newest first, with what each still needs. A row
 * opens the entry, where its Categories and Envelopes are split. */
@Composable
fun ToSortScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit) {
    Loaded(changes, load = { api.toSort() }, modifier = modifier) { v: ToSortView ->
        PageList(
            modifier,
            "To sort",
            onBack = onBack,
        ) {
            if (v.entries.isEmpty()) {
                emptyPage { EmptyPage("check-circle", "Everything is sorted", "An entry shows here while part of it has no envelope or no category.") }
            }
            itemsIndexed(v.entries, key = { _, e -> e.row.id }) { i, e ->
                ListPiece(i, v.entries.size) {
                    EntryRowView(e.row, books, below = {
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            if (!isZero(e.envelopeLeft)) Badge("Envelope · ${plain(e.envelopeLeft, books)}")
                            if (!isZero(e.categoryLeft)) Badge("Category · ${plain(e.categoryLeft, books)}")
                        }
                    }) { open("entry/${e.row.id}") }
                }
            }
        }
    }
}

@Composable
private fun Badge(text: String) {
    val t = LocalTokens.current
    Text(
        text,
        color = t.muted,
        style = MaterialTheme.typography.bodySmall,
        fontWeight = FontWeight.Medium,
        modifier = Modifier.clip(RoundedCornerShape(12.dp)).background(t.container).padding(horizontal = 8.dp, vertical = 3.dp),
    )
}

/** Which split a sheet edits. */
enum class SplitWhat { CATEGORIES, ENVELOPES }

/** What the first envelope is for, made from an entry of [whole]: money that left the budget comes [out] of it, money that
 * came in goes into it. */
internal fun firstEnvelope(whole: String, out: Boolean, spent: Boolean): String {
    if (!out) return "Make one, and the $whole goes into it."
    return "${if (spent) "Make one for what this was spent on" else "Make one"}, and the $whole comes out of it."
}

/** What a split's rows can name: what is [open], and what the entry already has ([used]), which may be closed by now. */
internal fun withUsed(open: List<PickOption>, used: List<PickOption>): List<PickOption> = open + used.filter { one -> open.none { it.id == one.id } }

/** The Split sheet: a row per category or envelope with its amount; what the rows leave is shown live ("All ₹1,000 is
 * in envelopes", "₹400 with no category yet"). Saving sends the whole split; the server checks it. */
@Composable
fun SplitSheet(api: Api, books: Books, what: SplitWhat, d: TransactionDetails, seen: String?, onDismiss: () -> Unit, done: Done) {
    val t = LocalTokens.current
    val categories = what == SplitWhat.CATEGORIES
    val total = if (categories) d.categories?.total ?: "0" else d.envelopes?.flow ?: "0"
    // The split starts from the entry as it was when the sheet opened.
    val from = remember { seen }
    val lines = remember {
        mutableStateListOf<SplitLine>().apply {
            if (categories) d.categories?.parts?.forEach { add(SplitLine(it.categoryId, cleanAmount(it.amount, books.places))) }
            else d.envelopes?.parts?.forEach { add(SplitLine(it.envelopeId, cleanAmount(it.amount, books.places))) }
        }
    }
    var groups by remember { mutableStateOf<List<PickGroup>>(emptyList()) }
    val saving = rememberSaving()
    // The first envelope, made from here when there is none: then it is chosen for the whole of the entry.
    var making by remember { mutableStateOf(false) }
    var made by remember { mutableStateOf(false) }
    LaunchedEffect(what, made) {
        try {
            groups = if (categories) {
                val kind = d.categories?.kind ?: "expense"
                listOf(
                    PickGroup(
                        if (kind == "income") "Income categories" else "Expense categories",
                        withUsed(api.categoryChoices(kind), d.categories?.parts.orEmpty().map { PickOption(it.categoryId, it.name, icon = it.icon, tint = it.tint) }),
                    ),
                )
            } else {
                val v = api.envelopes()
                val envelopes = (v.short + v.rows).map { PickOption(it.envelopeId, it.name, balance = it.balance) }
                if (made && lines.isEmpty()) envelopes.firstOrNull()?.let { lines.add(SplitLine(it.id, cleanAmount(total, books.places))) }
                val used = d.envelopes?.parts.orEmpty().map { PickOption(it.envelopeId, it.name, balance = it.balance) }
                listOf(PickGroup("Envelopes", withUsed(envelopes, used)))
            }
        } catch (e: ApiError) {
            saving.problem = e.message
        }
    }
    val left = leftToAllocate(total, lines.toList())
    val noEnvelopes = !categories && lines.isEmpty() && groups.isNotEmpty() && groups.all { it.options.isEmpty() }
    ActionSheet(if (categories) "Categories" else "Envelopes", onDismiss) {
        if (noEnvelopes) {
            Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
                EmptyPage(
                    "mail",
                    "No envelopes yet",
                    firstEnvelope(plain(total, books), out = d.envelopes?.direction != "in", spent = d.categories?.kind == "expense"),
                    EmptyAction("New envelope") { making = true },
                )
            }
            return@ActionSheet
        }
        lines.forEachIndexed { i, line ->
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                PickField(if (categories) "Category ${i + 1}" else "Envelope ${i + 1}", groups, line.category, books) {
                    lines[i] = line.copy(category = it)
                }
                MoneyField(line.amount, { lines[i] = line.copy(amount = it) }, "Amount", books)
                TextButton(onClick = { lines.removeAt(i) }) { Text("Remove", color = t.danger) }
            }
            HorizontalDivider(color = t.border)
        }
        TextButton(onClick = {
            val rest = if (signOf(left) == Sign.IN) cleanAmount(left, books.places) else ""
            lines.add(SplitLine(amount = if (lines.isEmpty()) cleanAmount(total, books.places) else rest))
        }) { Text(if (categories) "Add a category" else "Add an envelope") }
        Text(
            when (signOf(left)) {
                Sign.NONE -> if (categories) "All ${plain(total, books)} has a category" else "All ${plain(total, books)} is in envelopes"
                Sign.OUT -> "${plain(left, books)} more than the entry"
                else -> if (categories) "${plain(left, books)} with no category yet" else "${plain(left, books)} in no envelope"
            },
            color = if (signOf(left) == Sign.OUT) t.negative else t.muted,
            style = MaterialTheme.typography.bodyMedium,
        )
        SaveButton("Save", saving) {
            val ids = lines.mapNotNull { it.category }
            when {
                lines.any { it.category == null && it.amount.isNotEmpty() } ->
                    saving.problem = if (categories) "Choose a category for each row" else "Choose an envelope for each row"
                ids.toSet().size != ids.size -> saving.problem = "Each one only once"
                signOf(left) == Sign.OUT -> saving.problem = "The rows add up to more than ${plain(total, books)}"
                else -> saving.run {
                    val used = lines.filter { it.category != null && it.amount.isNotEmpty() && !isZero(it.amount) }
                    if (categories) {
                        api.setEntryCategories(d.row.id, used.map { CategoryPartBody(it.category!!, it.amount) }, from)
                    } else {
                        api.setEntryEnvelopes(d.row.id, used.map { EnvelopePartBody(it.category!!, it.amount) }, from)
                    }
                    onDismiss()
                    done("Saved")
                }
            }
        }
    }
    if (making) EnvelopeFormSheet(api, onDismiss = { making = false }, done = { made = true })
}
