package app.finode.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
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
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.SuggestionChip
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
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.EntryForm
import app.finode.api.EntryFormView
import app.finode.api.IncomePreview
import app.finode.api.PayeeSuggestions
import app.finode.api.PersonRef
import app.finode.api.PickGroup
import app.finode.api.PickOption
import app.finode.api.SharePreview
import app.finode.api.SharePreviewAsk
import app.finode.api.savedCopy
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
import app.finode.entry.namesOf
import app.finode.entry.offered
import app.finode.entry.optionOf
import app.finode.entry.side
import app.finode.entry.started
import app.finode.entry.tagsOf
import app.finode.money.cleanAmount
import app.finode.money.dateChip
import app.finode.money.formatMoney
import app.finode.money.withCurrency
import java.time.LocalDate
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.Json
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.SegmentedListItem
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.clearAndSetSemantics

internal const val SAVED_OFFLINE = "Saved on this phone. It will sync when you're back online."

/** Keeps a new entry with a person on it on the phone to send when the network returns, and asks for that to happen even if the app is
 * closed by then. False when this app has nowhere to keep it. */
internal fun keepOffline(api: Api, context: android.content.Context, form: EntryForm, payee: String, kind: Kind, amount: String): Boolean {
    val outbox = api.outbox ?: return false
    outbox.add(form, payee.trim().ifEmpty { kind.label }, amount, kind.key)
    app.finode.sync.OutboxWorker.schedule(context)
    return true
}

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
    /** The kind picked from the + sheet (2026-12-13). */
    startKind: Kind? = null,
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
        // A person's page starts a bill shared with them: "mode=split&with=<person>".
        val sharedWith = ask["with"]?.takeIf { ask["mode"] == "split" }
        EntryEditor(api, books, f, modifier, null, onBack, onSaved, reload, sharedWith = sharedWith, startKind = startKind)
        return
    }
    when (val start = editStart(f)) {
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
                    "person" -> "This entry is done with a person. Change it from their page: undo it there and record it again."
                    "shared" -> "This bill is shared with people. Change it in finode on the web for now."
                    else -> "This entry has more lines than this screen shows. Change it in finode on the web."
                },
                color = t.text,
                modifier = Modifier.padding(16.dp),
            )
            val person = form.personPage
            if (why == "person" && person != null) {
                Box(Modifier.padding(16.dp)) { ActionButtons(listOf(GroupButton("Open their page", primary = true) { open("person/$person") })) }
            }
        }
    }
}

