package app.finode.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.ui.draw.clip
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.EntryForm
import app.finode.api.EntryFormView
import app.finode.api.PickGroup
import app.finode.entry.Draft
import app.finode.entry.Kind
import app.finode.entry.SideSpec
import app.finode.entry.crossingCategoryGroup
import app.finode.entry.draft
import app.finode.entry.fromSide
import app.finode.entry.noCategory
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
import app.finode.api.ExpensePreview
import app.finode.api.ExpenseShare
import app.finode.api.PickOption
import app.finode.api.SharePerson
import app.finode.api.SharePreviewAsk
import app.finode.entry.SplitLine
import app.finode.entry.leftToAllocate
import app.finode.entry.splitDraft
import app.finode.entry.EditStart
import app.finode.entry.editStart
import kotlinx.coroutines.delay
import java.time.LocalDate

private enum class Picking { FROM, TO, CATEGORY }

/** The Add screen: a kind, an amount, where it came from and went, a day, a payee and a note; one Save. */
@Composable
fun AddScreen(api: Api, books: Books, modifier: Modifier, editId: String? = null, onBack: (() -> Unit)? = null, open: Open = {}, onSaved: () -> Unit) {
    var form by remember { mutableStateOf<EntryFormView?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(attempt) {
        error = null
        try {
            form = api.entryForm(editId)
        } catch (e: ApiError) {
            error = e.message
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
    if (editId == null) {
        EntryEditor(api, books, f, modifier, null, null, null, onSaved)
        return
    }
    when (val start = editStart(f)) {
        is EditStart.Ready -> EntryEditor(api, books, f, modifier, editId, start, onBack, onSaved)
        is EditStart.Elsewhere -> EditElsewhere(start.why, f, modifier, onBack, open)
    }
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
    onSaved: () -> Unit,
) {
    val t = LocalTokens.current
    val groups = form.groups
    var kind by rememberSaveable { mutableStateOf(start?.kind ?: Kind.EXPENSE) }
    var amount by rememberSaveable { mutableStateOf(start?.amount ?: "") }
    var from by rememberSaveable { mutableStateOf(start?.from) }
    var to by rememberSaveable { mutableStateOf(start?.to) }
    var category by rememberSaveable { mutableStateOf(start?.category) }
    var date by rememberSaveable { mutableStateOf(if (editId != null) form.date else books.today) }
    var payee by rememberSaveable { mutableStateOf(if (editId != null) form.payee else "") }
    var note by rememberSaveable { mutableStateOf(if (editId != null) form.comment else "") }
    var picking by remember { mutableStateOf<Picking?>(null) }
    var choosingDate by remember { mutableStateOf(false) }
    // One category, a split across several ("lines"), or a bill shared equally with people ("people").
    var mode by rememberSaveable { mutableStateOf(if (start?.lines != null) "lines" else "one") }
    val lines = remember {
        val first = start?.lines.orEmpty()
        mutableStateListOf(*(first + List((2 - first.size).coerceAtLeast(0)) { SplitLine() }).toTypedArray())
    }
    var people by remember { mutableStateOf(listOf<String>()) }
    var preview by remember { mutableStateOf<ExpensePreview?>(null) }
    var previewNote by remember { mutableStateOf<String?>(null) }
    var saving by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    // A choice stays only while the kind still offers it.
    fun keep(choice: String?, spec: SideSpec) =
        choice?.takeIf { id -> offered(spec, groups).any { g -> g.options.any { it.id == id } } }

    val crossing = crossingCategoryGroup(kind, from, to, groups)
    val bareTo = kind == Kind.EXPENSE && noCategory(kind, from, groups)
    val bareFrom = kind == Kind.INCOME && noCategory(kind, to, groups)
    // Sharing a bill is for a new entry; a shared bill is edited on the web.
    val peopleGroup = if (editId == null) groups.firstOrNull { it.title == "People" } else null
    val canSplit = kind == Kind.EXPENSE && !bareTo
    val shown = if (canSplit) mode else "one"

    // What sharing the bill would do, as the server works it out, once there is enough to ask about.
    LaunchedEffect(shown, amount, from, to, people) {
        preview = null
        previewNote = null
        val f = from
        val c = to
        if (shown != "people" || amount.isEmpty() || f == null || c == null || people.isEmpty()) return@LaunchedEffect
        delay(400)
        try {
            val ask = SharePreviewAsk(amount, date, payee.trim(), ExpenseShare(categoryId = c, accountId = f, people = people.map { SharePerson(it) }))
            preview = api.sharePreview(ask).expense
        } catch (e: ApiError) {
            previewNote = e.message
        }
    }

    Column(
        modifier.fillMaxSize().imePadding().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (editId != null) PageTitle("Edit entry", onBack = onBack) else PageTitleInline("New entry")
        KindToggle(Kind.entries.map { it.key to it.label }, kind.key) { key ->
            val k = Kind.entries.first { it.key == key }
            kind = k
            mode = "one"
            from = keep(from, fromSide(k))
            to = keep(to, toSide(k))
            category = null
        }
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
        val fromSpec = fromSide(kind)
        val toSpec = toSide(kind)
        if (!bareFrom) ChoiceField(fromSpec.title, optionOf(from, groups)?.label) { picking = Picking.FROM }
        if (canSplit) {
            val modes = listOf("one" to "One", "lines" to "Split") + (if (peopleGroup != null) listOf("people" to "Share") else emptyList())
            KindToggle(modes, shown) { mode = it }
        }
        if (!bareTo && shown != "lines") ChoiceField(toSpec.title, optionOf(to, groups)?.label) { picking = Picking.TO }
        if (shown == "lines") {
            lines.forEachIndexed { i, line ->
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.weight(1f)) {
                        PickField("Category ${i + 1}", offered(toSpec, groups), line.category, books) { lines[i] = line.copy(category = it) }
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
            val p = preview
            when {
                p != null -> Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    p.shares.forEach { s ->
                        Row {
                            Text(if (s.isSelf) "Your share" else s.name, color = if (s.isSelf) t.text else t.muted, fontSize = 14.sp, modifier = Modifier.weight(1f))
                            Text(formatMoney(s.shareAmount, books.grouping), fontFamily = FigureFont, fontSize = 14.sp, color = t.text)
                        }
                    }
                    Text("You paid all of it; the others owe you their shares.", color = t.muted, fontSize = 13.sp)
                }
                previewNote != null -> Text(previewNote ?: "", color = t.muted, fontSize = 13.sp)
                else -> Text("Split equally between you and the people you choose.", color = t.muted, fontSize = 13.sp)
            }
        }
        if (bareTo || bareFrom) {
            Text("Stays outside the budget, so it takes no category.", color = t.muted, fontSize = 13.sp)
        }
        if (crossing != null) {
            ChoiceField(
                if (crossing == "Expenses") "Spent on (leaves the budget)" else "Earned as (comes into the budget)",
                optionOf(category, groups)?.label,
            ) { picking = Picking.CATEGORY }
        }
        ChoiceField("Date", dateChip(date, books.today)) { choosingDate = true }
        FilledField(
            value = payee,
            onValueChange = { payee = it },
            label = { Text("Payee") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        FilledField(
            value = note,
            onValueChange = { note = it },
            label = { Text("Note") },
            modifier = Modifier.fillMaxWidth(),
        )
        problem?.let { Text(it, color = t.danger) }
        Button(
            enabled = !saving,
            modifier = Modifier.fillMaxWidth().padding(top = 8.dp, end = 96.dp).height(56.dp),
            onClick = {
                if (shown == "people") {
                    val f = from
                    val c = to
                    when {
                        amount.isEmpty() -> problem = "Enter an amount"
                        f == null -> problem = "Choose where it was paid from"
                        c == null -> problem = "Choose what it was spent on"
                        people.isEmpty() -> problem = "Choose who shares it"
                        else -> {
                            problem = null
                            saving = true
                            scope.launch {
                                try {
                                    api.saveEntry(
                                        EntryForm(
                                            kind = "expense",
                                            date = date,
                                            payee = payee.trim().ifEmpty { null },
                                            comment = note.trim().ifEmpty { null },
                                            total = amount,
                                            share = ExpenseShare(categoryId = c, accountId = f, people = people.map { SharePerson(it) }),
                                        ),
                                    )
                                    onSaved()
                                } catch (e: ApiError) {
                                    problem = e.message
                                } finally {
                                    saving = false
                                }
                            }
                        }
                    }
                    return@Button
                }
                val ready = if (shown == "lines") splitDraft(amount, from, lines) else draft(kind, amount, from, to, category, groups)
                when (val d = ready) {
                    is Draft.Missing -> problem = d.what
                    is Draft.Ready -> {
                        problem = null
                        saving = true
                        scope.launch {
                            try {
                                val entry = EntryForm(
                                    kind = kind.key,
                                    date = date,
                                    payee = payee.trim().ifEmpty { null },
                                    comment = note.trim().ifEmpty { null },
                                    rows = d.rows,
                                )
                                if (editId != null) api.updateEntry(editId, entry) else api.saveEntry(entry)
                                onSaved()
                            } catch (e: ApiError) {
                                problem = e.message
                            } finally {
                                saving = false
                            }
                        }
                    }
                }
            },
        ) { Text(if (saving) "Saving…" else if (editId != null) "Save changes" else "Save", fontSize = 16.sp) }
        Spacer(Modifier.height(16.dp))
    }

    picking?.let { which ->
        val shown: List<PickGroup> = when (which) {
            Picking.FROM -> offered(fromSide(kind), groups)
            Picking.TO -> offered(toSide(kind), groups)
            Picking.CATEGORY -> groups.filter { it.title == crossing }
        }
        ModalBottomSheet(onDismissRequest = { picking = null }) {
            LazyColumn(Modifier.padding(horizontal = 16.dp).padding(bottom = 24.dp)) {
                shown.forEach { group ->
                    item(key = "g-${group.title}") {
                        Text(group.title, color = t.muted, fontSize = 13.sp, modifier = Modifier.padding(top = 12.dp, bottom = 4.dp))
                    }
                    items(group.options, key = { "${group.title}-${it.id}" }) { option ->
                        Row(
                            Modifier
                                .fillMaxWidth()
                                .clickable {
                                    when (which) {
                                        Picking.FROM -> from = option.id
                                        Picking.TO -> to = option.id
                                        Picking.CATEGORY -> category = option.id
                                    }
                                    if (which != Picking.CATEGORY) category = null
                                    picking = null
                                }
                                .padding(vertical = 14.dp),
                        ) {
                            Text(option.label, color = t.text, modifier = Modifier.weight(1f))
                            option.balance?.let {
                                Text(formatMoney(it, books.grouping), color = t.muted, fontFamily = FigureFont, fontSize = 14.sp)
                            }
                        }
                        HorizontalDivider(color = t.border)
                    }
                }
                if (shown.isEmpty()) {
                    item { Text("Nothing to choose yet: add one in finode first.", color = t.muted, modifier = Modifier.padding(16.dp)) }
                }
            }
        }
    }

    if (choosingDate) {
        val state = rememberDatePickerState(initialSelectedDateMillis = LocalDate.parse(date).toEpochDay() * DAY_MS)
        DatePickerDialog(
            onDismissRequest = { choosingDate = false },
            confirmButton = {
                TextButton(onClick = {
                    state.selectedDateMillis?.let { date = LocalDate.ofEpochDay(it / DAY_MS).toString() }
                    choosingDate = false
                }) { Text("OK") }
            },
            dismissButton = { TextButton(onClick = { choosingDate = false }) { Text("Cancel") } },
        ) { DatePicker(state = state) }
    }
}

private const val DAY_MS = 86_400_000L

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
internal fun ChoiceField(label: String, value: String?, onClick: () -> Unit) {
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
        Text(value ?: "Choose", color = if (value == null) t.faint else t.text, fontSize = 16.sp)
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
