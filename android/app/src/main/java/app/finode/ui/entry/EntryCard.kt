package app.finode.ui.entry

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.wrapContentHeight
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.LocalMinimumInteractiveComponentSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SuggestionChip
import androidx.compose.material3.SuggestionChipDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import app.finode.data.api.PickGroup
import app.finode.data.api.PickOption
import app.finode.entry.CardLayout
import app.finode.entry.EntryCard
import app.finode.entry.Kind
import app.finode.entry.LaidRow
import app.finode.entry.Part
import app.finode.entry.Way
import app.finode.entry.categoryPart
import app.finode.entry.envelopeAfter
import app.finode.entry.groupOf
import app.finode.entry.optionOf
import app.finode.entry.partsShown
import app.finode.entry.side
import app.finode.money.Grouping
import app.finode.money.formatMoney
import app.finode.money.shortDate
import app.finode.money.withCurrency
import app.finode.ui.accounts.TypeIcon
import app.finode.ui.components.AmountField
import app.finode.ui.components.Books
import app.finode.ui.components.Done
import app.finode.ui.components.FigureFont
import app.finode.ui.components.FinIcon
import app.finode.ui.components.IconTile
import app.finode.ui.components.LocalTokens

/** The row that takes the number pad next, once several were ticked. */
internal data class TypingRow(val part: Part, val id: String)

/** From this many rows the amount above them is smaller, so that more of the form shows. */
internal const val DENSE_CARD = 6

/** The contacts an entry is shared with, as the form's Split row, before what it was for, since that is said of one's own
 * share only (the owner's choice, 2026-12-25): nobody ([none]) until some are chosen, then each with their share once
 * the server has worked it out and one's own ([mine]), or [note], what is still asked for. */
internal data class SharedWith(val contacts: List<Pair<String, String?>>, val note: String?, val mine: String? = null, val none: Boolean = false, val onOpen: () -> Unit)

/** One labelled part of the form: a piece of Material's segmented list, its [label] quiet at the left as on the entry's
 * own page. */
@Composable
internal fun FormPart(index: Int, count: Int, content: @Composable () -> Unit) {
    val t = LocalTokens.current
    Surface(shape = ListItemDefaults.segmentedShapes(index, count).shape, color = t.surface, contentColor = t.text, modifier = Modifier.fillMaxWidth(), content = content)
}

/** A row of a part: [label] on the first one, what it says, and what stands at its end. */
@Composable
internal fun FormLine(
    label: String?,
    /** Several in one part stand closer together. */
    several: Boolean,
    /** What a screen reader says for it, with the label. */
    words: String?,
    onClick: (() -> Unit)?,
    content: @Composable RowScope.() -> Unit,
) {
    val t = LocalTokens.current
    Row(
        Modifier
            .then(if (onClick == null) Modifier else Modifier.clickable(onClick = onClick))
            .semantics { if (words != null) contentDescription = words }
            .fillMaxWidth()
            .heightIn(min = if (several) 44.dp else 52.dp)
            .padding(horizontal = 16.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(label.orEmpty(), color = t.muted, style = MaterialTheme.typography.bodyMedium, maxLines = 1, modifier = Modifier.width(72.dp).then(if (words != null) Modifier.clearAndSetSemantics {} else Modifier))
        content()
    }
}

/** What the record page is about, a card for each group of related rows (2027-01-02, the owner's choice, project files
 * record-page-cards/): the account with the category, or a transfer's From and Into; then the envelope. Several of one part have a row and an amount
 * each, typed on the phone's number pad, and the last takes the rest. What the rows come to is entry/Card.kt's. */
@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
internal fun EntryCardView(
    card: EntryCard,
    laid: CardLayout,
    groups: List<PickGroup>,
    envelopes: List<PickOption>,
    books: Books,
    typing: TypingRow?,
    onAmount: (Part, String, String) -> Unit,
    onPick: (Part, LaidRow) -> Unit,
    /** Whether money with a contact is kept inside the budget; null for an entry that has no such choice. */
    inside: Boolean?,
    onInside: (Boolean) -> Unit,
) {
    val t = LocalTokens.current
    val money = { amount: String -> withCurrency(formatMoney(amount, books.grouping), books.currency) }
    // Where money with a contact is kept (the owner's choice, 2026-12-30) leads the envelopes' card: outside the budget it
    // has one.
    val (paid, parts) = partsShown(card.kind, laid).partition { it == Part.ENVELOPES }
    val part: @Composable (Part) -> Unit = { part ->
        val rows = laid.rows.getValue(part)
        Column(Modifier.padding(vertical = if (rows.size > 1) 4.dp else 0.dp)) {
            rows.forEachIndexed { i, row ->
                EntryLine(card, laid, part, row, first = i == 0, several = rows.size > 1, groups, envelopes, books, money, typing, onAmount) { onPick(part, row) }
            }
            if (part == partsShown(card.kind, laid).firstOrNull { it in laid.scaled } && part in laid.typesFor) {
                PartNote("Scaled to your ${money(laid.whole.getValue(part))} share", t.muted)
            }
            laid.over(part)?.let {
                Text("${money(it)} over", color = t.danger, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold, textAlign = TextAlign.End, modifier = Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp, bottom = 8.dp))
            }
        }
    }
    // Several rows stand a little closer than Material's 48.
    CompositionLocalProvider(LocalMinimumInteractiveComponentSize provides 44.dp) {
        Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(ListItemDefaults.SegmentedGap)) {
            parts.forEachIndexed { at, which ->
                FormPart(at, parts.size) { part(which) }
            }
        }
        val rows = paid.size + if (inside == null) 0 else 1
        if (rows > 0) {
            Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(ListItemDefaults.SegmentedGap)) {
                if (inside != null) FormPart(0, rows) { InsideLine(inside, onInside) }
                paid.forEach { FormPart(rows - 1, rows) { part(it) } }
            }
        }
    }
}

