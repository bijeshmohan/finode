package app.finode.ui.entry

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.SegmentedListItem
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.Saver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.data.api.EntryForm
import app.finode.data.api.EntryFormView
import app.finode.data.api.IncomePreview
import app.finode.data.api.PayeeSuggestions
import app.finode.data.api.ContactRef
import app.finode.data.api.PickGroup
import app.finode.data.api.PickOption
import app.finode.data.api.SharePreview
import app.finode.data.api.SharePreviewAsk
import app.finode.data.api.savedCopy
import app.finode.entry.BillShare
import app.finode.entry.BillSplit
import app.finode.entry.CardRow
import app.finode.entry.Draft
import app.finode.entry.EditStart
import app.finode.entry.EntryCard
import app.finode.entry.Kind
import app.finode.entry.Part
import app.finode.entry.ShareDraft
import app.finode.entry.billShare
import app.finode.entry.categoryPart
import app.finode.entry.draft
import app.finode.entry.editStart
import app.finode.entry.groupOf
import app.finode.entry.incomeShare
import app.finode.entry.layOut
import app.finode.entry.offered
import app.finode.entry.optionOf
import app.finode.entry.side
import app.finode.entry.startBill
import app.finode.entry.startIncome
import app.finode.entry.started
import app.finode.entry.tagsOf
import app.finode.entry.usualOn
import app.finode.money.cleanAmount
import app.finode.money.dateChip
import app.finode.money.formatMoney
import app.finode.money.withCurrency
import app.finode.ui.accounts.NewAccountSheet
import app.finode.ui.categories.NewCategorySheet
import app.finode.ui.components.ActionButtons
import app.finode.ui.components.Books
import app.finode.ui.components.Done
import app.finode.ui.components.FigureFont
import app.finode.ui.components.FinIcon
import app.finode.ui.components.GroupButton
import app.finode.ui.components.LoadError
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.amountPad
import app.finode.ui.components.Open
import app.finode.ui.components.Page
import app.finode.ui.components.PickerSheet
import app.finode.ui.components.Piece
import app.finode.ui.components.pieceColors
import app.finode.ui.components.pieceShapes
import app.finode.ui.envelopes.EnvelopeFormSheet
import app.finode.ui.contacts.ContactFormSheet
import java.time.LocalDate
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.Json