/** The bold page's small sheets. */
private enum class Panel { PAYEE, NOTE, MORE }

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
    startKind: Kind? = null,
    seen: String? = null,
) {
    val haptics = LocalHapticFeedback.current
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    val groups = form.groups
    val envelopes = form.envelopes
    var card by rememberSaveable(stateSaver = cardSaver) {
        // The kind picked from the + sheet wins: a blank form still says a kind (expense), which must not override it.
        mutableStateOf(started(form).let { if (startKind != null && editId == null) it.turned(startKind, form.groups) else it })
    }
    var typing by remember { mutableStateOf<TypingRow?>(null) }
    var date by rememberSaveable { mutableStateOf(form.date) }
    var payee by rememberSaveable { mutableStateOf(form.payee) }
    var note by rememberSaveable { mutableStateOf(form.comment) }
    var tags by rememberSaveable { mutableStateOf(form.tags.joinToString(", ")) }
    // Money lent to or borrowed from a person kept outside the budget (a large loan): their Outside account.
    var outside by rememberSaveable { mutableStateOf(form.outside) }
    var related by remember { mutableStateOf(form.related) }
    // A person named after "@" on an expense or an income: a gift to or from them, nothing owed.
    var person by remember { mutableStateOf(form.payeePerson) }
    var pickedName by remember { mutableStateOf<String?>(null) }
    var suggestions by remember { mutableStateOf(PayeeSuggestions()) }
    var panel by rememberSaveable { mutableStateOf<Panel?>(null) }
    var picking by remember { mutableStateOf<Picking?>(null) }
    var choosing by remember { mutableStateOf<Choosing?>(null) }
    var making by remember { mutableStateOf<Making?>(null) }
    // What was just made, until the form comes back with it.
    var made by remember { mutableStateOf<Making?>(null) }
    // Who shares a bill you paid (2026-12-22), set in its own sheet; it is shared while anyone is ticked.
    var bill by remember { mutableStateOf(BillSplit(people = listOfNotNull(sharedWith))) }
    var splittingBill by remember { mutableStateOf(false) }
    // An income shared with people, set under More: each one's part, and what they received of it for you.
    var sharesIncome by rememberSaveable { mutableStateOf(false) }
    var people by remember { mutableStateOf(emptyList<String>()) }
    val values = remember { mutableStateMapOf<String, String>() }
    val received = remember { mutableStateMapOf<String, String>() }
    var othersReceived by rememberSaveable { mutableStateOf(false) }
    // What the server makes of a share, and what it was asked: the figures of another amount are never shown.
    var preview by remember { mutableStateOf<SharePreview?>(null) }
    var previewOf by remember { mutableStateOf("") }
    var previewNote by remember { mutableStateOf<String?>(null) }
    var saving by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<String?>(null) }

    val kind = card.kind
    val money = { amount: String -> withCurrency(formatMoney(amount, books.grouping), books.currency) }
    // Sharing is for a new entry; a shared bill is edited on the web.
    val peopleGroup = if (editId == null) groups.firstOrNull { it.title == "People" } else null
    val canShare = peopleGroup != null && kind != Kind.TRANSFER
    val sharesBill = canShare && kind == Kind.EXPENSE && bill.people.isNotEmpty()
    val sharedIncome = canShare && kind == Kind.INCOME && sharesIncome
    val isShared = sharesBill || sharedIncome
    val draftShare = if (kind == Kind.EXPENSE) {
        billShare(card.total, bill)
    } else {
        incomeShare(
            card.total, card.from.firstOrNull()?.choice, card.to.firstOrNull()?.choice, people, values.toMap(),
            if (othersReceived) received.toMap() else emptyMap(),
        )
    }
    val canName = !isShared && kind != Kind.TRANSFER
    val previewKey = if (isShared && draftShare is ShareDraft.Ready) "${card.total}|${draftShare.share}" else "none"
    val worked = preview.takeIf { previewOf == previewKey }
    // What is yours of a bill; empty until the server has said.
    val share = if (sharesBill) BillShare(worked?.expense?.userShare.orEmpty(), worked?.expense?.othersOwe.orEmpty()) else null
    val laid = layOut(card, groups, share).let { if (sharedIncome) it.copy(way = null, person = true) else it }
    // Every account, category and envelope the form offers.
    val known = remember(form) { (groups.flatMap { it.options } + envelopes).map { it.id }.toSet() }

    fun turn(next: Kind) {
        if (next == kind) return
        haptics.performHapticFeedback(HapticFeedbackType.SegmentTick)
        typing = null
        sharesIncome = false
        card = card.turned(next, groups)
    }

    // An income shared with people has one category and one account.
    fun shareIncome(on: Boolean) {
        sharesIncome = on
        if (!on) return
        typing = null
        fun one(rows: List<CardRow>) = rows.take(1).map { it.copy(amount = "") }
        card = card.copy(from = one(card.from), to = one(card.to))
        panel = Panel.MORE
    }

    // The ones ticked become the part's rows; the keypad moves to the first that waits for its amount.
    fun choose(ids: List<String>, part: Part) {
        picking = null
        if (ids.size > 1 && part != Part.ENVELOPES && ids.any { groupOf(it, groups) == "People" }) {
            problem = "A person goes alone on their side."
            return
        }
        card = card.ticked(ids, part)
        val rows = card[part]
        typing = rows.firstOrNull { it.amount.isEmpty() }?.takeIf { rows.size > 1 }?.let { TypingRow(part, it.id) }
    }

    // What was just made goes on the row it was made for.
    LaunchedEffect(known) {
        val new = made ?: return@LaunchedEffect
        val part = new.picking.part
        val options = if (part == Part.ENVELOPES) envelopes else offered(side(kind, part), groups).flatMap { it.options }
        val option = options.firstOrNull { it.id !in new.known } ?: return@LaunchedEffect
        card = card.chosen(option.id, part, new.picking.row)
        made = null
    }

    // The chips under the payee: names while typing, people after an "@" (an edit offers people only).
    LaunchedEffect(payee, person) {
        suggestions = PayeeSuggestions()
        val typed = payee.trim()
        if (typed.isEmpty() || person != null || typed == pickedName) return@LaunchedEffect
        delay(250)
        suggestions = try {
            api.payeeSuggestions(typed, editId != null)
        } catch (e: ApiError) {
            PayeeSuggestions()
        }
    }

    // What sharing the bill or income would do, as the server works it out, once there is enough to ask about.
    LaunchedEffect(previewKey) {
        previewNote = null
        if (!isShared || previewKey == previewOf || draftShare !is ShareDraft.Ready) return@LaunchedEffect
        delay(400)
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
            entry = entry.copy(payeeContact = if (canName) person?.id else null, outside = laid.person && outside)
        }
        // Until the server has worked out your share of a bill, one category stands for all of it; a split and an
        // envelope need its figures.
        val waiting = share != null && share.mine.isEmpty()
        if (waiting && (card.to.size > 1 || card.envelopes.isNotEmpty())) {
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
                // An entry with a person on it is the server's to save. Offline, a new one waits to be sent; a change
                // needs the server there and then.
                if (e.offline && editId == null && keepOffline(api, context, entry, payee, kind, card.total)) {
                    onSaved(SAVED_OFFLINE)
                } else {
                    haptics.performHapticFeedback(HapticFeedbackType.Reject)
                    problem = e.message
                }
            } finally {
                saving = false
            }
        }
    }

    // An entry's page takes its kind's colour (2026-12-13).
    KindPage(kind) { paint ->
        val row = typing?.takeIf { at -> card[at.part].size > 1 }?.let { at -> card[at.part].firstOrNull { it.id == at.id } }
        BoldEntryPage(
            paint = paint,
            kind = kind,
            amount = card.total,
            typing = row == null,
            payee = payee,
            dateLabel = if (date == books.today) "Today" else dateChip(date, books.today),
            books = books,
            modifier = modifier,
            dense = laid.count >= DENSE_CARD,
            card = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    EntryCardView(
                        card, laid, groups, envelopes, books, paint, typing,
                        onType = { typing = it },
                        onPick = { part, at -> picking = Picking(part, at.id.takeIf { at.choice != null }) },
                        onSwap = {
                            typing = null
                            card = card.swapped()
                        },
                    )
                    if (isShared) {
                        val names = peopleGroup?.options.orEmpty().filter { it.id in (if (sharesBill) bill.people else people) }.map { it.label }
                        val owed = worked?.expense
                        val income = worked?.income
                        // "Asha and Ravi owe ₹2,000", or what the server or the split still asks for.
                        WithCard(
                            says = if (names.isEmpty()) "Choose who shares it" else {
                                namesOf(names) + if (owed != null) " ${if (names.size == 1) "owes" else "owe"} ${money(owed.othersOwe)}" else ""
                            },
                            quiet = when {
                                owed != null -> null
                                income != null -> "Yours: ${money(income.yourIncome)}"
                                else -> previewNote ?: (draftShare as? ShareDraft.Missing)?.what?.takeIf { names.isNotEmpty() }
                            },
                            paint = paint,
                        ) { if (sharesBill) splittingBill = true else panel = Panel.MORE }
                    }
                }
            },
            chips = {
                if (payee.isEmpty()) PageChip("Payee", "plus", false, paint) { panel = Panel.PAYEE }
                // A shared entry says who it is with on a card of its own.
                if (canShare && !isShared) PageChip("Split", "user", false, paint) { if (kind == Kind.EXPENSE) splittingBill = true else shareIncome(true) }
                PageChip("Note", "list", note.isNotEmpty(), paint) { panel = Panel.NOTE }
                val more = related != null || outside || (card.from + card.to).any { it.postsOn != null }
                PageChip("More", "more", more, paint) { panel = Panel.MORE }
            },
            tagRow = { TagRow(api, tagsOf(tags), { tags = it.joinToString(", ") }, payee, paint) },
            keypadAmount = row?.amount ?: card.total,
            problem = problem,
            saving = saving,
            saveLabel = if (editId != null) "Save changes" else "Save ${kind.key}",
            onClose = { onBack?.invoke() },
            onKind = { turn(it) },
            onDate = { choosing = Choosing(null) },
            onPayee = { panel = Panel.PAYEE },
            onKeypad = { typed ->
                val at = typing
                card = if (row != null && at != null) card.changed(at.part, at.id) { it.copy(amount = typed) } else card.copy(total = typed)
            },
            onAmountTap = { typing = null },
            onSave = { save() },
        )
        panel?.let { which ->
            ModalBottomSheet(onDismissRequest = { panel = null }, containerColor = paint.page) {
                Column(
                    Modifier.imePadding().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 24.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    when (which) {
                        Panel.PAYEE -> PayeeFields(
                            payee, suggestions.names, if (canName) suggestions.people else emptyList(), person?.takeIf { canName },
                            onType = { payee = it },
                            onTake = { name, someone ->
                                pickedName = name
                                payee = name
                                if (someone != null) person = someone
                                panel = null
                            },
                            onPerson = { person = null },
                            onDone = { panel = null },
                        )
                        Panel.NOTE -> FocusedField(note, { note = it }, "Note", singleLine = false) { panel = null }
                        Panel.MORE -> {
                            // What few entries need: a shared income, a loan kept outside the budget, the day an account
                            // posts, the related entry.
                            if (kind == Kind.INCOME && peopleGroup != null) {
                                TickRow("Shared with people", sharesIncome) { shareIncome(!sharesIncome) }
                                if (sharesIncome) {
                                    IncomeShareFields(
                                        peopleGroup.options, people, values, received, othersReceived, worked?.income, books,
                                        note = previewNote ?: (draftShare as? ShareDraft.Missing)?.what?.takeIf { people.isNotEmpty() }
                                            ?: "Share an income you received with the people you choose.",
                                        onPeople = { people = it },
                                        onOthers = { othersReceived = !othersReceived },
                                    )
                                }
                            }
                            if (laid.person && !isShared) {
                                KindToggle(listOf("inside" to "Inside the budget", "outside" to "Outside the budget"), if (outside) "outside" else "inside") { outside = it == "outside" }
                                Text(
                                    if (outside) {
                                        "A large loan kept apart: it does not count in Unallocated. Money from or into Cash or Credit still leaves or enters the budget."
                                    } else {
                                        "Counts in the budget, like any of your accounts."
                                    },
                                    color = paint.muted,
                                    style = MaterialTheme.typography.bodyMedium,
                                )
                            }
                            // The accounts chosen, which may post on a day of their own (a card that posts later).
                            if (!sharedIncome) {
                                listOf(Part.FROM, Part.TO).filter { it != categoryPart(kind) }.forEach { part ->
                                    card[part].filter { groupOf(it.choice, groups) != "People" }.forEach { at ->
                                        PostingDay(
                                            optionOf(at.choice, groups)?.label ?: "The account", at.postsOn, books,
                                            onChoose = { choosing = Choosing(TypingRow(part, at.id)) },
                                            onClear = { card = card.changed(part, at.id) { it.copy(postsOn = null) } },
                                        )
                                    }
                                }
                            }
                            related?.let { r ->
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Column(Modifier.weight(1f)) {
                                        Text("Related to", color = paint.muted, style = MaterialTheme.typography.bodySmall)
                                        Text(r.title + " · " + dateChip(r.date, books.today), color = paint.ink, style = MaterialTheme.typography.bodyLarge)
                                    }
                                    IconButton(onClick = { related = null }) { FinIcon("close", size = 20.dp, tint = paint.muted, label = "Not related") }
                                }
                            }
                        }
                    }
                    Button(onClick = { panel = null }, modifier = Modifier.fillMaxWidth().height(52.dp)) { Text("Done") }
                }
            }
        }
    }

    if (splittingBill && peopleGroup != null) {
        BillSplitSheet(api, books, peopleGroup.options, card.total, date, bill, onDismiss = { splittingBill = false }) {
            bill = it
            splittingBill = false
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
            card = card.chosen(id, at.part, at.row)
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
            "account" -> NewAccountSheet(api, dismiss, done)
            "envelope" -> EnvelopeFormSheet(api, dismiss, done, startName = what.name)
            else -> NewCategorySheet(api, what.what, dismiss, done, startName = what.name)
        }
    }
}

