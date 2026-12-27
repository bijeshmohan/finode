package app.finode.ui.people

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.finode.data.api.Api
import app.finode.data.api.ContactWrite
import app.finode.data.api.Forgive
import app.finode.data.api.ForgiveFormView
import app.finode.data.api.OpeningBalance
import app.finode.data.api.OpeningFormView
import app.finode.data.api.PeopleView
import app.finode.data.api.PersonEntryView
import app.finode.data.api.PersonView
import app.finode.data.books.OpeningChange
import app.finode.data.books.PersonChange
import app.finode.money.Sign
import app.finode.money.cleanAmount
import app.finode.money.dateChip
import app.finode.money.formatMoney
import app.finode.money.shortDate
import app.finode.money.signOf
import app.finode.money.withCurrency
import app.finode.ui.components.ActionButton
import app.finode.ui.components.ActionButtons
import app.finode.ui.components.ActionSheet
import app.finode.ui.components.Books
import app.finode.ui.components.Done
import app.finode.ui.components.EmptyAction
import app.finode.ui.components.EmptyPage
import app.finode.ui.components.GroupButton
import app.finode.ui.components.HeroCard
import app.finode.ui.components.HeroFigure
import app.finode.ui.components.KindToggle
import app.finode.ui.components.ListPiece
import app.finode.ui.components.ListRow
import app.finode.ui.components.Loaded
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.MoneyField
import app.finode.ui.components.Open
import app.finode.ui.components.PageList
import app.finode.ui.components.PickField
import app.finode.ui.components.SaveButton
import app.finode.ui.components.SectionHeading
import app.finode.ui.components.SheetData
import app.finode.ui.components.emptyPage
import app.finode.ui.components.rememberSaving
import app.finode.ui.entry.ChoiceField
import app.finode.ui.entry.FilledField
import java.time.LocalDate

// People: who owes whom with each person, what is still open and what was done together. Every figure and line is the
// server's (services/pages/people_view.py); these screens only show it and send what the person chose.

private fun owesLine(net: String, name: String? = null): String = when (signOf(net)) {
    Sign.IN -> if (name != null) "$name owes you" else "Owes you"
    Sign.OUT -> if (name != null) "You owe $name" else "You owe"
    Sign.NONE -> "Settled up"
}

/** What a filter that leaves no one says. */
private val NO_ONE = mapOf("owed" to "No one owes you.", "owe" to "You owe no one.", "archived" to "No one is archived.")

private fun isZero(value: String) = value.none { it in '1'..'9' }

/** People: what everyone owes and is owed, a filter, then each person; a new person from the title bar. */
@Composable
fun PeopleScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, onBack: (() -> Unit)?, done: Done) {
    var show by rememberSaveable { mutableStateOf("all") }
    var adding by rememberSaveable { mutableStateOf(false) }
    if (adding) PersonFormSheet(api, books, null, { adding = false }, done)
    Loaded(changes, show, load = { api.people(show) }, modifier = modifier) { v: PeopleView ->
        val t = LocalTokens.current
        PageList(
            modifier,
            "People",
            onBack = onBack,
            actions = {
                ActionButton("plus", "Add a person") { adding = true }
            },
        ) {
            // Before the first person there is no ₹0 card and no switch, only what the page is for.
            if (v.rows.isEmpty() && !v.everyone && v.show != "archived") {
                emptyPage {
                    // Archived people are kept: with nobody else here, the page says so and leads to them.
                    if (v.hasArchived) {
                        EmptyPage(
                            "archive",
                            "Everyone is archived",
                            "The people you archived are kept, with everything you did together.",
                            EmptyAction("Show archived", quiet = true) { show = "archived" },
                        )
                    } else {
                        EmptyPage(
                            "user",
                            "No people yet",
                            "Keep track of money you lend, borrow and share with people.",
                            EmptyAction("Add person") { adding = true },
                        )
                    }
                }
                return@PageList
            }
            item {
                Box(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        Text(v.label, color = t.muted, style = MaterialTheme.typography.bodyLarge)
                        HeroFigure(withCurrency(formatMoney(v.difference, books.grouping), books.currency))
                    }
                }
            }
            val shows = v.shows.filter { it.key != "archived" || v.hasArchived }
            if (shows.size > 1) {
                item {
                    Row(
                        Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 8.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        shows.forEach { c -> FilterChip(selected = v.show == c.key, onClick = { show = c.key }, label = { Text(c.name) }) }
                    }
                }
            }
            if (v.rows.isEmpty()) {
                item {
                    Text(
                        NO_ONE[v.show] ?: "No one here.",
                        color = t.muted,
                        modifier = Modifier.padding(16.dp),
                    )
                }
            }
            itemsIndexed(v.rows, key = { _, x -> x.id }) { i, p ->
                ListPiece(i, v.rows.size) {
                    ListRow(
                        icon = "user",
                        title = p.name,
                        line = listOf(owesLine(p.net), p.sub).filter { it.isNotEmpty() }.distinct().joinToString(" · "),
                        figure = withCurrency(formatMoney(p.net, books.grouping).removePrefix("−"), books.currency),
                        figureColor = if (signOf(p.net) == Sign.IN) t.positive else t.text,
                        onClick = { open("person/${p.id}") },
                    )
                }
            }
        }
    }
}