/** The Add screen: a kind, an amount, where it came from and went, a day, a payee and a note; one Save. */
@Composable
fun AddScreen(
    api: Api,
    books: Books,
    modifier: Modifier,
    editId: String? = null,
    ask: Map<String, String> = emptyMap(),
    onBack: (() -> Unit)? = null,
    open: Open = {},
    onSaved: (String) -> Unit,
) {
    var form by remember { mutableStateOf<EntryFormView?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    // What the entry was when this form opened on it: what is typed is a change of that, whatever arrives meanwhile.
    var seen by rememberSaveable { mutableStateOf<String?>(null) }
    LaunchedEffect(attempt) {
        error = null
        if (editId != null && seen == null) seen = api.seen(editId)
        // The form opens at once on what the phone has, and takes the newest choices (accounts, categories) when they
        // come. An entry being changed waits for the server only while the phone has no books.
        if ((editId == null || seen != null) && form == null) savedCopy { api.entryForm(editId, ask) }?.let { form = it }
        try {
            form = api.entryForm(editId, ask)
        } catch (e: ApiError) {
            if (form == null) error = e.message
        }
    }
    val f = form
    if (f == null) {
        Box(modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            val message = error
            if (message != null) LoadError(message) { attempt++ } else CircularProgressIndicator()
        }
        return
    }
    val reload: () -> Unit = { attempt++ }
    if (editId == null) {
        // A contact's page starts a bill shared with them: "mode=split&with=<person>".
        val sharedWith = ask["with"]?.takeIf { ask["mode"] == "split" }
        EntryEditor(api, books, f, modifier, null, onBack, onSaved, reload, sharedWith = sharedWith)
        return
    }
    when (val start = editStart(f, books.places)) {
        is EditStart.Ready -> EntryEditor(api, books, f, modifier, editId, onBack, onSaved, reload, seen = seen)
        is EditStart.Elsewhere -> EditElsewhere(start.why, f, modifier, onBack, open)
    }
}

/** An entry this screen can't show whole: where it is changed instead. */
@Composable
private fun EditElsewhere(why: String, form: EntryFormView, modifier: Modifier, onBack: (() -> Unit)?, open: Open) {
    val t = LocalTokens.current
    Page(modifier, "Edit entry", onBack = onBack) {
        Column {
            Text(
                when (why) {
                    "contact" -> "This entry is done with a contact. Change it from their page: undo it there and record it again."
                    else -> "This entry has more lines than this screen shows. Change it in finode on the web."
                },
                color = t.text,
                modifier = Modifier.padding(16.dp),
            )
            val contact = form.contactPage
            if (why == "contact" && contact != null) {
                Box(Modifier.padding(16.dp)) { ActionButtons(listOf(GroupButton("Open their page", primary = true) { open("contact/$contact") })) }
            }
        }
    }
}

/** What the form asks more about, a small sheet each. */
private enum class Panel(val title: String) { POSTING("Posting day"), RELATED("Related entry"), INCOME("Split with contacts") }

/** A row being chosen: one there is, or the one still open ([row] null). */
private data class Picking(val part: Part, val row: String?)

/** A new account, category or envelope being made from a picker, for the row that was being chosen: when the form comes
 * back with it, it is that row's. [what]: "account", "expense" or "income" (a category), or "envelope". */
private data class Making(val what: String, val name: String, val picking: Picking, val known: Set<String>)

/** Which day is being chosen: the entry's ([row] null), or the day an account posts. */
private data class Choosing(val row: TypingRow?)

private val cardSaver = Saver<EntryCard, String>(
    save = { Json.encodeToString(EntryCard.serializer(), it) },
    restore = { Json.decodeFromString(EntryCard.serializer(), it) },
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun EntryEditor(
    api: Api,
    books: Books,
    form: EntryFormView,
    modifier: Modifier,
    editId: String?,
    onBack: (() -> Unit)?,
    onSaved: (String) -> Unit,
    reload: () -> Unit,
    sharedWith: String? = null,
    seen: String? = null,
) {
    val haptics = LocalHapticFeedback.current
    val scope = rememberCoroutineScope()
    val groups = form.groups
    val envelopes = form.envelopes
    var card by rememberSaveable(stateSaver = cardSaver) { mutableStateOf(started(form, books.places)) }
    // The entry's own amount is being typed: the usual accounts stand over the number pad. The pad put away ends it.
    var counting by remember { mutableStateOf(false) }
    val pad = WindowInsets.ime.getBottom(LocalDensity.current) > 0
    var padShown by remember { mutableStateOf(false) }
    // The row that takes the number pad next.
    var typing by remember { mutableStateOf<TypingRow?>(null) }
    val focus = LocalFocusManager.current
    LaunchedEffect(pad) {
        if (padShown && !pad && counting) focus.clearFocus()
        padShown = pad
    }
    // A new entry starts at its amount, with the number pad up.
    val starts = remember { editId == null && card.total.isEmpty() }
    var date by rememberSaveable { mutableStateOf(form.date) }
    var payee by rememberSaveable { mutableStateOf(form.payee) }
    var note by rememberSaveable { mutableStateOf(form.comment) }
    var tags by rememberSaveable { mutableStateOf(form.tags.joinToString(", ")) }
    // Money lent to or borrowed from a contact kept outside the budget: their Outside account.
    var outside by rememberSaveable { mutableStateOf(form.outside) }
    var related by remember { mutableStateOf(form.related) }
    // A person named after "@" on an expense or an income: a gift to or from them, nothing owed.
    var contact by remember { mutableStateOf(form.payeeContact) }
    var pickedName by remember { mutableStateOf<String?>(null) }
    var suggestions by remember { mutableStateOf(PayeeSuggestions()) }
    var panel by rememberSaveable { mutableStateOf<Panel?>(null) }
    var picking by remember { mutableStateOf<Picking?>(null) }
    var choosing by remember { mutableStateOf<Choosing?>(null) }
    var making by remember { mutableStateOf<Making?>(null) }
    // What was just made, until the form comes back with it.
    var made by remember { mutableStateOf<Making?>(null) }
    // Who shares a bill you paid (2026-12-22), set in its own sheet; it is shared while anyone is ticked.
    var bill by remember { mutableStateOf(if (sharedWith != null) BillSplit(contacts = listOf(sharedWith)) else startBill(form)) }
    var splittingBill by remember { mutableStateOf(false) }
    // The first person is being added, from the split sheet; then whether they were, until the form comes back with them.
    var meeting by remember { mutableStateOf(false) }
    var met by remember { mutableStateOf(false) }
    // The payee is being typed, in its place under the amount.
    var naming by rememberSaveable { mutableStateOf(false) }
    // The Tags row shows what can be chosen.
    var tagging by rememberSaveable { mutableStateOf(false) }
    // The note is being typed, in its own row.
    var noting by remember { mutableStateOf(false) }
    // An income shared with contacts, set in its own sheet: each one's part, and what they received of it for you.
    val income = remember { startIncome(form) }
    var sharesIncome by rememberSaveable { mutableStateOf(income.contacts.isNotEmpty()) }
    var contacts by remember { mutableStateOf(income.contacts) }
    val values = remember { mutableStateMapOf<String, String>().apply { putAll(income.parts) } }
    val received = remember { mutableStateMapOf<String, String>().apply { putAll(income.received) } }
    var othersReceived by rememberSaveable { mutableStateOf(income.received.isNotEmpty()) }
    // What the server makes of a share, and what it was asked: the figures of another amount are never shown.
    var preview by remember { mutableStateOf<SharePreview?>(null) }
    var previewOf by remember { mutableStateOf("") }
    var previewNote by remember { mutableStateOf<String?>(null) }
    var saving by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<String?>(null) }

    val kind = card.kind
    val money = { amount: String -> withCurrency(formatMoney(amount, books.grouping), books.currency) }
    val contactsGroup = groups.firstOrNull { it.title == "Contacts" }
    val friends = contactsGroup?.options.orEmpty()
    // Also before there is anyone to share with: the sheet then offers to add them.
    val canShare = kind != Kind.TRANSFER
    val sharesBill = canShare && kind == Kind.EXPENSE && bill.contacts.isNotEmpty()
    val sharedIncome = canShare && kind == Kind.INCOME && sharesIncome
    val isShared = sharesBill || sharedIncome
    val draftShare = if (kind == Kind.EXPENSE) {
        billShare(card.total, bill)
    } else {
        incomeShare(
            card.total, card.from.firstOrNull()?.choice, card.to.firstOrNull()?.choice, contacts, values.toMap(),
            if (othersReceived) received.toMap() else emptyMap(),
        )
    }
    val canName = !isShared && kind != Kind.TRANSFER
    val previewKey = if (isShared && draftShare is ShareDraft.Ready) "${card.total}|${draftShare.share}" else "none"
    val worked = preview.takeIf { previewOf == previewKey }
    // What is yours of a bill; empty until the server has said.
    val share = if (sharesBill) BillShare(worked?.expense?.userShare.orEmpty(), worked?.expense?.othersOwe.orEmpty()) else null
    val laid = layOut(card, groups, share, outside).let { if (sharedIncome) it.copy(way = null, contact = true) else it }
    // Every account, category and envelope the form offers.
    val known = remember(form) { (groups.flatMap { it.options } + envelopes).map { it.id }.toSet() }

    fun turn(next: Kind) {
        if (next == kind) return
        haptics.performHapticFeedback(HapticFeedbackType.SegmentTick)
        typing = null
        sharesIncome = false
        card = card.turned(next, groups)
    }

    // An income shared with contacts has one category and one account.
    fun shareIncome(on: Boolean) {
        sharesIncome = on
        if (!on) return
        typing = null
        fun one(rows: List<CardRow>) = rows.take(1).map { it.copy(amount = "") }
        card = card.copy(from = one(card.from), to = one(card.to))
        panel = Panel.INCOME
    }

    // The ones ticked become the part's rows; the number pad goes to the first that waits for its amount.
    fun choose(ids: List<String>, part: Part) {
        picking = null
        if (ids.size > 1 && part != Part.ENVELOPES && ids.any { groupOf(it, groups) == "Contacts" }) {
            problem = "A contact goes alone on their side."
            return
        }
        card = card.asDrawn(part, laid).ticked(ids, part)
        val rows = card[part]
        typing = rows.firstOrNull { it.amount.isEmpty() }?.takeIf { rows.size > 1 }?.let { TypingRow(part, it.id) }
    }

    // The first person is there: an income's sharing opens on them, a bill's sheet has them ticked.
    LaunchedEffect(friends.isEmpty()) {
        if (!met || friends.isEmpty()) return@LaunchedEffect
        met = false
        if (splittingBill && kind == Kind.INCOME) {
            splittingBill = false
            contacts = friends.map { it.id }
            shareIncome(true)
        }
    }

    // What was just made goes on the row it was made for.
    LaunchedEffect(known) {
        val new = made ?: return@LaunchedEffect
        val part = new.picking.part
        val options = if (part == Part.ENVELOPES) envelopes else offered(side(kind, part), groups).flatMap { it.options }
        val option = options.firstOrNull { it.id !in new.known } ?: return@LaunchedEffect
        card = card.asDrawn(part, laid).chosen(option.id, part, new.picking.row)
        made = null
    }

    // The chips under the payee: names while typing, contacts after an "@" (an edit offers contacts only).
    LaunchedEffect(payee, contact) {
        suggestions = PayeeSuggestions()
        val typed = payee.trim()
        if (typed.isEmpty() || contact != null || typed == pickedName) return@LaunchedEffect
        delay(250)
        suggestions = try {
            api.payeeSuggestions(typed, editId != null)
        } catch (e: ApiError) {
            PayeeSuggestions()
        }
    }

    // What sharing the bill or income would do, as finode works it out, once there is enough to ask about.
    LaunchedEffect(previewKey) {
        previewNote = null
        if (!isShared || previewKey == previewOf || draftShare !is ShareDraft.Ready) return@LaunchedEffect
        if (editId == null || previewOf.isNotEmpty()) delay(400) // an entry being changed opens with its figures
        try {
            preview = api.sharePreview(SharePreviewAsk(card.total, date, payee.trim(), draftShare.share))
            previewOf = previewKey
        } catch (e: ApiError) {
            previewNote = e.message
        }
    }

    // The entry as it is sent, or null with the problem said.
    fun ready(): EntryForm? {
        var entry = EntryForm(
            kind = kind.key,
            date = date,
            payee = payee.trim().ifEmpty { null },
            comment = note.trim().ifEmpty { null },
            tags = tagsOf(tags),
            relatedId = related?.id,
        )
        if (isShared) {
            when (draftShare) {
                is ShareDraft.Missing -> {
                    problem = draftShare.what
                    return null
                }
                is ShareDraft.Ready -> entry = entry.copy(share = draftShare.share, total = card.total)
            }
            if (kind == Kind.INCOME) return entry
        } else {
            entry = entry.copy(payeeContact = if (canName) contact?.id else null, outside = laid.contact && outside)
        }
        // Until your share of a bill is worked out, one category stands for all of it; a split and an
        // envelope need its figures.
        val waiting = share != null && share.mine.isEmpty()
        if (waiting && (card.to.size > 1 || card.to.any { it.amount.isNotEmpty() } || card.envelopes.isNotEmpty())) {
            problem = previewNote ?: "Working out your share: try again in a moment"
            return null
        }
        val figures = if (waiting) layOut(card, groups, BillShare(mine = card.total)) else laid
        return when (val d = draft(card, figures, groups, envelopes)) {
            is Draft.Missing -> {
                problem = d.what
                null
            }
            is Draft.Ready -> entry.copy(rows = d.rows, envelopes = d.envelopes)
        }
    }

    fun save() {
        problem = null
        val entry = ready() ?: return
        saving = true
        scope.launch {
            try {
                if (editId != null) api.updateEntry(editId, entry, seen) else api.saveEntry(entry)
                onSaved("Saved")
            } catch (e: ApiError) {
                haptics.performHapticFeedback(HapticFeedbackType.Reject)
                problem = e.message
            } finally {
                saving = false
            }
        }
    }

    val canOutside = laid.contact && !isShared
    // The accounts chosen, which may post on a day of their own (a card that posts later).
    val postings = if (sharedIncome) emptyList() else {
        listOf(Part.FROM, Part.TO).filter { it != categoryPart(kind) }
            .flatMap { part -> card[part].filter { groupOf(it.choice, groups) != "Contacts" }.map { part to it } }
    }
    // The number pad and the keyboard are only for what is being typed: anything else puts them away.
    fun rest() {
        focus.clearFocus()
        tagging = false
        naming = false
    }
    fun pick(part: Part, row: String?) {
        rest()
        picking = Picking(part, row)
    }
    fun shareWith() {
        rest()
        if (kind == Kind.EXPENSE || friends.isEmpty()) splittingBill = true else if (sharesIncome) panel = Panel.INCOME else shareIncome(true)
    }
    val labels = tagsOf(tags)
    // The first account still to choose: whose usual ones are offered, and where the number pad's Next goes.
    val open = listOf(Part.FROM, Part.TO).firstOrNull { it != categoryPart(kind) && card[it].isEmpty() }
    val usual = if (open == null || !counting) emptyList() else usualOn(kind, open, form.usualAccounts, (card.from + card.to).map { it.choice }, groups)
    FormPage(
        kind = kind,
        modifier = modifier,
        saving = saving,
        problem = problem,
        quiet = naming,
        // What the entry does not say yet. Once said it is a row, and gone from here.
        tools = buildList {
            if (!tagging && labels.isEmpty()) {
                add(
                    MenuLine("Tags", "hash") {
                        rest()
                        tagging = true
                    },
                )
            }
            if (!noting && note.isBlank()) {
                add(
                    MenuLine("Note", "list") {
                        rest()
                        noting = true
                    },
                )
            }
        },
        menu = buildList {
            if (kind == Kind.TRANSFER) {
                add(
                    MenuLine("Swap From and To", "swap") {
                        typing = null
                        card = card.swapped()
                    },
                )
            }
            if (postings.isNotEmpty()) {
                add(
                    MenuLine("Posting day", "calendar") {
                        rest()
                        panel = Panel.POSTING
                    },
                )
            }
        },
        onClose = { onBack?.invoke() },
        onKind = { turn(it) },
        onSave = { save() },
        usual = open?.takeIf { usual.isNotEmpty() }?.let { part ->
            { place -> UsualAccountsRow(usual, place, onPick = { card = card.chosen(it, part, null) }, onAll = { pick(part, null) }) }
        },
        amount = { room ->
            Figure(
                card.total,
                { card = card.copy(total = it) },
                dense = laid.count >= DENSE_CARD,
                room = room,
                books = books,
                wanted = starts,
                onFocus = {
                    counting = true
                    naming = false
                    tagging = false
                },
                onLeave = { counting = false },
                onNext = open?.let { part -> { pick(part, null) } },
            )
        },
        payee = {
            val someone = if (canName) suggestions.contacts else emptyList()
            fun take(name: String, who: ContactRef?): () -> Unit = {
                pickedName = name
                payee = name
                if (who != null) contact = who
                naming = false
            }
            PayeeLine(
                payee, naming, laid.count >= DENSE_CARD,
                suggested = suggestions.names.map { it to take(it, null) } + someone.map { "@" + it.name to take(it.name, it) },
                onOpen = {
                    tagging = false
                    naming = true
                },
                onType = { payee = it },
                onDone = { naming = false },
            )
            contact?.takeIf { canName && !naming }?.let { QuietLine("In ${it.name}'s activity, nothing owed", "close", action = "Take ${it.name} off") { contact = null } }
        },
    ) {
        val shared = if (!canShare) null else if (!isShared) SharedWith(emptyList(), null, none = true) { shareWith() } else {
            val shares = worked?.expense?.shares.orEmpty().associate { it.contactId to it.shareAmount }
            val chosen = friends.filter { it.id in (if (sharesBill) bill.contacts else contacts) }
            SharedWith(chosen.map { it.label to shares[it.id] }, sharedNote(chosen.isEmpty(), worked, previewNote, draftShare, money), mine = worked?.expense?.userShare) { shareWith() }
        }
        EntryCardView(
            card, laid, groups, envelopes, books, shared, typing,
            onAmount = { part, id, typed -> card = card.asDrawn(part, laid).changed(part, id) { it.copy(amount = typed) } },
            onPick = { part, at -> pick(part, at.id.takeIf { at.choice != null }) },
            inside = if (canOutside) !outside else null,
            onInside = { outside = !it },
        )
        FactsCard(
            date = if (date == books.today) "Today" else dateChip(date, books.today),
            onDate = {
                rest()
                choosing = Choosing(null)
            },
            tags = labels,
            onTags = {
                rest()
                tagging = true
            },
            tagRow = if (tagging) ({ TagRow(api, labels, { tags = it.joinToString(", ") }, payee) { rest() } }) else null,
            note = note,
            noting = noting,
            onNote = { note = it },
            onNoting = { noting = it },
            related = related?.title,
            onRelated = {
                rest()
                panel = Panel.RELATED
            },
        )
    }
    panel?.let { which ->
        val t = LocalTokens.current
        ModalBottomSheet(onDismissRequest = { panel = null }, containerColor = t.bg) {
            Column(
                Modifier.imePadding().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 24.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Text(which.title, color = t.text, style = MaterialTheme.typography.titleLarge)
                when (which) {
                    Panel.POSTING -> postings.forEach { (part, at) ->
                        PostingDay(
                            optionOf(at.choice, groups)?.label ?: "The account", at.postsOn, books,
                            onChoose = { choosing = Choosing(TypingRow(part, at.id)) },
                            onClear = { card = card.changed(part, at.id) { it.copy(postsOn = null) } },
                        )
                    }
                    Panel.RELATED -> related?.let { r ->
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text("Related to", color = t.muted, style = MaterialTheme.typography.bodySmall)
                                Text(r.title + " · " + dateChip(r.date, books.today), color = t.text, style = MaterialTheme.typography.bodyLarge)
                            }
                            IconButton(
                                onClick = {
                                    related = null
                                    panel = null
                                },
                            ) { FinIcon("close", size = 20.dp, tint = t.muted, label = "Not related") }
                        }
                    }
                    Panel.INCOME -> if (kind == Kind.INCOME && contactsGroup != null) {
                        TickRow("Shared with contacts", sharesIncome) { shareIncome(!sharesIncome) }
                        if (sharesIncome) {
                            IncomeShareFields(
                                contactsGroup.options, contacts, values, received, othersReceived, worked?.income, books,
                                note = previewNote ?: (draftShare as? ShareDraft.Missing)?.what?.takeIf { contacts.isNotEmpty() }
                                    ?: "Share an income you received with the contacts you choose.",
                                onContacts = { contacts = it },
                                onOthers = { othersReceived = !othersReceived },
                            )
                        }
                    }
                }
                Button(onClick = { panel = null }, modifier = Modifier.fillMaxWidth().height(52.dp)) { Text("Done") }
            }
        }
    }

    if (splittingBill && friends.isEmpty()) {
        NobodySheet(if (card.total.isEmpty()) "Split" else "Split ${money(card.total)}", onDismiss = { splittingBill = false }) { meeting = true }
    } else if (splittingBill && kind == Kind.EXPENSE) {
        // Whoever was just added is ticked right away.
        val start = if (met) BillSplit(contacts = friends.map { it.id }) else bill
        BillSplitSheet(api, books, friends, card.total, date, start, onDismiss = { splittingBill = false }) {
            bill = it
            splittingBill = false
        }
    }
    if (meeting) {
        ContactFormSheet(api, books, null, onDismiss = { meeting = false }) {
            met = true
            reload()
        }
    }

    picking?.let { at ->
        val filing = at.part == Part.ENVELOPES
        val category = at.part == categoryPart(kind)
        val rows = card[at.part]
        val makes = if (filing) "envelope" else if (!category) "account" else if (kind == Kind.INCOME) "income" else "expense"
        // One side cannot hold what the other has, nor one row what another row has.
        val across = if (filing || category) emptyList() else card[if (at.part == Part.FROM) Part.TO else Part.FROM]
        PickerSheet(
            title = side(kind, at.part).title,
            groups = if (filing) listOf(PickGroup("", envelopes)) else offered(side(kind, at.part), groups),
            books = books,
            holds = filing,
            noun = if (makes == "income" || makes == "expense") "category" else makes,
            taken = (across + rows.filter { it.id != at.row }).mapTo(mutableSetOf()) { it.choice },
            // A part that has several opens with them ticked: that is how one is added or taken off.
            startTicked = rows.map { it.choice }.takeIf { rows.size > 1 && at.row != null },
            onDismiss = { picking = null },
            onNew = { name ->
                picking = null
                making = Making(makes, name, at, known)
            },
            onMany = if (sharedIncome) null else ({ ids -> choose(ids, at.part) }),
        ) { id ->
            card = card.asDrawn(at.part, laid).chosen(id, at.part, at.row)
            picking = null
        }
    }

    choosing?.let { which ->
        val at = which.row
        val initial = at?.let { r -> card[r.part].firstOrNull { it.id == r.id }?.postsOn } ?: date
        val state = rememberDatePickerState(initialSelectedDateMillis = LocalDate.parse(initial).toEpochDay() * DAY_MS)
        DatePickerDialog(
            onDismissRequest = { choosing = null },
            confirmButton = {
                TextButton(onClick = {
                    state.selectedDateMillis?.let {
                        val day = LocalDate.ofEpochDay(it / DAY_MS).toString()
                        if (at == null) {
                            date = day
                            card = card.dated(day)
                        } else {
                            // A line cannot post before its entry.
                            card = card.changed(at.part, at.id) { row -> row.copy(postsOn = day.takeIf { day > date }) }
                        }
                    }
                    choosing = null
                }) { Text("OK") }
            },
            dismissButton = { TextButton(onClick = { choosing = null }) { Text("Cancel") } },
        ) { DatePicker(state = state) }
    }

    // A new account, category or envelope from a picker: once saved, the form is read again with it in it.
    making?.let { what ->
        val dismiss = { making = null }
        val done: Done = {
            made = what
            making = null
            reload()
        }
        when (what.what) {
            "account" -> NewAccountSheet(api, books, dismiss, done)
            "envelope" -> EnvelopeFormSheet(api, dismiss, done, startName = what.name)
            else -> NewCategorySheet(api, what.what, dismiss, done, startName = what.name)
        }
    }
}