/** Whether money with a contact is kept inside the budget: the whole row turns Material's switch. */
@Composable
private fun InsideLine(inside: Boolean, onInside: (Boolean) -> Unit) {
    Row(
        Modifier.toggleable(inside, role = Role.Switch, onValueChange = onInside).fillMaxWidth().heightIn(min = 52.dp).padding(horizontal = 16.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text("Inside budget", style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
        Switch(checked = inside, onCheckedChange = null)
    }
}

/** What a part says of its rows, under them. */
@Composable
private fun PartNote(text: String, color: Color) {
    Text(text, color = color, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(start = 96.dp, end = 16.dp, bottom = 10.dp))
}

@Composable
private fun SplitLines(shared: SharedWith, money: (String) -> String) {
    val t = LocalTokens.current
    if (shared.none) {
        FormLine("Split", several = false, words = "Split: just me", shared.onOpen) {
            Open("Just me")
        }
        return
    }
    val several = shared.contacts.size + (if (shared.note == null) 0 else 1) > 1
    Column(Modifier.padding(vertical = if (several) 4.dp else 0.dp)) {
        shared.contacts.forEachIndexed { i, (name, share) ->
            FormLine("Split".takeIf { i == 0 }, several, "Split with $name" + (share?.let { ", ${money(it)}" } ?: ""), shared.onOpen) {
                Text(name, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f).clearAndSetSemantics {})
                share?.let { Text(money(it), fontFamily = FigureFont, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.SemiBold, maxLines = 1, modifier = Modifier.clearAndSetSemantics {}) }
            }
        }
        shared.note?.let {
            FormLine("Split".takeIf { shared.contacts.isEmpty() }, several, null, shared.onOpen) {
                Text(it, color = t.muted, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f).padding(vertical = 4.dp))
            }
        }
        shared.mine?.let { PartNote("Your share ${money(it)}", t.text) }
    }
}

@Composable
private fun EntryLine(
    card: EntryCard,
    laid: CardLayout,
    part: Part,
    row: LaidRow,
    first: Boolean,
    several: Boolean,
    groups: List<PickGroup>,
    envelopes: List<PickOption>,
    books: Books,
    money: (String) -> String,
    typing: TypingRow?,
    onAmount: (Part, String, String) -> Unit,
    onPick: () -> Unit,
) {
    val t = LocalTokens.current
    val title = side(card.kind, part).title
    val category = part == categoryPart(card.kind)
    val option = if (part == Part.ENVELOPES) envelopes.firstOrNull { it.id == row.choice } else optionOf(row.choice, groups)
    val name = option?.label ?: openWords(card.kind, laid, part, several)
    // Money coming in that no envelope was chosen for is in Unallocated: nothing is left to say.
    val settled = row.choice != null || (part == Part.ENVELOPES && laid.way == Way.INTO)
    // One row is the whole amount and says nothing of it, except where it covers only a part of the entry.
    val partly = row.choice != null && row.value.isNotEmpty() && formatMoney(row.value, Grouping.WESTERN) != formatMoney(card.total, Grouping.WESTERN)
    val after = if (part == Part.ENVELOPES && option != null) envelopeAfter(option.balance, row.value, back = laid.way == Way.INTO) else null
    val holds = after?.let { "${money(it.amount)} ${if (it.short) "short" else "left"}" }
    val posts = row.postsOn?.let { "Posts ${shortDate(it, books.today)}" }
    val figure = MaterialTheme.typography.bodyLarge.copy(fontFamily = FigureFont, fontWeight = FontWeight.SemiBold)
    FormLine(title.takeIf { first }, several, listOfNotNull("$title: $name", holds, posts).joinToString(", "), onPick) {
        // Nothing stands before what is still open: its words say what goes there.
        if (settled) RowMark(category, part, option, groupOf(row.choice, groups), t.muted)
        // What it holds goes under the name where the two don't fit beside the amount: the name is never cut for it.
        FlowRow(Modifier.weight(1f).clearAndSetSemantics {}, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(
                name,
                color = if (settled) t.text else t.faint,
                style = MaterialTheme.typography.bodyLarge,
                fontWeight = if (settled) FontWeight.SemiBold else FontWeight.Normal,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.align(Alignment.CenterVertically),
            )
            (holds ?: posts)?.let {
                Text(it, color = if (after?.short == true) t.negative else t.muted, style = MaterialTheme.typography.bodyMedium, maxLines = 1, modifier = Modifier.align(Alignment.CenterVertically))
            }
        }
        when {
            several && row.choice != null -> AmountField(
                if (row.rest) "" else row.value,
                { onAmount(part, row.id, it) },
                books,
                placeholder = if (row.value.isEmpty()) "Amount" else money(row.value),
                label = "Amount for $name",
                style = figure.copy(color = t.text),
                modifier = Modifier.heightIn(min = 40.dp).wrapContentHeight(),
                wanted = typing == TypingRow(part, row.id),
                prefix = withCurrency("", books.currency).takeUnless { it.startsWith(" ") }.orEmpty(),
                settled = row.value.isNotEmpty(),
            )
            (several || partly) && row.value.isNotEmpty() -> Text(money(row.value), color = if (settled) t.text else t.faint, style = figure, maxLines = 1)
        }
    }
}