/** A person: who owes whom as the hero, the short-hands to record with them, what is open, what was done together
 * (each opens its sheet), and the menu. */
@Composable
fun PersonScreen(api: Api, books: Books, id: String, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit, done: Done) {
    var settling by rememberSaveable { mutableStateOf(false) }
    // The sheet open now: edit, opening (or "opening/<entry>"), forgive, or "entry/<id>".
    var sheet by rememberSaveable { mutableStateOf<String?>(null) }
    var menu by remember { mutableStateOf(false) }
    var asking by remember { mutableStateOf<String?>(null) }
    val saving = rememberSaving()
    Loaded(id, changes, load = { api.person(id) }, modifier = modifier, gone = "person" to onBack) { v: PersonView ->
        val t = LocalTokens.current
        val owesInside = !isZero(v.receivable) || !isZero(v.payable)
        val owesOutside = !isZero(v.receivableOutside) || !isZero(v.payableOutside)
        val owes = owesInside || owesOutside
        // Nothing was ever recorded with them: no ₹0 card, only what the page is for and its three ways to begin
        // (2026-12-27).
        val unused = v.activity.isEmpty() && v.open.isEmpty() && !owes
        if (settling) SettleUpSheet(api, books, v, { settling = false }, done)
        val close = { sheet = null }
        when (val s = sheet) {
            null -> Unit
            "edit" -> PersonFormSheet(api, books, v, close, done)
            "opening" -> OpeningSheet(api, books, v.id, null, close, done)
            "forgive" -> ForgiveSheet(api, books, v.id, false, close, done)
            "forgive-outside" -> ForgiveSheet(api, books, v.id, true, close, done)
            else -> when {
                s.startsWith("opening/") -> OpeningSheet(api, books, v.id, s.removePrefix("opening/"), close, done)
                s.startsWith("entry/") -> PersonEntrySheet(api, books, v.id, s.removePrefix("entry/"), close, open, done) { sheet = "opening/$it" }
            }
        }
        fun act(message: String, work: suspend () -> Unit) = saving.run {
            work()
            done(message)
        }
        val badges = listOfNotNull(if (v.archived) "archived" else null)
        val details = listOfNotNull(v.phone, v.email).joinToString(" · ")
        PageList(
            modifier,
            v.name,
            sub = (badges + listOfNotNull(details.ifEmpty { null })).joinToString(" · ").ifEmpty { null },
            onBack = onBack,
            actions = {
                Box {
                    ActionButton("more", "More") { menu = true }
                    DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                        @Composable
                        fun item(label: String, danger: Boolean = false, onClick: () -> Unit) = DropdownMenuItem(
                            text = { Text(label, color = if (danger) t.danger else t.text) },
                            onClick = {
                                menu = false
                                onClick()
                            },
                        )
                        item("Edit") { sheet = "edit" }
                        if (!v.archived) item("Add an opening balance") { sheet = "opening" }
                        if (!v.archived && owesInside) item(if (!isZero(v.receivable)) "Forgive ${v.name}" else "${v.name} let you off") { sheet = "forgive" }
                        if (!v.archived && owesOutside) {
                            item((if (!isZero(v.receivableOutside)) "Forgive ${v.name}" else "${v.name} let you off") + " (outside the budget)") {
                                sheet = "forgive-outside"
                            }
                        }
                        if (v.archived) {
                            item("Restore ${v.name}") { act("Person restored") { api.personAction(v.id, "restore") } }
                        } else if (!owes) {
                            item("Archive") {
                                saving.run {
                                    api.personAction(v.id, "archive")
                                    done("Person archived. Their history stays.")
                                    onBack()
                                }
                            }
                        }
                        item("Remove", danger = true) { asking = "remove" }
                    }
                }
            },
        ) {
            saving.problem?.let { item { Text(it, color = t.danger, modifier = Modifier.padding(horizontal = 16.dp)) } }
            if (!unused) item {
                Box(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        Text(owesLine(v.net, v.name).replace("Settled up", "All settled up"), color = t.muted, style = MaterialTheme.typography.bodyLarge)
                        HeroFigure(withCurrency(formatMoney(v.net, books.grouping).removePrefix("−"), books.currency))
                        if (owesOutside) {
                            // Who owes whom on each side of the budget's edge.
                            fun says(net: String?, place: String): String? = when (signOf(net ?: "0")) {
                                Sign.NONE -> null
                                Sign.IN -> "Owes you " + withCurrency(formatMoney(net ?: "0", books.grouping).removePrefix("−"), books.currency) + " $place"
                                Sign.OUT -> "You owe " + withCurrency(formatMoney(net ?: "0", books.grouping).removePrefix("−"), books.currency) + " $place"
                            }
                            Text(
                                listOfNotNull(says(v.insideNet, "inside the budget"), says(v.outsideNet, "outside the budget")).joinToString(" · "),
                                color = t.muted,
                                style = MaterialTheme.typography.bodyMedium,
                            )
                        }
                    }
                }
            }
            // Under the card, so that the card starts right under the title on every page.
            v.notes?.takeIf { it.isNotBlank() }?.let { item { Text(it, color = t.muted, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(start = 16.dp, end = 16.dp, top = 12.dp)) } }
            if (!v.archived && !unused) {
                item {
                    // The short-hands: settling up, a bill shared with them, and money lent or borrowed.
                    val settle = (if (owesInside) listOf(GroupButton("Settle", primary = true) { settling = true }) else emptyList()) +
                        if (owesOutside) {
                            listOf(GroupButton(if (owesInside) "Settle outside" else "Settle", primary = true) { open("add/move=settle&with=${v.id}&outside=1") })
                        } else {
                            emptyList()
                        }
                    val buttons = settle + listOf(
                        GroupButton("Expense") { open("add/mode=split&with=${v.id}") },
                        GroupButton("Lend") { open("add/move=lend&with=${v.id}") },
                        GroupButton("Borrow") { open("add/move=borrow&with=${v.id}") },
                    )
                    ActionButtons(buttons, Modifier.padding(horizontal = 16.dp, vertical = 12.dp))
                }
            }
            if (v.open.isNotEmpty()) {
                item { SectionHeading("Open", Modifier.padding(horizontal = 16.dp)) }
                itemsIndexed(v.open, key = { _, x -> "open-" + x.transactionId }) { i, o ->
                    ListPiece(i, v.open.size) {
                        ListRow(
                            icon = null,
                            title = o.name,
                            line = listOfNotNull(
                                shortDate(o.date, books.today),
                                o.who,
                                o.settled?.let { formatMoney(it, books.grouping) + " of " + formatMoney(o.original, books.grouping) + " paid" },
                                if (o.outside) "outside the budget" else null,
                            ).joinToString(" · "),
                            figure = withCurrency(formatMoney(o.outstanding, books.grouping), books.currency),
                            figureColor = if (o.receivable) t.positive else t.text,
                            onClick = { sheet = "entry/${o.transactionId}" },
                        )
                    }
                }
            }
            if (unused) {
                emptyPage(alone = v.notes.isNullOrBlank()) {
                    EmptyPage(
                        "user",
                        "Nothing with ${v.name} yet",
                        if (v.archived) "They were archived before anything was recorded."
                        else "Share an expense, or note what you lend or borrow, to see who owes whom.",
                        ideas = if (v.archived) null else {
                            {
                                ActionButtons(
                                    listOf(
                                        GroupButton("Expense", primary = true) { open("add/mode=split&with=${v.id}") },
                                        GroupButton("Lend") { open("add/move=lend&with=${v.id}") },
                                        GroupButton("Borrow") { open("add/move=borrow&with=${v.id}") },
                                    ),
                                )
                            }
                        },
                    )
                }
            } else {
                item { SectionHeading("Activity", Modifier.padding(horizontal = 16.dp)) }
                if (v.activity.isEmpty()) item { Text("Nothing yet with ${v.name}.", color = t.muted, modifier = Modifier.padding(16.dp)) }
            }
            itemsIndexed(v.activity, key = { _, x -> x.transactionId }) { i, a ->
                ListPiece(i, v.activity.size) {
                    ListRow(
                        icon = null,
                        title = a.title,
                        line = listOfNotNull(shortDate(a.date, books.today), a.sub, if (a.outside) "outside the budget" else null).joinToString(" · "),
                        figure = withCurrency(formatMoney(a.amount, books.grouping), books.currency),
                        figureColor = if (a.income) t.positive else t.text,
                        onClick = { sheet = "entry/${a.transactionId}" },
                    )
                }
            }
            if (v.moreActivity > 0) {
                item {
                    Text(
                        "${v.moreActivity} older ${if (v.moreActivity == 1) "entry" else "entries"} not shown.",
                        color = t.muted,
                        style = MaterialTheme.typography.bodyMedium,
                        modifier = Modifier.padding(16.dp),
                    )
                }
            }
        }
        when (asking) {
            "remove" -> AlertDialog(
                onDismissRequest = { asking = null },
                title = { Text("Remove ${v.name}?") },
                text = { Text("Someone you never dealt with is deleted; otherwise they are archived. What you did together stays.") },
                confirmButton = {
                    TextButton(onClick = {
                        asking = null
                        saving.run {
                            val outcome = api.removePerson(v.id)
                            done(if (outcome == "deleted") "Person removed" else "Person archived. Their history stays.")
                            onBack()
                        }
                    }) { Text("Remove", color = t.danger) }
                },
                dismissButton = { TextButton(onClick = { asking = null }) { Text("Cancel") } },
            )
        }
    }
}