private const val DAY_MS = 86_400_000L

/** What a shared entry still asks for, or what an income shared with contacts leaves you; none once the shares say it all. */
private fun sharedNote(nobody: Boolean, worked: SharePreview?, note: String?, draft: ShareDraft, money: (String) -> String): String? {
    val income = worked?.income
    return when {
        nobody -> "Choose who shares it"
        income != null -> "Yours ${money(income.yourIncome)}"
        worked?.expense != null -> null
        note != null -> note
        draft is ShareDraft.Missing -> draft.what
        else -> null
    }
}

@Composable
private fun TickRow(label: String, on: Boolean, onClick: () -> Unit) {
    SegmentedListItem(
        checked = on,
        onCheckedChange = { onClick() },
        shapes = pieceShapes(),
        colors = pieceColors(),
        leadingContent = { Checkbox(checked = on, onCheckedChange = null) },
    ) { Text(label) }
}

/** The day an account posts its line, when not the entry's own (a card that posts a day or two later). */
@Composable
private fun PostingDay(name: String, day: String?, books: Books, onChoose: () -> Unit, onClear: () -> Unit) {
    if (day == null) {
        TextButton(onClick = onChoose) { Text("$name posts it on another day") }
        return
    }
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.weight(1f)) { ChoiceField("$name posts it on", dateChip(day, books.today), onClick = onChoose) }
        IconButton(onClick = onClear) { FinIcon("close", size = 20.dp, tint = LocalTokens.current.muted, label = "Same day as the entry") }
    }
}

