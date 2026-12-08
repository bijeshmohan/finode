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
import java.time.LocalDate

private enum class Picking { FROM, TO, CATEGORY }

/** The Add screen: a kind, an amount, where it came from and went, a day, a payee and a note; one Save. */
@Composable
fun AddScreen(api: Api, books: Books, modifier: Modifier, onSaved: () -> Unit) {
    var form by remember { mutableStateOf<EntryFormView?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(attempt) {
        error = null
        try {
            form = api.entryForm()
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
    EntryEditor(api, books, f, modifier, onSaved)
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun EntryEditor(api: Api, books: Books, form: EntryFormView, modifier: Modifier, onSaved: () -> Unit) {
    val t = LocalTokens.current
    val groups = form.groups
    var kind by rememberSaveable { mutableStateOf(Kind.EXPENSE) }
    var amount by rememberSaveable { mutableStateOf("") }
    var from by rememberSaveable { mutableStateOf<String?>(null) }
    var to by rememberSaveable { mutableStateOf<String?>(null) }
    var category by rememberSaveable { mutableStateOf<String?>(null) }
    var date by rememberSaveable { mutableStateOf(books.today) }
    var payee by rememberSaveable { mutableStateOf("") }
    var note by rememberSaveable { mutableStateOf("") }
    var picking by remember { mutableStateOf<Picking?>(null) }
    var choosingDate by remember { mutableStateOf(false) }
    var saving by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    // A choice stays only while the kind still offers it.
    fun keep(choice: String?, spec: SideSpec) =
        choice?.takeIf { id -> offered(spec, groups).any { g -> g.options.any { it.id == id } } }

    val crossing = crossingCategoryGroup(kind, from, to, groups)
    val bareTo = kind == Kind.EXPENSE && noCategory(kind, from, groups)
    val bareFrom = kind == Kind.INCOME && noCategory(kind, to, groups)

    Column(
        modifier.fillMaxSize().imePadding().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        PageTitleInline("New entry")
        KindToggle(Kind.entries.map { it.key to it.label }, kind.key) { key ->
            val k = Kind.entries.first { it.key == key }
            kind = k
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
        if (!bareTo) ChoiceField(toSpec.title, optionOf(to, groups)?.label) { picking = Picking.TO }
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
                when (val d = draft(kind, amount, from, to, category, groups)) {
                    is Draft.Missing -> problem = d.what
                    is Draft.Ready -> {
                        problem = null
                        saving = true
                        scope.launch {
                            try {
                                api.saveEntry(
                                    EntryForm(
                                        kind = kind.key,
                                        date = date,
                                        payee = payee.trim().ifEmpty { null },
                                        comment = note.trim().ifEmpty { null },
                                        rows = d.rows,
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
            },
        ) { Text(if (saving) "Saving…" else "Save", fontSize = 16.sp) }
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
