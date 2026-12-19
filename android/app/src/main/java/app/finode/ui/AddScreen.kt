package app.finode.ui

import androidx.compose.foundation.clickable
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.ui.draw.clip
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.horizontalScroll
import androidx.compose.material3.FilterChip
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.savedCopy
import app.finode.api.EntryForm
import app.finode.api.EntryFormView
import app.finode.api.PickGroup
import app.finode.entry.Draft
import app.finode.entry.newStart
import app.finode.entry.Repeat
import app.finode.entry.tagsOf
import app.finode.api.RecurringForm
import app.finode.entry.Kind
import app.finode.entry.SideSpec
import app.finode.entry.crossingCategoryGroup
import app.finode.entry.draft
import app.finode.entry.fromSide
import app.finode.entry.noCategory
import app.finode.entry.withPerson
import app.finode.entry.offered
import app.finode.entry.optionOf
import app.finode.entry.toSide
import app.finode.money.cleanAmount
import app.finode.money.dateChip
import app.finode.money.formatMoney
import kotlinx.coroutines.launch
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Checkbox
import androidx.compose.material3.IconButton
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateMapOf
import app.finode.api.SharePreview
import app.finode.entry.Method
import app.finode.entry.ShareDraft
import app.finode.entry.shareDraft
import app.finode.api.PickOption
import app.finode.api.SharePreviewAsk
import app.finode.entry.SplitLine
import app.finode.entry.leftToAllocate
import app.finode.entry.splitDraft
import app.finode.entry.EditStart
import app.finode.entry.editStart
import kotlinx.coroutines.delay
import java.time.LocalDate
import androidx.compose.material3.SuggestionChip
import app.finode.api.PayeeSuggestions
import app.finode.api.RecurringFormView
import app.finode.entry.BUDGET_GROUPS
import app.finode.entry.EARNING
import app.finode.entry.OUTSIDE_GROUPS
import app.finode.entry.SPENDING
import app.finode.entry.withPostingDay
import app.finode.entry.AccountShare
import app.finode.entry.severalDraft
import app.finode.entry.shareAmounts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.combinedClickable

private enum class Picking { FROM, TO, CATEGORY }

internal const val SAVED_OFFLINE = "Saved on this phone. It will sync when you're back online."

/** Keeps a new entry on the phone to send when the network returns, and asks for that to happen even if the app is
 * closed by then. False when this app has nowhere to keep it. */
internal fun keepOffline(api: Api, context: android.content.Context, form: EntryForm, payee: String, kind: Kind, amount: String): Boolean {
    val outbox = api.outbox ?: return false
    outbox.add(form, payee.trim().ifEmpty { kind.label }, amount, kind.key)
    app.finode.sync.OutboxWorker.schedule(context)
    return true
}

/** The recurring form's own part: the rule being changed (none for a new one) and its schedule as the server has it. */
internal data class RuleSetup(val id: String?, val view: RecurringFormView)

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
    LaunchedEffect(attempt) {
        error = null
        // A new entry opens at once on the phone's copy of its choices (accounts, categories), and takes the server's
        // when they come; an entry being changed waits for the server, so it is never changed from an old copy
        // (2026-12-13).
        if (editId == null && form == null) savedCopy { api.entryForm(editId, ask) }?.let { form = it }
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
        EntryEditor(api, books, f, modifier, null, newStart(f), onBack, onSaved, reload = reload, sharedWith = sharedWith, startKind = startKind)
        return
    }
    when (val start = editStart(f)) {
        is EditStart.Ready -> EntryEditor(api, books, f, modifier, editId, start, onBack, onSaved, reload = reload)
        is EditStart.Elsewhere -> EditElsewhere(start.why, f, modifier, onBack, open)
    }
}

