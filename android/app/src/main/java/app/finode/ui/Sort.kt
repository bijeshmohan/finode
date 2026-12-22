package app.finode.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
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
import androidx.compose.ui.unit.sp
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.CategoryPartBody
import app.finode.api.EnvelopePartBody
import app.finode.api.PickGroup
import app.finode.api.PickOption
import app.finode.api.ToSortView
import app.finode.api.TransactionDetails
import app.finode.entry.SplitLine
import app.finode.entry.leftToAllocate
import app.finode.money.MINUS
import app.finode.money.Sign
import app.finode.money.cleanAmount
import app.finode.money.formatMoney
import app.finode.money.signOf
import app.finode.money.withCurrency

// Sorting entries (2026-12-20): categories and envelopes are two unrelated things. An entry's expense or income is
// split across zero or more categories (what is left waits on "No category yet"), and money that leaves the budget is
// split across zero or more envelopes (what is left is in no envelope and lowers Unallocated). Both are set from the
// entry's own page; To sort lists the entries that still need either.

private fun plain(value: String, books: Books): String =
    withCurrency(formatMoney(value, books.grouping).replace(MINUS, ""), books.currency)

private fun isZero(value: String): Boolean = signOf(value) == Sign.NONE

/** Envelopes' "N entries to sort" card, under Unallocated: it opens To sort. */
@Composable
fun ToSortCard(count: Int, total: String, books: Books, onClick: () -> Unit) {
    val t = LocalTokens.current
    Row(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(24.dp))
            .background(t.surface)
            .clickable(onClick = onClick)
            .padding(14.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        IconTile("circle-dashed", 40.dp, tint = "slate")
        Column(Modifier.weight(1f)) {
            Text(
                if (count == 1) "1 entry to sort" else "$count entries to sort",
                color = t.text,
                fontSize = 16.sp,
                fontWeight = FontWeight.SemiBold,
            )
            Text(
                if (isZero(total)) "Give them categories or envelopes" else "${plain(total, books)} in no envelope yet",
                color = t.muted,
                fontSize = 13.sp,
            )
        }
    }
}

/** To sort: every entry that still needs an envelope or a category, newest first, with what each still needs. A row
 * opens the entry, where its Categories and Envelopes are split. */