/** An income shared with contacts: who, each one's part, who received some of it for you, and what the server makes of it. */
@Composable
private fun IncomeShareFields(
    options: List<PickOption>,
    contacts: List<String>,
    values: MutableMap<String, String>,
    received: MutableMap<String, String>,
    othersReceived: Boolean,
    income: IncomePreview?,
    books: Books,
    note: String,
    onContacts: (List<String>) -> Unit,
    onOthers: () -> Unit,
) {
    val t = LocalTokens.current
    val names = options.associate { it.id to it.label }
    ContactsField(options, contacts, onContacts)
    contacts.forEach { id -> ShareValueField(names[id].orEmpty(), values[id].orEmpty(), "Amount", books) { values[id] = it } }
    if (contacts.isNotEmpty()) {
        Text("Each contact's part of the income", color = t.muted, style = MaterialTheme.typography.bodyMedium)
        TickRow("Someone else received some of it for you", othersReceived, onOthers)
        if (othersReceived) {
            contacts.forEach { id -> ShareValueField(names[id].orEmpty() + " received", received[id].orEmpty(), "Amount", books) { received[id] = it } }
        }
    }
    if (income == null) {
        Text(note, color = t.muted, style = MaterialTheme.typography.bodyMedium)
        return
    }
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        PreviewLine("Your income", income.yourIncome, true, books)
        income.theirs.forEach { part -> PreviewLine(part.name + " (you hold it for them)", part.amount, false, books) }
        income.receivedBy.forEach { part -> PreviewLine(part.name + " owes you", part.amount, false, books) }
    }
}