/** What a row still open says: what goes there, or that nobody has taken what is left. */
private fun openWords(kind: Kind, laid: CardLayout, part: Part, several: Boolean): String = when {
    part == Part.ENVELOPES -> if (laid.way == Way.INTO) "Unallocated" else if (several) "No envelope" else "Optional"
    part == categoryPart(kind) -> if (several) "No category" else "Optional"
    // Under its own label the word would be said twice.
    side(kind, part).title == "Account" -> "Choose"
    else -> "Account"
}

/** What stands before a name: a category's own tile, an account type's sign, the one mark every envelope has; a plain sign
 * of what goes there while nothing is chosen. */
@Composable
private fun RowMark(category: Boolean, part: Part, option: PickOption?, group: String?, ink: Color) {
    val icon = option?.icon
    when {
        part == Part.ENVELOPES -> FinIcon("mail", size = 22.dp, tint = ink)
        category -> if (icon != null) IconTile(icon, 28.dp, option.tint) else FinIcon("tag", size = 22.dp, tint = ink)
        option == null -> FinIcon("wallet", size = 22.dp, tint = ink)
        group == "Contacts" -> FinIcon("user", size = 22.dp, tint = ink)
        else -> TypeIcon(icon ?: "accounts", option.budget == true)
    }
}

/** The payee's row: the name ([naming]: being typed), what is offered while it is, and the contact it is a gift to or from,
 * which [onContactOff] takes off. */
internal data class PayeeRow(
    val name: String,
    val naming: Boolean,
    /** The names paid before as they are typed, or after an "@" the contacts, each with what taking it does. */
    val suggested: List<Pair<String, () -> Unit>>,
    val contact: String?,
    val onOpen: () -> Unit,
    val onType: (String) -> Unit,
    val onDone: () -> Unit,
    val onContactOff: () -> Unit,
)

/** The form's first card: who, when, and who shares it ([shared], null on a transfer). */
@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
internal fun FactsCard(payee: PayeeRow, date: String, onDate: () -> Unit, shared: SharedWith?, money: (String) -> String) {
    val t = LocalTokens.current
    val count = if (shared == null) 2 else 3
    Column(verticalArrangement = Arrangement.spacedBy(ListItemDefaults.SegmentedGap)) {
        FormPart(0, count) { PayeeLines(payee) }
        FormPart(1, count) {
            FormLine("Date", several = false, words = null, onClick = null) {
                SuggestionChip(
                    onClick = onDate,
                    label = { Text(date, style = MaterialTheme.typography.titleSmall) },
                    shape = CircleShape,
                    colors = SuggestionChipDefaults.suggestionChipColors(containerColor = t.containerHigh, labelColor = t.text),
                    border = null,
                    modifier = Modifier.semantics { contentDescription = "Date: $date" },
                )
            }
        }
        if (shared != null) FormPart(2, count) { SplitLines(shared, money) }
    }
}