@Composable
fun ToSortScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit) {
    Loaded(changes, load = { api.toSort() }, modifier = modifier) { v: ToSortView ->
        val t = LocalTokens.current
        PageList(modifier) {
            item { PageTitle("To sort", onBack = onBack) }
            if (v.entries.isEmpty()) {
                item { Text("Everything is sorted.", color = t.muted, modifier = Modifier.padding(20.dp)) }
            }
            itemsIndexed(v.entries, key = { _, e -> e.row.id }) { i, e ->
                Column(Modifier.listCardPiece(i, v.entries.size).clickable { open("entry/${e.row.id}") }) {
                    EntryRowView(e.row, books, bare = true)
                    Row(
                        Modifier.padding(start = 56.dp, bottom = 10.dp),
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        if (!isZero(e.envelopeLeft)) Badge("Envelope · ${plain(e.envelopeLeft, books)}")
                        if (!isZero(e.categoryLeft)) Badge("Category · ${plain(e.categoryLeft, books)}")
                    }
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
        fontSize = 12.sp,
        fontWeight = FontWeight.Medium,
        modifier = Modifier.clip(RoundedCornerShape(12.dp)).background(t.container).padding(horizontal = 8.dp, vertical = 3.dp),
    )
}

/** Which split a sheet edits. */
enum class SplitWhat { CATEGORIES, ENVELOPES }

/** An entry's two parts on its page: Categories (what the money was for) and Envelopes (which part of the budget
 * paid), each with its rows, what is left, and Split. */
fun LazyListScope.entryParts(d: TransactionDetails, books: Books, split: (SplitWhat) -> Unit) {
    // A bill shared with people splits only your share of it: "Categories · your ₹1,000".
    val yours = d.sharedWith?.let { " · your " + plain(it.yourShare, books) }.orEmpty()
    d.categories?.takeIf { it.kind != "none" }?.let { c ->
        item(key = "categories-head") { PartHeading("Categories$yours", if (c.editable) ({ split(SplitWhat.CATEGORIES) }) else null) }
        val count = c.parts.size + if (isZero(c.left)) 0 else 1
        itemsIndexed(c.parts, key = { _, p -> "category-${p.categoryId}" }) { i, p ->
            Box(Modifier.listCardPiece(i, count)) {
                ListRow(p.icon.ifEmpty { null }, p.name, null, plain(p.amount, books), tint = p.tint, inCard = true)
            }
        }
        if (!isZero(c.left)) {
            item(key = "category-left") {
                Box(Modifier.listCardPiece(c.parts.size, count)) {
                    ListRow("circle-dashed", "No category yet", null, plain(c.left, books), inCard = true)
                }
            }
        }
        if (!c.editable && c.reason != null) {
            item(key = "category-reason") {
                Text(c.reason, color = LocalTokens.current.muted, fontSize = 13.sp, modifier = Modifier.padding(horizontal = 20.dp, vertical = 6.dp))
            }
        }
    }
    d.envelopes?.takeIf { it.direction != "none" }?.let { e ->
        item(key = "envelopes-head") { PartHeading("Envelopes$yours") { split(SplitWhat.ENVELOPES) } }
        val count = e.parts.size + if (isZero(e.left)) 0 else 1
        itemsIndexed(e.parts, key = { _, p -> "envelope-${p.envelopeId}" }) { i, p ->
            Box(Modifier.listCardPiece(i, count)) {
                ListRow(p.icon.ifEmpty { null }, p.name, null, plain(p.amount, books), tint = p.tint, inCard = true)
            }
        }
        if (!isZero(e.left)) {
            item(key = "envelope-left") {
                Box(Modifier.listCardPiece(e.parts.size, count)) {
                    ListRow(
                        "circle-dashed",
                        if (e.direction == "out") "Not in an envelope" else "Unallocated",
                        null,
                        plain(e.left, books),
                        inCard = true,
                    )
                }
            }
        }
    }
}

@Composable
private fun PartHeading(title: String, action: (() -> Unit)?) {
    SectionHeading(title, Modifier.padding(horizontal = 20.dp)) {
        if (action != null) TextButton(onClick = action) { Text("Split") }
    }
}

/** The Split sheet: a row per category or envelope with its amount; what the rows leave is shown live ("All ₹1,000 is
 * in envelopes", "₹400 with no category yet"). Saving sends the whole split; the server checks it. */
@Composable
fun SplitSheet(api: Api, books: Books, what: SplitWhat, d: TransactionDetails, onDismiss: () -> Unit, done: Done) {
    val t = LocalTokens.current
    val categories = what == SplitWhat.CATEGORIES
    val total = if (categories) d.categories?.total ?: "0" else d.envelopes?.flow ?: "0"
    val lines = remember {
        mutableStateListOf<SplitLine>().apply {
            if (categories) d.categories?.parts?.forEach { add(SplitLine(it.categoryId, cleanAmount(it.amount, 2))) }
            else d.envelopes?.parts?.forEach { add(SplitLine(it.envelopeId, cleanAmount(it.amount, 2))) }
        }
    }
    var groups by remember { mutableStateOf<List<PickGroup>>(emptyList()) }
    val saving = rememberSaving()
    LaunchedEffect(what) {
        try {
            groups = if (categories) {
                val kind = d.categories?.kind ?: "expense"
                listOf(
                    PickGroup(
                        if (kind == "income") "Income categories" else "Expense categories",
                        api.categoryChoices(kind).map { PickOption(it.id, it.name, icon = it.icon, tint = it.tint) },
                    ),
                )
            } else {
                val v = api.envelopes()
                listOf(PickGroup("Envelopes", (v.short + v.rows).map { PickOption(it.envelopeId, it.name, balance = it.balance, icon = it.icon, tint = it.tint) }))
            }
        } catch (e: ApiError) {
            saving.problem = e.message
        }
    }
    val left = leftToAllocate(total, lines.toList())
    ActionSheet(if (categories) "Categories" else "Envelopes", onDismiss) {
        lines.forEachIndexed { i, line ->
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                PickField(if (categories) "Category ${i + 1}" else "Envelope ${i + 1}", groups, line.category, books) {
                    lines[i] = line.copy(category = it)
                }
                MoneyField(line.amount, { lines[i] = line.copy(amount = it) }, "Amount")
                TextButton(onClick = { lines.removeAt(i) }) { Text("Remove", color = t.danger) }
            }
            HorizontalDivider(color = t.border)
        }
        TextButton(onClick = {
            val rest = if (signOf(left) == Sign.IN) cleanAmount(left, 2) else ""
            lines.add(SplitLine(amount = if (lines.isEmpty()) cleanAmount(total, 2) else rest))
        }) { Text(if (categories) "Add a category" else "Add an envelope") }
        Text(
            when (signOf(left)) {
                Sign.NONE -> if (categories) "All ${plain(total, books)} has a category" else "All ${plain(total, books)} is in envelopes"
                Sign.OUT -> "${plain(left, books)} more than the entry"
                else -> if (categories) "${plain(left, books)} with no category yet" else "${plain(left, books)} in no envelope"
            },
            color = if (signOf(left) == Sign.OUT) t.negative else t.muted,
            fontSize = 14.sp,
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
                        api.setEntryCategories(d.row.id, used.map { CategoryPartBody(it.category!!, it.amount) })
                    } else {
                        api.setEntryEnvelopes(d.row.id, used.map { EnvelopePartBody(it.category!!, it.amount) })
                    }
                    onDismiss()
                    done("Saved")
                }
            }
        }
    }
}