/** One person's share (or part) as typed: their name, and the figure at the right. */
@Composable
private fun ShareValueField(name: String, value: String, label: String, books: Books, onChange: (String) -> Unit) {
    val t = LocalTokens.current
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(name, color = t.text, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
        FilledField(
            value = value,
            onValueChange = { onChange(cleanAmount(it, books.places)) },
            label = { Text(label) },
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = amountPad(books.places)),
            modifier = Modifier.width(140.dp),
        )
    }
}

@Composable
private fun PreviewLine(label: String, amount: String, strong: Boolean, books: Books) {
    val t = LocalTokens.current
    Row {
        Text(label, color = if (strong) t.text else t.muted, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
        Text(formatMoney(amount, books.grouping), fontFamily = FigureFont, style = MaterialTheme.typography.bodyMedium, color = t.text)
    }
}

/** Who shares a bill: the person's own list, each ticked on or off. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ContactsField(options: List<PickOption>, chosen: List<String>, onChange: (List<String>) -> Unit) {
    val t = LocalTokens.current
    var open by remember { mutableStateOf(false) }
    val names = options.filter { it.id in chosen }.joinToString(", ") { it.label }
    ChoiceField("Shared with", names.ifEmpty { null }) { open = true }
    if (!open) return
    ModalBottomSheet(onDismissRequest = { open = false }, containerColor = t.bg) {
        LazyColumn(Modifier.padding(horizontal = 16.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(ListItemDefaults.SegmentedGap)) {
            itemsIndexed(options, key = { _, x -> x.id }) { i, option ->
                val on = option.id in chosen
                Piece(i, options.size) { TickRow(option.label, on) { onChange(if (on) chosen - option.id else chosen + option.id) } }
            }
            item {
                Button(onClick = { open = false }, modifier = Modifier.fillMaxWidth().padding(top = 16.dp).height(52.dp)) { Text("Done") }
            }
        }
    }
}

/** A labelled field that opens a sheet: Material's filled field with its arrow, tapped as one button. */
@Composable
internal fun ChoiceField(label: String, value: String?, empty: String = "Choose", onClick: () -> Unit) {
    val t = LocalTokens.current
    Box {
        TextField(
            value = value ?: empty,
            onValueChange = {},
            readOnly = true,
            enabled = false,
            label = { Text(label) },
            trailingIcon = { FinIcon("caret", size = 24.dp, tint = t.muted) },
            singleLine = true,
            colors = TextFieldDefaults.colors(
                disabledContainerColor = t.container,
                disabledTextColor = if (value == null) t.faint else t.text,
                disabledLabelColor = t.muted,
                disabledIndicatorColor = t.muted,
            ),
            modifier = Modifier.fillMaxWidth().clearAndSetSemantics {},
        )
        Box(
            Modifier
                .matchParentSize()
                .clip(TextFieldDefaults.shape)
                .clickable(role = Role.DropdownList, onClick = onClick)
                .semantics { contentDescription = "$label: ${value ?: empty}" },
        )
    }
}

/** A Material filled text field in the app's tonal container. */
@Composable
internal fun FilledField(
    value: String,
    onValueChange: (String) -> Unit,
    label: @Composable () -> Unit,
    modifier: Modifier = Modifier,
    singleLine: Boolean = false,
    keyboardOptions: KeyboardOptions = KeyboardOptions.Default,
    keyboardActions: KeyboardActions = KeyboardActions.Default,
) {
    val t = LocalTokens.current
    TextField(
        value = value,
        onValueChange = onValueChange,
        label = label,
        singleLine = singleLine,
        keyboardOptions = keyboardOptions,
        keyboardActions = keyboardActions,
        colors = TextFieldDefaults.colors(focusedContainerColor = t.container, unfocusedContainerColor = t.container),
        modifier = modifier,
    )
}