/** A person's details, and on a new person what they already owed (both or neither). */
@Composable
internal fun PersonFormSheet(api: Api, books: Books, person: PersonView?, onDismiss: () -> Unit, done: Done) {
    val t = LocalTokens.current
    var name by rememberSaveable { mutableStateOf(person?.name ?: "") }
    var phone by rememberSaveable { mutableStateOf(person?.phone ?: "") }
    var email by rememberSaveable { mutableStateOf(person?.email ?: "") }
    var notes by rememberSaveable { mutableStateOf(person?.notes ?: "") }
    var direction by rememberSaveable { mutableStateOf("receivable") }
    var amount by rememberSaveable { mutableStateOf("") }
    var date by rememberSaveable { mutableStateOf(books.today) }
    val saving = rememberSaving()
    ActionSheet(if (person == null) "New person" else "Edit ${person.name}", onDismiss) {
        FilledField(name, { name = it.take(30) }, label = { Text("Name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        FilledField(phone, { phone = it.take(30) }, label = { Text("Phone (optional)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        FilledField(email, { email = it }, label = { Text("Email (optional)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        FilledField(notes, { notes = it }, label = { Text("Notes (optional)") }, modifier = Modifier.fillMaxWidth())
        if (person == null) {
            Text("Already owed? (optional)", color = t.muted, style = MaterialTheme.typography.bodyMedium)
            KindToggle(listOf("receivable" to "They owe you", "payable" to "You owe them"), direction) { direction = it }
            MoneyField(amount, { amount = it }, "Amount")
            if (amount.isNotEmpty()) DateChoice("Since", date, books) { date = it }
        }
        SaveButton(if (person == null) "Add person" else "Save changes", saving) {
            if (name.isBlank()) {
                saving.problem = "Give them a name"
                return@SaveButton
            }
            val body = ContactWrite(
                name = name.trim(),
                phone = phone.trim(),
                email = email.trim(),
                notes = notes.trim(),
                opening = if (person == null && !isZero(amount)) OpeningBalance(direction, amount, date) else null,
            )
            saving.run {
                if (person == null) api.addPerson(body) else api.updatePerson(person.id, changed(person, body))
                onDismiss()
                done(if (person == null) "Person added" else "Saved")
            }
        }
    }
}

/** What the form says that [person] did not: an empty detail clears it. */
private fun changed(person: PersonView, form: ContactWrite) = PersonChange(
    name = form.name.takeIf { it != person.name },
    email = form.email.takeIf { it != person.email.orEmpty() },
    phone = form.phone.takeIf { it != person.phone.orEmpty() },
    notes = form.notes.takeIf { it != person.notes.orEmpty() },
)

/** What a person already owed before finode: a new opening balance, or one to change ([transactionId]). */
@Composable
private fun OpeningSheet(api: Api, books: Books, contactId: String, transactionId: String?, onDismiss: () -> Unit, done: Done) {
    ActionSheet(if (transactionId == null) "Opening balance" else "Edit opening balance", onDismiss) {
        SheetData("opening-$contactId-$transactionId", load = { transactionId?.let { api.seen(it) } to api.openingForm(contactId, transactionId) }) { (seen, form): Pair<String?, OpeningFormView> ->
            OpeningFields(api, books, contactId, transactionId, seen, form, onDismiss, done)
        }
    }
}

@Composable
private fun OpeningFields(
    api: Api,
    books: Books,
    contactId: String,
    transactionId: String?,
    seen: String?,
    form: OpeningFormView,
    onDismiss: () -> Unit,
    done: Done,
) {
    val t = LocalTokens.current
    var direction by rememberSaveable { mutableStateOf(form.direction) }
    var amount by rememberSaveable { mutableStateOf(cleanAmount(form.amount ?: "", 2)) }
    var date by rememberSaveable { mutableStateOf(form.date) }
    var note by rememberSaveable { mutableStateOf(form.description) }
    var outside by rememberSaveable { mutableStateOf(form.outside) }
    val saving = rememberSaving()
    val paid = form.paid?.takeIf { !isZero(it) }
    Text(
        "What was owed with ${form.personName} before finode. None of your accounts move; " +
            if (outside) "outside the budget it does not count in Unallocated (a large loan)." else "it counts in Unallocated.",
        color = t.muted,
        style = MaterialTheme.typography.bodyMedium,
    )
    if (paid == null) {
        KindToggle(listOf("receivable" to "${form.personName} owes you", "payable" to "You owe ${form.personName}"), direction) { direction = it }
    }
    if (transactionId == null) {
        KindToggle(listOf("inside" to "Inside the budget", "outside" to "Outside the budget"), if (outside) "outside" else "inside") {
            outside = it == "outside"
        }
    } else if (outside) {
        Text("Outside the budget.", color = t.muted, style = MaterialTheme.typography.bodyMedium)
    }
    MoneyField(amount, { amount = it }, "Amount")
    paid?.let { Text("${formatMoney(it, books.grouping)} of it is paid back already, so it can't go below that.", color = t.muted, style = MaterialTheme.typography.bodyMedium) }
    DateChoice("Since", date, books) { date = it }
    FilledField(note, { note = it.take(200) }, label = { Text("Note (optional)") }, modifier = Modifier.fillMaxWidth())
    SaveButton("Save", saving) {
        if (isZero(amount)) {
            saving.problem = "Enter an amount"
            return@SaveButton
        }
        saving.run {
            if (transactionId == null) {
                api.addOpening(contactId, OpeningBalance(direction, amount, date, note.trim(), outside))
            } else {
                val change = OpeningChange(
                    direction = direction.takeIf { it != form.direction },
                    amount = amount.takeIf { it != cleanAmount(form.amount ?: "", 2) },
                    date = date.takeIf { it != form.date },
                    description = note.trim().takeIf { it != form.description },
                )
                api.updateOpening(transactionId, change, seen)
            }
            onDismiss()
            done("Opening balance saved")
        }
    }
}

/** Letting a debt go: what they owe you as spending in a category, or what you owed them (they let you off) as earning. */
@Composable
private fun ForgiveSheet(api: Api, books: Books, contactId: String, outside: Boolean, onDismiss: () -> Unit, done: Done) {
    ActionSheet("Forgive", onDismiss) {
        SheetData("forgive-$contactId-$outside", load = { api.forgiveForm(contactId, outside) }) { form: ForgiveFormView ->
            ForgiveFields(api, books, contactId, form, onDismiss, done)
        }
    }
}

@Composable
private fun ForgiveFields(api: Api, books: Books, contactId: String, form: ForgiveFormView, onDismiss: () -> Unit, done: Done) {
    val t = LocalTokens.current
    val direction = form.direction
    if (direction == null) {
        Text("Nothing is owed either way with ${form.personName}.", color = t.muted)
        return
    }
    var amount by rememberSaveable { mutableStateOf(cleanAmount(form.owed, 2)) }
    var category by rememberSaveable { mutableStateOf<String?>(null) }
    var date by rememberSaveable { mutableStateOf(form.date) }
    var note by rememberSaveable { mutableStateOf("") }
    val saving = rememberSaving()
    val theyOwe = direction == "receivable"
    val outside = form.outside
    Text(
        (if (theyOwe) "${form.personName} owes you " else "You owe ${form.personName} ") +
            withCurrency(formatMoney(form.owed, books.grouping), books.currency) +
            when {
                outside && theyOwe -> " outside the budget. Letting it go stays outside it."
                outside -> " outside the budget. Being let off stays outside it."
                theyOwe -> ". What you let go is spending in the category you choose."
                else -> ". What they let you off is earning in the category you choose."
            },
        color = t.muted,
        style = MaterialTheme.typography.bodyMedium,
    )
    MoneyField(amount, { amount = it }, "Amount")
    if (!outside) PickField(if (theyOwe) "Spent as" else "Earned as", form.categories, category, books) { category = it }
    DateChoice("Date", date, books) { date = it }
    FilledField(note, { note = it.take(200) }, label = { Text("Note (optional)") }, modifier = Modifier.fillMaxWidth())
    SaveButton(if (theyOwe) "Forgive" else "Let off", saving) {
        val c = category
        when {
            isZero(amount) -> saving.problem = "Enter an amount"
            c == null && !outside -> saving.problem = "Choose a category"
            else -> saving.run {
                api.forgive(contactId, Forgive(direction, amount, if (outside) null else c, date, note.trim().ifEmpty { null }, outside))
                onDismiss()
                done(if (theyOwe) "Forgiven" else "Let off")
            }
        }
    }
}

/** One entry with a person: its lines, and what can be done with it (edit an opening balance, reverse it), or open it whole. */
@Composable
private fun PersonEntrySheet(
    api: Api,
    books: Books,
    contactId: String,
    transactionId: String,
    onDismiss: () -> Unit,
    open: Open,
    done: Done,
    onEditOpening: (String) -> Unit,
) {
    val t = LocalTokens.current
    val saving = rememberSaving()
    var asking by remember { mutableStateOf(false) }
    ActionSheet("Entry", onDismiss) {
        SheetData("person-entry-$contactId-$transactionId", load = { api.seen(transactionId) to api.personEntry(contactId, transactionId) }) { (seen, e): Pair<String?, PersonEntryView> ->
            Text(e.title, color = t.text, style = MaterialTheme.typography.titleMedium)
            Text(shortDate(e.date, books.today) + " · " + withCurrency(formatMoney(e.amount, books.grouping), books.currency), color = t.muted, style = MaterialTheme.typography.bodyMedium)
            e.notes.forEach { Text(it, color = t.text, style = MaterialTheme.typography.bodyMedium) }
            val buttons = buildList {
                add(GroupButton("Open entry") {
                    onDismiss()
                    open("entry/${e.transactionId}")
                })
                if (e.canEdit) add(GroupButton("Edit") { onEditOpening(e.transactionId) })
            }
            ActionButtons(buttons)
            saving.problem?.let { Text(it, color = t.danger) }
            if (e.canReverse) {
                TextButton(onClick = { asking = true }, modifier = Modifier.fillMaxWidth()) { Text("Reverse", color = t.danger) }
            }
            if (asking) {
                AlertDialog(
                    onDismissRequest = { asking = false },
                    title = { Text("Reverse this entry?") },
                    text = { Text("${e.title} is undone: what it moved goes back. This can't be undone.") },
                    confirmButton = {
                        TextButton(onClick = {
                            asking = false
                            saving.run {
                                api.reverseEntry(contactId, e.transactionId, seen)
                                onDismiss()
                                done("Reversed")
                            }
                        }) { Text("Reverse", color = t.danger) }
                    },
                    dismissButton = { TextButton(onClick = { asking = false }) { Text("Cancel") } },
                )
            }
        }
    }
}

/** A day, as a field that opens the date picker. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun DateChoice(label: String, date: String, books: Books, onChange: (String) -> Unit) {
    var choosing by remember { mutableStateOf(false) }
    ChoiceField(label, dateChip(date, books.today)) { choosing = true }
    if (!choosing) return
    val state = rememberDatePickerState(initialSelectedDateMillis = LocalDate.parse(date).toEpochDay() * DAY_MILLIS)
    DatePickerDialog(
        onDismissRequest = { choosing = false },
        confirmButton = {
            TextButton(onClick = {
                state.selectedDateMillis?.let { onChange(LocalDate.ofEpochDay(it / DAY_MILLIS).toString()) }
                choosing = false
            }) { Text("OK") }
        },
        dismissButton = { TextButton(onClick = { choosing = false }) { Text("Cancel") } },
    ) { DatePicker(state = state) }
}

private const val DAY_MILLIS = 86_400_000L