private const val DAY_MS = 86_400_000L

/** A field that has the keyboard as soon as its sheet opens. */
@Composable
private fun FocusedField(value: String, onChange: (String) -> Unit, label: String, singleLine: Boolean, onDone: () -> Unit) {
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { focus.requestFocus() }
    FilledField(
        value = value,
        onValueChange = onChange,
        label = { Text(label) },
        singleLine = singleLine,
        keyboardOptions = if (singleLine) KeyboardOptions(imeAction = ImeAction.Done) else KeyboardOptions.Default,
        keyboardActions = KeyboardActions(onDone = { onDone() }),
        modifier = Modifier.fillMaxWidth().focusRequester(focus),
    )
}

/** The payee, opened by + Payee or by its name: the field, and under it the names paid before as they are typed, or after
 * an "@" the people. */
@Composable
private fun PayeeFields(
    payee: String,
    names: List<String>,
    people: List<PersonRef>,
    person: PersonRef?,
    onType: (String) -> Unit,
    onTake: (String, PersonRef?) -> Unit,
    onPerson: () -> Unit,
    onDone: () -> Unit,
) {
    val t = LocalTokens.current
    FocusedField(payee, onType, "Payee or merchant", singleLine = true, onDone = onDone)
    if (names.isNotEmpty() || people.isNotEmpty()) {
        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            names.forEach { name -> SuggestionChip(onClick = { onTake(name, null) }, label = { Text(name) }) }
            people.forEach { p -> SuggestionChip(onClick = { onTake(p.name, p) }, label = { Text("@" + p.name) }) }
        }
    }
    if (person != null) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Saved in ${person.name}'s activity. Nothing is owed.", color = t.muted, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
            IconButton(onClick = onPerson) { FinIcon("close", size = 20.dp, tint = t.muted, label = "Take the person off") }
        }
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