@Composable
private fun PayeeLines(payee: PayeeRow) {
    val t = LocalTokens.current
    Column {
        when {
            payee.naming -> {
                FormLine("Payee", several = false, words = null, onClick = null) { PayeeField(payee.name, payee.onType, payee.onDone, Modifier.weight(1f)) }
                if (payee.suggested.isNotEmpty()) Row(Modifier.horizontalScroll(rememberScrollState()).padding(start = 96.dp, end = 16.dp, bottom = 4.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    payee.suggested.forEach { (name, take) ->
                        SuggestionChip(
                            onClick = take,
                            label = { Text(name) },
                            colors = SuggestionChipDefaults.suggestionChipColors(containerColor = t.containerHigh, labelColor = t.text),
                            border = null,
                        )
                    }
                }
            }
            payee.name.isEmpty() -> FormLine("Payee", several = false, words = "Add a payee", onClick = payee.onOpen) { Open("Optional") }
            else -> FormLine("Payee", several = false, words = "Payee: ${payee.name}", onClick = payee.onOpen) { Said(payee.name) }
        }
        payee.contact?.let {
            Box(Modifier.padding(start = 88.dp, end = 16.dp, bottom = 8.dp)) { QuietLine("In $it's activity, nothing owed", "close", action = "Take $it off", onClick = payee.onContactOff) }
        }
    }
}

/** The payee being typed, where its name will stand. Leaving it any way at all closes it: Done, a name taken, Back, or the
 * keyboard put away. */
@Composable
private fun PayeeField(payee: String, onType: (String) -> Unit, onDone: () -> Unit, modifier: Modifier) {
    val t = LocalTokens.current
    val focus = remember { FocusRequester() }
    val done by rememberUpdatedState(onDone)
    LaunchedEffect(Unit) { focus.requestFocus() }
    BackHandler { onDone() }
    val keyboard = WindowInsets.ime.getBottom(LocalDensity.current) > 0
    var shown by remember { mutableStateOf(false) }
    LaunchedEffect(keyboard) {
        if (keyboard) shown = true else if (shown) done()
    }
    BasicTextField(
        value = payee,
        onValueChange = onType,
        textStyle = MaterialTheme.typography.bodyLarge.copy(color = t.text, fontWeight = FontWeight.SemiBold),
        cursorBrush = SolidColor(t.text),
        singleLine = true,
        keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Words, imeAction = ImeAction.Done),
        keyboardActions = KeyboardActions(onDone = { onDone() }),
        modifier = modifier.heightIn(min = 52.dp).wrapContentHeight().focusRequester(focus).semantics { contentDescription = "Payee" },
    )
}

/** The note: a card of its own, as tall as two rows and taller once its text asks for more, with no label. Its text is plain
 * and in an ordinary weight (the owner's choice, 2027-01-02). */
@Composable
internal fun NoteCard(note: String, onNote: (String) -> Unit, onFocus: () -> Unit) {
    val t = LocalTokens.current
    val manager = LocalFocusManager.current
    FormPart(0, 1) {
        BasicTextField(
            value = note,
            onValueChange = onNote,
            textStyle = MaterialTheme.typography.bodyLarge.copy(color = t.text, fontWeight = FontWeight.Normal),
            cursorBrush = SolidColor(t.text),
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences, imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { manager.clearFocus() }),
            modifier = Modifier
                .fillMaxWidth()
                .onFocusChanged { if (it.isFocused) onFocus() }
                .semantics { contentDescription = "Note" },
            // The whole card takes the tap, not only its first line.
            decorationBox = { field ->
                Box(Modifier.heightIn(min = 104.dp).padding(horizontal = 16.dp, vertical = 14.dp)) {
                    if (note.isEmpty()) Text("Add a note", color = t.faint, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.clearAndSetSemantics {})
                    field()
                }
            },
        )
    }
}

/** The tags, in a card under the note; [choosing] stands in place of the ones chosen while they are. */
@Composable
internal fun TagsCard(tags: List<String>, onTags: () -> Unit, choosing: (@Composable () -> Unit)?) {
    FormPart(0, 1) {
        when {
            choosing != null -> FormLine("Tags", several = false, words = null, onClick = null) { Box(Modifier.weight(1f).padding(vertical = 8.dp)) { choosing() } }
            tags.isEmpty() -> FormLine("Tags", several = false, words = "Add tags", onClick = onTags) { Open("Optional") }
            else -> FormLine("Tags", several = false, words = "Tags: ${tags.joinToString(", ")}", onClick = onTags) { Said(tags.joinToString(", ")) }
        }
    }
}

/** The entry this one belongs to (a refund's purchase). */
@Composable
internal fun RelatedCard(related: String, onRelated: () -> Unit) {
    FormPart(0, 1) { FormLine("Related", several = false, words = "Related to $related", onClick = onRelated) { Said(related) } }
}

/** What a row of the form says, on one line. */
@Composable
private fun RowScope.Said(text: String) {
    Text(text, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f).clearAndSetSemantics {})
}

/** What a row says while nothing is chosen for it. */
@Composable
private fun RowScope.Open(text: String) {
    Text(text, color = LocalTokens.current.faint, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f).clearAndSetSemantics {})
}