/** The recurring form: a rule's rows as the Add screen shows them, with its schedule; [ruleId] null makes a new one. */
@Composable
fun RuleEditScreen(api: Api, books: Books, ruleId: String?, modifier: Modifier, onBack: () -> Unit, onSaved: () -> Unit) {
    var view by remember { mutableStateOf<RecurringFormView?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(attempt) {
        error = null
        try {
            view = api.recurringForm(ruleId)
        } catch (e: ApiError) {
            error = e.message
        }
    }
    val v = view
    if (v == null) {
        Box(modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            val message = error
            if (message != null) LoadError(message) { attempt++ } else CircularProgressIndicator()
        }
        return
    }
    val form = v.asEntryForm()
    val start = if (ruleId == null) newStart(form) else editStart(form) as? EditStart.Ready
    if (ruleId != null && start == null) {
        val t = LocalTokens.current
        Column(modifier.fillMaxSize()) {
            PageTitle("Edit recurring", onBack = onBack)
            Text("This rule has more lines than this screen shows. Change it in finode on the web.", color = t.text, modifier = Modifier.padding(16.dp))
        }
        return
    }
    EntryEditor(api, books, form, modifier, null, start, onBack, { onSaved() }, rule = RuleSetup(ruleId, v), reload = { attempt++ })
}

/** An entry this screen can't show whole: where it is changed instead. */
@Composable
private fun EditElsewhere(why: String, form: EntryFormView, modifier: Modifier, onBack: (() -> Unit)?, open: Open) {
    val t = LocalTokens.current
    Column(modifier.fillMaxSize()) {
        PageTitle("Edit entry", onBack = onBack)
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
            Box(Modifier.padding(16.dp)) { ConnectedButtons(listOf(GroupButton("Open their page", primary = true) { open("person/$person") })) }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun EntryEditor(
    api: Api,
    books: Books,
    form: EntryFormView,
    modifier: Modifier,
    editId: String?,
    start: EditStart.Ready?,
    onBack: (() -> Unit)?,
    onSaved: (String) -> Unit,
    rule: RuleSetup? = null,
    reload: () -> Unit = {},
    sharedWith: String? = null,
    startKind: Kind? = null,
) {
    val t = LocalTokens.current
    val groups = form.groups
    // The kind picked from the + sheet wins: a blank form still says a kind (expense), which must not override it.
    var kind by rememberSaveable { mutableStateOf(startKind?.takeIf { editId == null && rule == null } ?: start?.kind ?: Kind.EXPENSE) }
    // The bold page (2026-12-13): its keypad shows while the amount is being typed; the small sheet it has open.
    var typing by rememberSaveable { mutableStateOf(true) }
    var panel by rememberSaveable { mutableStateOf<String?>(null) }
    var amount by rememberSaveable { mutableStateOf(start?.amount ?: "") }
    var from by rememberSaveable { mutableStateOf(start?.from) }
    var to by rememberSaveable { mutableStateOf(start?.to) }
    var category by rememberSaveable { mutableStateOf(start?.category) }
    // Money lent to or borrowed from a person kept outside the budget (a large loan): their Outside account.
    var outside by rememberSaveable { mutableStateOf(form.outside) }
    // An edited entry, or a new one started from somewhere (a repeat, a bill to pay), starts from what the form says.
    val started = editId != null || start != null || rule != null
    var date by rememberSaveable { mutableStateOf(if (started) form.date else books.today) }
    var payee by rememberSaveable { mutableStateOf(if (started) form.payee else "") }
    var note by rememberSaveable { mutableStateOf(if (started) form.comment else "") }
    var tags by rememberSaveable { mutableStateOf(if (started) form.tags.joinToString(", ") else "") }
    var repeat by rememberSaveable { mutableStateOf(Repeat.NEVER) }
    // The day the account posts it, when not the entry's own (a card that posts a day or two later).
    var postsOn by rememberSaveable { mutableStateOf(start?.postedOn) }
    var related by remember { mutableStateOf(form.related) }
    // A person named after "@" on an expense or an income: a gift to or from them, nothing owed.
    var person by remember { mutableStateOf(form.payeePerson) }
    var picked by remember { mutableStateOf(false) }
    var suggestions by remember { mutableStateOf(PayeeSuggestions()) }
    // A rule's schedule.
    var frequency by rememberSaveable { mutableStateOf(rule?.view?.frequency ?: "monthly") }
    var every by rememberSaveable { mutableStateOf((rule?.view?.every ?: 1).toString()) }
    var endDate by rememberSaveable { mutableStateOf(rule?.view?.endDate) }
    var picking by remember { mutableStateOf<Picking?>(null) }
    // Which day is being chosen: the entry's ("date"), the account's posting day ("posts") or a rule's end ("end").
    var choosing by remember { mutableStateOf<String?>(null) }
    // A new account or category made from a picker: "account", or the category's tab ("expense", "income").
    var making by remember { mutableStateOf<String?>(null) }
    // One category, a split across several ("lines"), or a bill shared equally with people ("people").
    var mode by rememberSaveable { mutableStateOf(if (start?.lines != null) "lines" else if (sharedWith != null) "people" else "one") }
    val lines = remember {
        val first = start?.lines.orEmpty()
        mutableStateListOf(*(first + List((2 - first.size).coerceAtLeast(0)) { SplitLine() }).toTypedArray())
    }
    var people by remember { mutableStateOf(listOfNotNull(sharedWith)) }
    var preview by remember { mutableStateOf<SharePreview?>(null) }
    var method by rememberSaveable { mutableStateOf(Method.EQUAL) }
    val values = remember { mutableStateMapOf<String, String>() }
    var mine by rememberSaveable { mutableStateOf("") }
    // Who paid some of a bill (or received some of an income for you), and what you paid of a bill.
    val paid = remember { mutableStateMapOf<String, String>() }
    var selfPaid by rememberSaveable { mutableStateOf("") }
    var othersPaid by rememberSaveable { mutableStateOf(false) }
    var previewNote by remember { mutableStateOf<String?>(null) }
    var saving by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<String?>(null) }
    // Several accounts on one side (2026-12-15): chosen with Select in the picker; the keypad types into one share
    // ([typingRow]); a row's sheet ([tuningRow]) sets its posting day or removes it; [adding] picks one more.
    val several = remember { mutableStateListOf<AccountShare>() }
    var severalSide by remember { mutableStateOf<Picking?>(null) }
    var typingRow by remember { mutableStateOf<Int?>(null) }
    var tuningRow by remember { mutableStateOf<Int?>(null) }
    var adding by remember { mutableStateOf(false) }
    val haptics = LocalHapticFeedback.current
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    // Recording asks no category (2026-12-15, the owner's choice): it is given later, on Envelopes. Editing an entry
    // and a recurring rule still name one.
    val asksCategory = editId != null || rule != null

    // A choice stays only while the kind still offers it.
    fun keep(choice: String?, spec: SideSpec) =
        choice?.takeIf { id -> offered(spec, groups).any { g -> g.options.any { it.id == id } } }

    val personMove = rule == null && withPerson(kind, from, to, groups)
    val outsidePeople = personMove && outside
    val crossing = crossingCategoryGroup(kind, from, to, groups, outsidePeople)
    val bareTo = kind == Kind.EXPENSE && noCategory(kind, from, groups)
    val bareFrom = kind == Kind.INCOME && noCategory(kind, to, groups)
    // Sharing a bill is for a new entry; a shared bill is edited on the web.
    val peopleGroup = if (editId == null && rule == null) groups.firstOrNull { it.title == "People" } else null
    val manyAccounts = several.size > 1 && severalSide != null
    val canSplit = kind == Kind.EXPENSE && !bareTo && asksCategory
    val canShare = peopleGroup != null && !manyAccounts && ((kind == Kind.EXPENSE && !bareTo) || (kind == Kind.INCOME && !bareFrom))
    val shown = when {
        mode == "lines" && canSplit -> "lines"
        mode == "people" && canShare -> "people"
        else -> "one"
    }
    val draftShare = shareDraft(kind, amount, from, to, people, method, values.toMap(), mine, paid.toMap(), if (othersPaid) selfPaid else "")
    val canName = rule == null && shown == "one" && kind != Kind.TRANSFER
    val postingAccount = if (kind == Kind.INCOME) to else from
    val canSelect = editId == null && rule == null && shown == "one"

    // The account sides (not the category) take several accounts.
    fun accountSide(which: Picking) = when (kind) {
        Kind.EXPENSE -> which == Picking.FROM
        Kind.INCOME -> which == Picking.TO
        Kind.TRANSFER -> which != Picking.CATEGORY
    }

    fun clearSeveral() {
        several.clear()
        severalSide = null
        typingRow = null
        tuningRow = null
        adding = false
    }

    // The accounts ticked in the picker become the side's rows; the keypad moves to the first one's share.
    fun chooseSeveral(ids: List<String>, which: Picking) {
        picking = null
        if (ids.any { app.finode.entry.groupOf(it, groups) == "People" }) {
            problem = "A person goes alone on their side."
            return
        }
        several.clear()
        several.addAll(ids.map { AccountShare(it) })
        severalSide = which
        typingRow = 0
        postsOn = null
        if (which == Picking.FROM) from = ids.first() else to = ids.first()
    }

    // A row taken away; one left folds back into the plain tile, keeping its posting day.
    fun removeShare(index: Int) {
        if (index !in several.indices) return
        several.removeAt(index)
        typingRow = null
        tuningRow = null
        if (several.size <= 1) {
            val left = several.firstOrNull()
            if (severalSide == Picking.FROM) from = left?.account else to = left?.account
            postsOn = left?.postsOn
            clearSeveral()
        } else if (severalSide == Picking.FROM) {
            from = several.first().account
        } else {
            to = several.first().account
        }
    }

    // The chips under the payee: names while typing, people after an "@" (an edit offers people only).
    LaunchedEffect(payee, person, picked) {
        suggestions = PayeeSuggestions()
        val typed = payee.trim()
        if (typed.isEmpty() || person != null || picked || rule != null) return@LaunchedEffect
        delay(250)
        suggestions = try {
            api.payeeSuggestions(typed, editId != null)
        } catch (e: ApiError) {
            PayeeSuggestions()
        }
    }

    // What sharing the bill or income would do, as the server works it out, once there is enough to ask about.
    LaunchedEffect(shown, draftShare) {
        preview = null
        previewNote = null
        val ready = draftShare as? ShareDraft.Ready
        if (shown != "people" || ready == null) return@LaunchedEffect
        delay(400)
        try {
            preview = api.sharePreview(SharePreviewAsk(amount, date, payee.trim(), ready.share))
        } catch (e: ApiError) {
            previewNote = e.message
        }
    }

    fun save() {
        if (shown == "people") {
            when (val d = draftShare) {
                is ShareDraft.Missing -> problem = d.what
                is ShareDraft.Ready -> {
                    problem = null
                    saving = true
                    scope.launch {
                        val shared = EntryForm(
                            kind = kind.key,
                            date = date,
                            payee = payee.trim().ifEmpty { null },
                            comment = note.trim().ifEmpty { null },
                            tags = tagsOf(tags),
                            relatedId = related?.id,
                            total = amount,
                            share = d.share,
                        )
                        try {
                            api.saveEntry(shared)
                            onSaved("Saved")
                        } catch (e: ApiError) {
                            if (e.offline && keepOffline(api, context, shared, payee, kind, amount)) onSaved(SAVED_OFFLINE)
                            else {
                                haptics.performHapticFeedback(HapticFeedbackType.Reject)
                                problem = e.message
                            }
                        } finally {
                            saving = false
                        }
                    }
                }
            }
            return
        }
        val side = severalSide
        val ready = when {
            manyAccounts && side != null -> {
                // The other side: the other account of a transfer, else the category (none on the Add page: it waits).
                val other = if (side == Picking.FROM) to else from
                severalDraft(
                    amount,
                    if (side == Picking.FROM) "credit" else "debit",
                    several.toList(),
                    if (kind == Kind.TRANSFER || asksCategory) other else null,
                ) { optionOf(it, groups)?.label ?: "an account" }
            }
            shown == "lines" -> splitDraft(amount, from, lines)
            // On the Add page the category side is not drawn, so nothing it may still hold is sent.
            else -> draft(
                kind,
                amount,
                if (kind == Kind.INCOME && !asksCategory) null else from,
                if (kind == Kind.EXPENSE && !asksCategory) null else to,
                if (asksCategory || outsidePeople) category else null,
                groups,
                outsidePeople,
                askCrossing = asksCategory,
            )
        }
        when (val d = ready) {
            is Draft.Missing -> problem = d.what
            is Draft.Ready -> {
                problem = null
                saving = true
                scope.launch {
                    var built: EntryForm? = null
                    try {
                        val entry = EntryForm(
                            kind = kind.key,
                            date = date,
                            payee = payee.trim().ifEmpty { null },
                            comment = note.trim().ifEmpty { null },
                            rows = withPostingDay(d.rows, postingAccount, postsOn, date),
                            tags = tagsOf(tags),
                            relatedId = related?.id,
                            payeeContact = if (canName) person?.id else null,
                            outside = outsidePeople,
                        )
                        built = entry
                        val repeating = repeat.frequency
                        val times = every.toIntOrNull()
                        when {
                            rule != null && (times == null || times !in 1..366) -> {
                                problem = "Say how often: every 1 to 366"
                                return@launch
                            }
                            rule != null -> {
                                val ruleForm = RecurringForm(
                                    payee = payee.trim(),
                                    comment = note.trim(),
                                    tags = entry.tags,
                                    rows = d.rows,
                                    frequency = frequency,
                                    every = times ?: 1,
                                    startDate = date,
                                    endDate = endDate,
                                )
                                if (rule.id != null) api.updateRecurring(rule.id, ruleForm) else api.saveRecurring(ruleForm)
                            }
                            editId != null -> api.updateEntry(editId, entry)
                            repeating != null -> api.saveRecurring(
                                RecurringForm(
                                    payee = payee.trim(),
                                    comment = note.trim(),
                                    tags = entry.tags,
                                    rows = d.rows,
                                    frequency = repeating,
                                    startDate = date,
                                ),
                            )
                            else -> api.saveEntry(entry)
                        }
                        onSaved("Saved")
                    } catch (e: ApiError) {
                        // Offline, a new entry waits on the phone and is sent when the network returns; a change,
                        // a recurring rule or a repeat needs the server there and then.
                        val waiting = built?.takeIf { e.offline && editId == null && rule == null && repeat.frequency == null }
                        problem = when {
                            waiting != null && keepOffline(api, context, waiting, payee, kind, amount) -> {
                                onSaved(SAVED_OFFLINE)
                                null
                            }
                            e.offline && editId == null && rule == null -> "Repeating needs a connection. Save it once you're back online, or turn Repeat off."
                            else -> e.message
                        }
                        if (problem != null) haptics.performHapticFeedback(HapticFeedbackType.Reject)
                    } finally {
                        saving = false
                    }
                }
            }
        }
    }

    fun setKind(k: Kind) {
        if (k != kind) haptics.performHapticFeedback(HapticFeedbackType.SegmentTick)
        kind = k
        mode = "one"
        clearSeveral()
        from = keep(from, fromSide(k))
        to = keep(to, toSide(k))
        category = null
    }

    LaunchedEffect(picking, choosing) { if (picking != null || choosing != null) typing = false }

    // The card that stands in for a side holding several accounts.
    fun severalCard(title: String, paint: KindPaint): @Composable () -> Unit = {
        val amounts = shareAmounts(amount, several.toList())
        SeveralCard(
            title = title,
            rows = several.mapIndexed { index, share ->
                SeveralRow(
                    option = optionOf(share.account, groups),
                    amount = amounts[index],
                    rest = index == several.lastIndex,
                    active = typingRow == index,
                    posts = share.postsOn?.let { dateChip(it, books.today) },
                )
            },
            paint = paint,
            books = books,
            onShare = { typingRow = it },
            onRow = { tuningRow = it },
            onAnother = {
                adding = true
                picking = severalSide
            },
        )
    }

    // The whole form, as a column: the page itself for the recurring form, and the More sheet on the bold page.
    val formFields: @Composable (KindPaint?) -> Unit = { paint ->
        val t = LocalTokens.current
        if (paint == null) {
            when {
                rule != null -> PageTitle(if (rule.id == null) "New recurring" else "Edit recurring", onBack = onBack)
                editId != null -> PageTitle("Edit entry", onBack = onBack)
                onBack != null -> PageTitle("New entry", onBack = onBack)
                else -> PageTitleInline("New entry")
            }
        }
        rule?.view?.let { v ->
            val where = when (v.status) {
                "paused" -> "Paused"
                "ended" -> "Ended"
                "error" -> v.lastError ?: "Could not record the last one"
                "active" -> v.nextDate?.let { "Next on " + dateChip(it, books.today) }
                else -> null
            }
            where?.let { Text(listOfNotNull(v.schedule, it).joinToString(" · "), color = if (v.status == "error") t.danger else t.muted, fontSize = 14.sp) }
        }
        if (paint == null) {
        KindToggle(Kind.entries.map { it.key to it.label }, kind.key) { key -> setKind(Kind.entries.first { it.key == key }) }
        TextField(
            value = amount,
            onValueChange = { amount = cleanAmount(it, 2) },
            placeholder = { Text("0", fontFamily = FigureFont, fontSize = 48.sp, color = t.faint, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth()) },
            prefix = { books.currency?.let { if (it == "INR") Text("₹", fontFamily = FigureFont, fontSize = 28.sp, color = t.muted) } },
            singleLine = true,
            textStyle = androidx.compose.ui.text.TextStyle(fontFamily = FigureFont, fontSize = 48.sp, textAlign = TextAlign.Center),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
            colors = TextFieldDefaults.colors(
                focusedContainerColor = Color.Transparent,
                unfocusedContainerColor = Color.Transparent,
                focusedIndicatorColor = Color.Transparent,
                unfocusedIndicatorColor = Color.Transparent,
            ),
            modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp),
        )
        }
        val fromSpec = fromSide(kind)
        val toSpec = toSide(kind)
        // The category of an expense or an income is optional (2026-12-13): left out, it waits on Envelopes.
        // On the Add page the category is not asked (2026-12-15); several accounts on a side are set on the page.
        val fromHere = !bareFrom && !(kind == Kind.INCOME && !asksCategory) && !(manyAccounts && severalSide == Picking.FROM)
        val toHere = !bareTo && shown != "lines" && !(kind == Kind.EXPENSE && !asksCategory) && !(manyAccounts && severalSide == Picking.TO)
        if (fromHere) ChoiceField(fromSpec.title, optionOf(from, groups)?.label, empty = if (kind == Kind.INCOME) "Optional" else "Choose") { picking = Picking.FROM }
        if (canSplit || canShare) {
            val modes = listOf("one" to "One") +
                (if (canSplit) listOf("lines" to "Split") else emptyList()) +
                (if (canShare) listOf("people" to "Share") else emptyList())
            KindToggle(modes, shown) { mode = it }
        }
        if (toHere) ChoiceField(toSpec.title, optionOf(to, groups)?.label, empty = if (kind == Kind.EXPENSE) "Optional" else "Choose") { picking = Picking.TO }
        if (shown == "lines") {
            lines.forEachIndexed { i, line ->
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.weight(1f)) {
                        PickField("${if (kind == Kind.INCOME) "Category" else "Envelope"} ${i + 1}", offered(toSpec, groups), line.category, books) { lines[i] = line.copy(category = it) }
                    }
                    FilledField(
                        value = line.amount,
                        onValueChange = { lines[i] = line.copy(amount = cleanAmount(it, 2)) },
                        label = { Text("Amount") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                        modifier = Modifier.width(130.dp),
                    )
                    if (lines.size > 2) {
                        IconButton(onClick = { lines.removeAt(i) }) { FinIcon("close", size = 20.dp, tint = t.muted, label = "Remove line") }
                    }
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = { lines.add(SplitLine()) }) { Text("Add a line") }
                Spacer(Modifier.weight(1f))
                val left = leftToAllocate(amount, lines)
                Text(
                    if (left == "0") "All allocated" else "Left " + formatMoney(left, books.grouping),
                    color = if (left.startsWith("-")) t.danger else t.muted,
                    fontSize = 13.sp,
                )
            }
        }
        if (shown == "people" && peopleGroup != null) {
            PeopleField(peopleGroup.options, people, books) { people = it }
            if (kind == Kind.EXPENSE) {
                KindToggle(Method.entries.map { it.key to it.label }, method.key) { key -> method = Method.entries.first { it.key == key } }
            }
            val asking = if (kind == Kind.INCOME) "Their part" else if (method == Method.EQUAL) null else method.hint
            if (asking != null) {
                val names = peopleGroup.options.associate { it.id to it.label }
                val label = when {
                    kind == Kind.INCOME -> "Amount"
                    method == Method.PERCENTAGE -> "Percent"
                    method == Method.SHARES -> "Shares"
                    else -> "Amount"
                }
                if (kind == Kind.EXPENSE) {
                    ShareValueField("You", mine, label) { mine = it }
                }
                people.forEach { id -> ShareValueField(names[id] ?: "", values[id] ?: "", label) { values[id] = it } }
                Text(if (kind == Kind.INCOME) "Each person's part of the income" else asking, color = t.muted, fontSize = 13.sp)
            }
            if (people.isNotEmpty()) {
                val names = peopleGroup.options.associate { it.id to it.label }
                val title = if (kind == Kind.INCOME) "Someone else received some of it for you" else "Someone else paid some of it"
                Row(Modifier.fillMaxWidth().clickable { othersPaid = !othersPaid }.padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(checked = othersPaid, onCheckedChange = null)
                    Spacer(Modifier.width(12.dp))
                    Text(title, color = t.text, fontSize = 15.sp)
                }
                if (othersPaid) {
                    if (kind == Kind.EXPENSE) ShareValueField("You paid", selfPaid, "Amount") { selfPaid = it }
                    people.forEach { id ->
                        ShareValueField((names[id] ?: "") + if (kind == Kind.INCOME) " received" else " paid", paid[id] ?: "", "Amount") { paid[id] = it }
                    }
                    if (kind == Kind.EXPENSE) Text("Leave yours blank: whatever the others did not pay.", color = t.muted, fontSize = 13.sp)
                }
            }
            val p = preview
            val expense = p?.expense
            val income = p?.income
            when {
                expense != null -> Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    expense.shares.forEach { s -> PreviewLine(if (s.isSelf) "Your share" else s.name, s.shareAmount, s.isSelf, books) }
                    Text("After this", color = t.muted, fontSize = 12.sp, modifier = Modifier.padding(top = 6.dp))
                    PreviewLine("Your share (what your budget sees)", expense.userShare, true, books)
                    expense.owed.forEach { o ->
                        PreviewLine(o.name + if (o.direction == "receivable") " owes you" else " is owed by you", o.amount, false, books)
                    }
                    val unfunded = expense.unfunded.trimEnd('0').trimEnd('.')
                    if (unfunded != "" && unfunded != "0" && unfunded != "-0") {
                        Text(
                            if (unfunded.startsWith("-")) {
                                "The payments are " + formatMoney(unfunded.removePrefix("-"), books.grouping) + " more than the bill."
                            } else {
                                formatMoney(unfunded, books.grouping) + " of the bill has no payer yet. Say who paid the rest."
                            },
                            color = t.danger,
                            fontSize = 13.sp,
                        )
                    }
                }
                income != null -> Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    PreviewLine("Your income", income.yourIncome, true, books)
                    income.theirs.forEach { part -> PreviewLine(part.name + " (you hold it for them)", part.amount, false, books) }
                    income.receivedBy.forEach { part -> PreviewLine(part.name + " owes you", part.amount, false, books) }
                }
                previewNote != null -> Text(previewNote ?: "", color = t.muted, fontSize = 13.sp)
                draftShare is ShareDraft.Missing && people.isNotEmpty() -> Text(draftShare.what, color = t.muted, fontSize = 13.sp)
                else -> Text(
                    if (kind == Kind.INCOME) "Share an income you received with the people you choose." else "Share the bill with the people you choose.",
                    color = t.muted,
                    fontSize = 13.sp,
                )
            }
        }
        if ((bareTo || bareFrom) && asksCategory) {
            Text("Stays outside the budget, so it takes no category.", color = t.muted, fontSize = 13.sp)
        }
        if (personMove) {
            KindToggle(listOf("inside" to "Inside the budget", "outside" to "Outside the budget"), if (outside) "outside" else "inside") {
                outside = it == "outside"
                category = null
            }
            Text(
                if (outside) {
                    "A large loan kept apart: it does not count in Ready to assign. Money from or into Cash or Credit says what it was for."
                } else {
                    "Counts in the budget, like any of your accounts."
                },
                color = t.muted,
                fontSize = 13.sp,
            )
        }
        if (crossing != null && (asksCategory || outsidePeople)) {
            ChoiceField(
                if (crossing == "Expenses") "Spent on (leaves the budget)" else "Earned as (comes into the budget)",
                optionOf(category, groups)?.label,
            ) { picking = Picking.CATEGORY }
        }
        ChoiceField(if (rule != null) "Starts" else "Date", dateChip(date, books.today)) { choosing = "date" }
        if (rule == null && shown != "people" && postingAccount != null && !manyAccounts) {
            val posts = postsOn
            if (posts == null || posts == date) {
                TextButton(onClick = { choosing = "posts" }) { Text("The account posts it on another day") }
            } else {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.weight(1f)) {
                        ChoiceField("${optionOf(postingAccount, groups)?.label ?: "The account"} posts it on", dateChip(posts, books.today)) { choosing = "posts" }
                    }
                    IconButton(onClick = { postsOn = null }) { FinIcon("close", size = 20.dp, tint = t.muted, label = "Same day as the entry") }
                }
            }
        }
        FilledField(
            value = payee,
            onValueChange = {
                payee = it
                picked = false
            },
            label = { Text("Payee") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth().onFocusChanged { if (it.isFocused) typing = false },
        )
        val chosenPerson = person
        if (chosenPerson != null && canName) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Saved in ${chosenPerson.name}'s activity. Nothing is owed.", color = t.muted, fontSize = 13.sp, modifier = Modifier.weight(1f))
                IconButton(onClick = { person = null }) { FinIcon("close", size = 20.dp, tint = t.muted, label = "Take the person off") }
            }
        }
        val chipNames = suggestions.names
        val chipPeople = if (canName) suggestions.people else emptyList()
        if (chipNames.isNotEmpty() || chipPeople.isNotEmpty()) {
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                chipNames.forEach { name ->
                    SuggestionChip(onClick = {
                        picked = true
                        payee = name
                    }, label = { Text(name) })
                }
                chipPeople.forEach { p ->
                    SuggestionChip(onClick = {
                        picked = true
                        payee = p.name
                        person = p
                    }, label = { Text("@" + p.name) })
                }
            }
        }
        FilledField(
            value = note,
            onValueChange = { note = it },
            label = { Text("Note") },
            modifier = Modifier.fillMaxWidth().onFocusChanged { if (it.isFocused) typing = false },
        )
        FilledField(
            value = tags,
            onValueChange = { tags = it },
            label = { Text("Tags, parted by commas") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth().onFocusChanged { if (it.isFocused) typing = false },
        )
        related?.let { r ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Related to", color = t.muted, fontSize = 12.sp)
                    Text(r.title + " · " + dateChip(r.date, books.today), color = t.text, fontSize = 15.sp)
                }
                IconButton(onClick = { related = null }) { FinIcon("close", size = 20.dp, tint = t.muted, label = "Not related") }
            }
        }
        if (rule != null) {
            val times = every.toIntOrNull() ?: 1
            Text("Repeats", color = t.muted, fontSize = 12.sp, modifier = Modifier.padding(top = 4.dp))
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                rule.view.frequencies.forEach { f ->
                    FilterChip(
                        selected = frequency == f.value,
                        onClick = { frequency = f.value },
                        label = { Text(if (times > 1) "Every $times ${f.name}s" else "Every ${f.name}") },
                    )
                }
            }
            FilledField(
                value = every,
                onValueChange = { every = it.filter(Char::isDigit).take(3) },
                label = { Text("Every how many") },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                modifier = Modifier.fillMaxWidth(),
            )
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.weight(1f)) { ChoiceField("Ends", endDate?.let { dateChip(it, books.today) } ?: "Never") { choosing = "end" } }
                if (endDate != null) IconButton(onClick = { endDate = null }) { FinIcon("close", size = 20.dp, tint = t.muted, label = "Never ends") }
            }
        }
        // A new entry can repeat: it is saved as a recurring rule from its day, which records this one too.
        if (editId == null && rule == null && shown != "people") {
            Text("Repeat", color = t.muted, fontSize = 12.sp, modifier = Modifier.padding(top = 4.dp))
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Repeat.entries.forEach { r ->
                    FilterChip(selected = repeat == r, onClick = { repeat = r }, label = { Text(r.label) })
                }
            }
        }
        if (paint == null) {
            problem?.let { Text(it, color = t.danger) }
            Button(
                enabled = !saving,
                modifier = Modifier.fillMaxWidth().padding(top = 8.dp, end = 96.dp).height(56.dp),
                onClick = { save() },
            ) { Text(if (saving) "Saving…" else if (editId != null) "Save changes" else "Save", fontSize = 16.sp) }
        }
        Spacer(Modifier.height(16.dp))
    }

    // An entry's page takes its kind's colour (2026-12-13); the recurring form keeps the plain look.
    KindPage(if (rule == null) kind else null) { paint ->
        if (paint == null) {
            Column(
                modifier.fillMaxSize().imePadding().verticalScroll(rememberScrollState()).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) { formFields(null) }
        } else {
            BoldEntryPage(
                paint = paint,
                kind = kind,
                amount = amount,
                payee = payee,
                dateLabel = if (date == books.today) "Today" else dateChip(date, books.today),
                books = books,
                modifier = modifier,
                from = optionOf(from, groups),
                to = optionOf(to, groups),
                fromGroup = app.finode.entry.groupOf(from, groups),
                toGroup = app.finode.entry.groupOf(to, groups),
                categorySide = when {
                    shown != "one" || !asksCategory -> null
                    kind == Kind.EXPENSE && !bareTo -> "to"
                    kind == Kind.INCOME && !bareFrom -> "from"
                    else -> null
                },
                splitLabel = when (shown) {
                    "lines" -> "Split across envelopes"
                    "people" -> "Shared with people"
                    else -> null
                },
                crossing = crossing?.takeIf { asksCategory || outsidePeople }?.let { if (it == "Expenses") "Spent on (leaves the budget)" else "Earned as (comes into the budget)" },
                crossingCategory = optionOf(category, groups),
                canSplit = canSplit || canShare,
                noteSet = note.isNotEmpty(),
                tagRow = { TagRow(api, tagsOf(tags), { tags = it.joinToString(", ") }, payee, paint) },
                moreSet = repeat != Repeat.NEVER || postsOn != null || related != null || outside,
                problem = problem,
                saving = saving,
                saveLabel = if (editId != null) "Save changes" else "Save ${kind.key}",
                onClose = { onBack?.invoke() },
                onKind = { setKind(it) },
                onDate = { choosing = "date" },
                onAmount = { amount = it },
                onPick = { which ->
                    picking = when (which) {
                        "from" -> Picking.FROM
                        "to" -> Picking.TO
                        else -> Picking.CATEGORY
                    }
                },
                onSwap = {
                    val was = from
                    from = to
                    to = was
                    category = null
                },
                onSplit = {
                    if (shown == "one") mode = if (canSplit) "lines" else "people"
                    panel = "more"
                },
                onPanel = { panel = it },
                onSave = { save() },
                fromCard = if (manyAccounts && severalSide == Picking.FROM) severalCard(fromSide(kind).title, paint) else null,
                toCard = if (manyAccounts && severalSide == Picking.TO) severalCard(toSide(kind).title, paint) else null,
                keypadAmount = typingRow?.takeIf { manyAccounts && it < several.lastIndex }?.let { several[it].amount } ?: amount,
                onKeypad = { typed ->
                    val row = typingRow?.takeIf { manyAccounts && it < several.lastIndex }
                    if (row != null) several[row] = several[row].copy(amount = typed) else amount = typed
                },
                onAmountTap = { typingRow = null },
            )
            when (panel) {
                "payee", "note", "tags" -> ModalBottomSheet(onDismissRequest = { panel = null }, containerColor = paint.page) {
                    Column(Modifier.padding(horizontal = 16.dp).padding(bottom = 24.dp).imePadding(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        when (panel) {
                            "payee" -> {
                                FilledField(value = payee, onValueChange = {
                                    payee = it
                                    picked = false
                                }, label = { Text("Payee or merchant") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                                val chipPeople = if (canName) suggestions.people else emptyList()
                                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    suggestions.names.forEach { name ->
                                        SuggestionChip(onClick = {
                                            picked = true
                                            payee = name
                                            panel = null
                                        }, label = { Text(name) })
                                    }
                                    chipPeople.forEach { p ->
                                        SuggestionChip(onClick = {
                                            picked = true
                                            payee = p.name
                                            person = p
                                            panel = null
                                        }, label = { Text("@" + p.name) })
                                    }
                                }
                            }
                            "note" -> FilledField(value = note, onValueChange = { note = it }, label = { Text("Note") }, modifier = Modifier.fillMaxWidth())
                            else -> FilledField(value = tags, onValueChange = { tags = it }, label = { Text("Tags, parted by commas") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                        }
                        Button(onClick = { panel = null }, modifier = Modifier.fillMaxWidth().height(52.dp)) { Text("Done") }
                    }
                }
                "more" -> ModalBottomSheet(onDismissRequest = { panel = null }, containerColor = paint.page) {
                    Column(
                        Modifier.imePadding().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        formFields(paint)
                        Button(onClick = { panel = null }, modifier = Modifier.fillMaxWidth().height(52.dp)) { Text("Done") }
                        Spacer(Modifier.height(16.dp))
                    }
                }
                else -> {}
            }
        }
    }

    picking?.let { which ->
        val shown: List<PickGroup> = when (which) {
            Picking.FROM -> offered(fromSide(kind), groups)
            Picking.TO -> offered(toSide(kind), groups)
            Picking.CATEGORY -> groups.filter { it.title == crossing }
        }
        // Select (2026-12-15, the owner's choice, as on iOS): ticks several accounts for one side. A casual user never
        // meets it; touching and holding an account starts it too.
        val selectable = canSelect && accountSide(which) && !adding && (severalSide == null || severalSide == which)
        var ticked by remember(which) { mutableStateOf<List<String>?>(null) }
        fun pick(id: String) {
            if (adding) {
                if (several.none { it.account == id }) several.add(AccountShare(id))
                adding = false
                picking = null
                return
            }
            when (which) {
                Picking.FROM -> from = id
                Picking.TO -> to = id
                Picking.CATEGORY -> category = id
            }
            if (which != Picking.CATEGORY) category = null
            picking = null
        }
        fun done() {
            val order = shown.flatMap { g -> g.options.map { it.id } }.filter { it in ticked.orEmpty() }.distinct()
            when {
                order.size == 1 -> pick(order.first())
                order.size > 1 -> chooseSeveral(order, which)
                else -> ticked = null
            }
        }
        ModalBottomSheet(onDismissRequest = {
            picking = null
            adding = false
        }) {
            LazyColumn(Modifier.padding(horizontal = 16.dp).padding(bottom = 24.dp)) {
                if (selectable) {
                    item(key = "select") {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            val chosen = ticked
                            Text(
                                if (chosen == null) {
                                    if (which == Picking.FROM) fromSide(kind).title else toSide(kind).title
                                } else {
                                    "${chosen.size} selected"
                                },
                                color = t.text,
                                fontSize = 18.sp,
                                fontWeight = FontWeight.SemiBold,
                                modifier = Modifier.weight(1f),
                            )
                            if (chosen == null) {
                                TextButton(onClick = { ticked = emptyList() }) { Text("Select") }
                            } else {
                                Button(onClick = { done() }) { Text("Done") }
                            }
                        }
                    }
                }
                shown.forEach { group ->
                    item(key = "g-${group.title}") {
                        // The server's group stays "Expenses"; people see their envelopes.
                        Text(if (group.title == SPENDING) "Envelopes" else group.title, color = t.muted, fontSize = 13.sp, modifier = Modifier.padding(top = 12.dp, bottom = 4.dp))
                    }
                    items(group.options, key = { "${group.title}-${it.id}" }) { option ->
                        val chosen = ticked
                        val on = chosen != null && option.id in chosen
                        Row(
                            Modifier
                                .fillMaxWidth()
                                .pickRow(
                                    onClick = {
                                        if (chosen != null) {
                                            ticked = if (on) chosen - option.id else chosen + option.id
                                        } else {
                                            pick(option.id)
                                        }
                                    },
                                    onLongClick = if (selectable && chosen == null) {
                                        {
                                            haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                                            ticked = listOf(option.id)
                                        }
                                    } else {
                                        null
                                    },
                                )
                                .padding(vertical = if (chosen != null) 2.dp else 14.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            if (chosen != null) {
                                Checkbox(checked = on, onCheckedChange = { ticked = if (on) chosen - option.id else chosen + option.id })
                            }
                            Text(option.label, color = t.text, modifier = Modifier.weight(1f))
                            option.balance?.let {
                                Text(formatMoney(it, books.grouping), color = t.muted, fontFamily = FigureFont, fontSize = 14.sp)
                            }
                        }
                        HorizontalDivider(color = t.border)
                    }
                }
                val titles = shown.map { it.title }.toSet() + when (which) {
                    Picking.FROM -> fromSide(kind).groups
                    Picking.TO -> toSide(kind).groups
                    Picking.CATEGORY -> listOfNotNull(crossing)
                }
                if (ticked == null) {
                    item(key = "new") {
                        Row(Modifier.padding(top = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            if (titles.any { it in BUDGET_GROUPS || it in OUTSIDE_GROUPS }) {
                                TextButton(onClick = {
                                    picking = null
                                    making = "account"
                                }) { Text("+ New account") }
                            }
                            if (SPENDING in titles || EARNING in titles) {
                                TextButton(onClick = {
                                    picking = null
                                    making = if (SPENDING in titles) "expense" else "income"
                                }) { Text(if (SPENDING in titles) "+ New envelope" else "+ New category") }
                            }
                        }
                    }
                }
            }
        }
    }

    // A row of several accounts: the day it posts, and Remove (one left folds back into the plain tile).
    tuningRow?.takeIf { it in several.indices }?.let { index ->
        val share = several[index]
        ModalBottomSheet(onDismissRequest = { tuningRow = null }) {
            Column(Modifier.padding(horizontal = 16.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(optionOf(share.account, groups)?.label ?: "Account", color = t.text, fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
                val day = share.postsOn
                if (day == null) {
                    TextButton(onClick = { choosing = "row" }) { Text("Posts on another day") }
                } else {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.weight(1f)) { ChoiceField("Posts on", dateChip(day, books.today)) { choosing = "row" } }
                        IconButton(onClick = { several[index] = share.copy(postsOn = null) }) {
                            FinIcon("close", size = 20.dp, tint = t.muted, label = "Same day as the entry")
                        }
                    }
                }
                TextButton(onClick = { removeShare(index) }) { Text("Remove", color = t.danger) }
                Button(onClick = { tuningRow = null }, modifier = Modifier.fillMaxWidth().height(52.dp)) { Text("Done") }
            }
        }
    }

    choosing?.let { which ->
        val initial = when (which) {
            "posts" -> postsOn ?: date
            "row" -> tuningRow?.let { several.getOrNull(it)?.postsOn } ?: date
            "end" -> endDate ?: date
            else -> date
        }
        val state = rememberDatePickerState(initialSelectedDateMillis = LocalDate.parse(initial).toEpochDay() * DAY_MS)
        DatePickerDialog(
            onDismissRequest = { choosing = null },
            confirmButton = {
                TextButton(onClick = {
                    state.selectedDateMillis?.let {
                        val day = LocalDate.ofEpochDay(it / DAY_MS).toString()
                        when (which) {
                            "posts" -> postsOn = day
                            "row" -> tuningRow?.takeIf { it in several.indices }?.let { several[it] = several[it].copy(postsOn = if (day == date) null else day) }
                            "end" -> endDate = day
                            else -> date = day
                        }
                    }
                    choosing = null
                }) { Text("OK") }
            },
            dismissButton = { TextButton(onClick = { choosing = null }) { Text("Cancel") } },
        ) { DatePicker(state = state) }
    }

    // A new account or category from a picker: once saved, the pickers are loaded again with it in them.
    when (val what = making) {
        null -> Unit
        "account" -> NewAccountSheet(api, { making = null }) {
            making = null
            reload()
        }
        else -> NewCategorySheet(api, what, { making = null }) {
            making = null
            reload()
        }
    }
}

private const val DAY_MS = 86_400_000L

/** A picker row: a tap, and a touch and hold when it starts Select. */
@OptIn(ExperimentalFoundationApi::class)
private fun Modifier.pickRow(onClick: () -> Unit, onLongClick: (() -> Unit)?): Modifier =
    combinedClickable(onClick = onClick, onLongClick = onLongClick)

/** One person's share (or part) as typed: their name, and the figure at the right. */
@Composable
private fun ShareValueField(name: String, value: String, label: String, onChange: (String) -> Unit) {
    val t = LocalTokens.current
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(name, color = t.text, fontSize = 16.sp, modifier = Modifier.weight(1f))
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
        Text(label, color = if (strong) t.text else t.muted, fontSize = 14.sp, modifier = Modifier.weight(1f))
        Text(formatMoney(amount, books.grouping), fontFamily = FigureFont, fontSize = 14.sp, color = t.text)
    }
}

/** Who shares a bill: the person's own list, each ticked on or off. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun PeopleField(options: List<PickOption>, chosen: List<String>, books: Books, onChange: (List<String>) -> Unit) {
    val t = LocalTokens.current
    var open by remember { mutableStateOf(false) }
    val names = options.filter { it.id in chosen }.joinToString(", ") { it.label }
    ChoiceField("Shared with", names.ifEmpty { null }) { open = true }
    if (!open) return
    ModalBottomSheet(onDismissRequest = { open = false }) {
        LazyColumn(Modifier.padding(horizontal = 16.dp).padding(bottom = 24.dp)) {
            items(options, key = { it.id }) { option ->
                val on = option.id in chosen
                Row(
                    Modifier
                        .fillMaxWidth()
                        .clickable { onChange(if (on) chosen - option.id else chosen + option.id) }
                        .padding(vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Checkbox(checked = on, onCheckedChange = null)
                    Spacer(Modifier.width(12.dp))
                    Text(option.label, color = t.text, modifier = Modifier.weight(1f))
                }
                HorizontalDivider(color = t.border)
            }
            item {
                Button(onClick = { open = false }, modifier = Modifier.fillMaxWidth().padding(top = 16.dp).height(52.dp)) { Text("Done") }
            }
        }
    }
}

/** A labelled field that opens a sheet, drawn as a Material filled field. */
@Composable
internal fun ChoiceField(label: String, value: String?, empty: String = "Choose", onClick: () -> Unit) {
    val t = LocalTokens.current
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(topStart = 12.dp, topEnd = 12.dp))
            .background(t.container)
            .drawBehind { drawLine(t.muted, Offset(0f, size.height), Offset(size.width, size.height), 1.dp.toPx()) }
            .clickable(onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 10.dp),
    ) {
        Text(label, color = t.muted, fontSize = 12.sp)
        Text(value ?: empty, color = if (value == null) t.faint else t.text, fontSize = 16.sp)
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
) {
    val t = LocalTokens.current
    TextField(
        value = value,
        onValueChange = onValueChange,
        label = label,
        singleLine = singleLine,
        keyboardOptions = keyboardOptions,
        colors = TextFieldDefaults.colors(focusedContainerColor = t.container, unfocusedContainerColor = t.container),
        modifier = modifier,
    )
}

@Composable
private fun PageTitleInline(title: String) {
    Text(title, style = MaterialTheme.typography.headlineLarge, color = LocalTokens.current.text, modifier = Modifier.padding(top = 24.dp, bottom = 4.dp))
}