/** An income shared with people: who, each one's part, who received some of it for you, and what the server makes of it. */
@Composable
private fun IncomeShareFields(
    options: List<PickOption>,
    people: List<String>,
    values: MutableMap<String, String>,
    received: MutableMap<String, String>,
    othersReceived: Boolean,
    income: IncomePreview?,
    books: Books,
    note: String,
    onPeople: (List<String>) -> Unit,
    onOthers: () -> Unit,
) {
    val t = LocalTokens.current
    val names = options.associate { it.id to it.label }
    PeopleField(options, people, onPeople)
    people.forEach { id -> ShareValueField(names[id].orEmpty(), values[id].orEmpty(), "Amount") { values[id] = it } }
    if (people.isNotEmpty()) {
        Text("Each person's part of the income", color = t.muted, style = MaterialTheme.typography.bodyMedium)
        TickRow("Someone else received some of it for you", othersReceived, onOthers)
        if (othersReceived) {
            people.forEach { id -> ShareValueField(names[id].orEmpty() + " received", received[id].orEmpty(), "Amount") { received[id] = it } }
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
private fun ShareValueField(name: String, value: String, label: String, onChange: (String) -> Unit) {
    val t = LocalTokens.current
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(name, color = t.text, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
        FilledField(
            value = value,
            onValueChange = { onChange(cleanAmount(it, 2)) },
            label = { Text(label) },
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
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
private fun PeopleField(options: List<PickOption>, chosen: List<String>, onChange: (List<String>) -> Unit) {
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
