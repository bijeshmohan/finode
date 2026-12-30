package app.finode.ui.entry

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.wrapContentHeight
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.selection.toggleable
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
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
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

/** The contacts an entry is shared with, as the form's With part, right before what it was for, since that is said of one's
 * own share only (the owner's choice, 2026-12-25): nobody ([none]) until some are chosen, then each with their share once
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

/** What the record page is about (2026-12-25, the owner's choice, the plain form, project files record-page-slip/): the
 * accounts, who shares it, the category and the envelope, a labelled part each; several of one part have a row and an amount
 * each, typed on the phone's number pad, and the last takes the rest. What the rows come to is entry/Card.kt's. */
@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
internal fun EntryCardView(
    card: EntryCard,
    laid: CardLayout,
    groups: List<PickGroup>,
    envelopes: List<PickOption>,
    books: Books,
    shared: SharedWith?,
    typing: TypingRow?,
    onAmount: (Part, String, String) -> Unit,
    onPick: (Part, LaidRow) -> Unit,
    /** Whether money with a contact is kept inside the budget; null for an entry that has no such choice. */
    inside: Boolean?,
    onInside: (Boolean) -> Unit,
) {
    val t = LocalTokens.current
    val money = { amount: String -> withCurrency(formatMoney(amount, books.grouping), books.currency) }
    // Money with a contact (the owner's choice, 2026-12-30): where it is kept, and outside the budget what paid it, have
    // a card of their own.
    val (apart, parts) = partsShown(card.kind, laid).partition { inside != null && it == Part.ENVELOPES }
    // The contacts stand after the accounts: an expense or an income has one part of those.
    val count = parts.size + if (shared == null) 0 else 1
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
                FormPart(if (shared != null && at > 0) at + 1 else at, count) { part(which) }
                if (at == 0 && shared != null) FormPart(1, count) { WithLines(shared, money) }
            }
        }
        if (inside != null) {
            Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(ListItemDefaults.SegmentedGap)) {
                FormPart(0, apart.size + 1) { InsideLine(inside, onInside) }
                apart.forEach { FormPart(1, apart.size + 1) { part(it) } }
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
private fun WithLines(shared: SharedWith, money: (String) -> String) {
    val t = LocalTokens.current
    if (shared.none) {
        FormLine("With", several = false, words = "With: just me", shared.onOpen) {
            Text("Just me", color = t.faint, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f).clearAndSetSemantics {})
        }
        return
    }
    val several = shared.contacts.size + (if (shared.note == null) 0 else 1) > 1
    Column(Modifier.padding(vertical = if (several) 4.dp else 0.dp)) {
        shared.contacts.forEachIndexed { i, (name, share) ->
            FormLine("With".takeIf { i == 0 }, several, "With $name" + (share?.let { ", ${money(it)}" } ?: ""), shared.onOpen) {
                Text(name, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f).clearAndSetSemantics {})
                share?.let { Text(money(it), fontFamily = FigureFont, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.SemiBold, maxLines = 1, modifier = Modifier.clearAndSetSemantics {}) }
            }
        }
        shared.note?.let {
            FormLine("With".takeIf { shared.contacts.isEmpty() }, several, null, shared.onOpen) {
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

/** The form's last card: the day, then the tags, the note and the related entry, once said. */
@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
internal fun FactsCard(
    date: String,
    onDate: () -> Unit,
    tags: List<String>,
    onTags: () -> Unit,
    /** The tags to choose from, in place of the ones chosen, while they are. */
    tagRow: (@Composable () -> Unit)?,
    note: String,
    noting: Boolean,
    onNote: (String) -> Unit,
    onNoting: (Boolean) -> Unit,
    related: String?,
    onRelated: () -> Unit,
) {
    val t = LocalTokens.current
    val rows = buildList<@Composable () -> Unit> {
        add {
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
        if (tagRow != null) {
            add { FormLine("Tags", several = false, words = null, onClick = null) { Box(Modifier.weight(1f).padding(vertical = 8.dp)) { tagRow() } } }
        } else if (tags.isNotEmpty()) {
            add { FormLine("Tags", several = false, words = "Tags: ${tags.joinToString(", ")}", onClick = onTags) { Said(tags.joinToString(", ")) } }
        }
        if (noting || note.isNotEmpty()) {
            add { FormLine("Note", several = false, words = null, onClick = null) { Box(Modifier.weight(1f).padding(vertical = 12.dp)) { NoteField(note, noting, onNote, onNoting) } } }
        }
        related?.let { add { FormLine("Related", several = false, words = "Related to $it", onClick = onRelated) { Said(it) } } }
    }
    Column(verticalArrangement = Arrangement.spacedBy(ListItemDefaults.SegmentedGap)) {
        rows.forEachIndexed { i, row -> FormPart(i, rows.size, row) }
    }
}

/** What a row of the form says, on one line. */
@Composable
private fun RowScope.Said(text: String) {
    Text(text, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f).clearAndSetSemantics {})
}

/** The note, typed in its own row. [noting]: just asked for, so it takes the keyboard; left empty, its row goes. */
@Composable
private fun NoteField(note: String, noting: Boolean, onNote: (String) -> Unit, onNoting: (Boolean) -> Unit) {
    val t = LocalTokens.current
    val focus = remember { FocusRequester() }
    val manager = LocalFocusManager.current
    var active by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { if (noting) focus.requestFocus() }
    BasicTextField(
        value = note,
        onValueChange = onNote,
        textStyle = MaterialTheme.typography.bodyLarge.copy(color = t.text, fontWeight = FontWeight.SemiBold),
        cursorBrush = SolidColor(t.text),
        keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences, imeAction = ImeAction.Done),
        keyboardActions = KeyboardActions(onDone = { manager.clearFocus() }),
        maxLines = 4,
        modifier = Modifier
            .fillMaxWidth()
            .focusRequester(focus)
            .onFocusChanged {
                // The row stays while it is being typed in, emptied or not.
                if (it.isFocused != active) onNoting(it.isFocused)
                active = it.isFocused
            }
            .semantics { contentDescription = "Note" },
    )
}
