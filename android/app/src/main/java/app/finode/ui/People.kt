package app.finode.ui

import android.content.Intent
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
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.Api
import app.finode.api.ContactWrite
import app.finode.api.InviteAnswer
import app.finode.api.InviteView
import app.finode.api.PickGroup
import app.finode.api.PickOption
import app.finode.entry.inviteToken
import app.finode.api.Forgive
import app.finode.api.ForgiveFormView
import app.finode.api.OpeningBalance
import app.finode.api.OpeningFormView
import app.finode.api.PeopleView
import app.finode.api.PersonEntryView
import app.finode.api.PersonView
import app.finode.money.Sign
import app.finode.money.cleanAmount
import app.finode.money.dateChip
import app.finode.money.formatMoney
import app.finode.money.shortDate
import app.finode.money.signOf
import app.finode.money.withCurrency
import java.time.LocalDate

// People: who owes whom with each person, what is still open and what was done together. Every figure and line is the
// server's (services/people_view.py); these screens only show it and send what the person chose.

private fun owesLine(net: String, name: String? = null): String = when (signOf(net)) {
    Sign.IN -> if (name != null) "$name owes you" else "Owes you"
    Sign.OUT -> if (name != null) "You owe $name" else "You owe"
    Sign.NONE -> "Settled up"
}

private fun isZero(value: String) = value.none { it in '1'..'9' }

/** People: what everyone owes and is owed, a filter, then each person; a new person from the title bar. */
@Composable
fun PeopleScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit, done: Done) {
    var show by rememberSaveable { mutableStateOf("all") }
    var adding by rememberSaveable { mutableStateOf(false) }
    var invited by rememberSaveable { mutableStateOf(false) }
    if (adding) PersonFormSheet(api, books, null, { adding = false }, done)
    if (invited) AcceptInviteSheet(api, books, { invited = false }, done)
    Loaded(changes, show, load = { api.people(show) }, modifier = modifier) { v: PeopleView ->
        val t = LocalTokens.current
        PageList(modifier) {
            item {
                PageTitle("People", onBack = onBack) {
                    ActionButton("link", "Open an invite someone sent you") { invited = true }
                    ActionButton("plus", "Add a person") { adding = true }
                }
            }
            item {
                Box(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        Text(v.label, color = t.muted, fontSize = 15.sp)
                        HeroFigure(withCurrency(formatMoney(v.difference, books.grouping), books.currency))
                        if (v.waiting > 0) {
                            Text(
                                "${v.waiting} ${if (v.waiting == 1) "bill" else "bills"} from linked people to accept. Open the person to answer.",
                                color = t.muted,
                                fontSize = 13.sp,
                            )
                        }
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
                        if (!v.everyone && v.show == "all") "No one yet. Add the people you share bills with, lend to or borrow from." else "No one here.",
                        color = t.muted,
                        modifier = Modifier.padding(16.dp),
                    )
                }
            }
            itemsIndexed(v.rows, key = { _, x -> x.id }) { i, p ->
                Box(Modifier.listCardPiece(i, v.rows.size)) {
                    ListRow(
                        icon = "user",
                        title = p.name,
                        line = listOf(owesLine(p.net), p.sub).filter { it.isNotEmpty() }.distinct().joinToString(" · "),
                        figure = withCurrency(formatMoney(p.net, books.grouping).removePrefix("−"), books.currency),
                        figureColor = if (signOf(p.net) == Sign.IN) t.positive else t.text,
                        onClick = { open("person/${p.id}") },
                        inCard = true,
                    )
                }
            }
        }
    }
}

/** A person: who owes whom as the hero, the short-hands to record with them, bills waiting, what is open, what was
 * done together (each opens its sheet), and the menu. */
@Composable
fun PersonScreen(api: Api, books: Books, id: String, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit, done: Done) {
    var settling by rememberSaveable { mutableStateOf(false) }
    var accepting by rememberSaveable { mutableStateOf<String?>(null) }
    // The sheet open now: edit, opening (or "opening/<entry>"), forgive, invite, or "entry/<id>".
    var sheet by rememberSaveable { mutableStateOf<String?>(null) }
    var menu by remember { mutableStateOf(false) }
    var asking by remember { mutableStateOf<String?>(null) }
    val saving = rememberSaving()
    Loaded(id, changes, load = { api.person(id) }, modifier = modifier) { v: PersonView ->
        val t = LocalTokens.current
        val owesInside = !isZero(v.receivable) || !isZero(v.payable)
        val owesOutside = !isZero(v.receivableOutside) || !isZero(v.payableOutside)
        val owes = owesInside || owesOutside
        val state = v.link?.state ?: "none"
        if (settling) SettleUpSheet(api, books, v, { settling = false }, done)
        v.waiting.firstOrNull { it.id == accepting }?.let { p -> AcceptBillSheet(api, books, p, { accepting = null }, done) }
        val close = { sheet = null }
        when (val s = sheet) {
            null -> Unit
            "edit" -> PersonFormSheet(api, books, v, close, done)
            "opening" -> OpeningSheet(api, books, v.id, null, close, done)
            "forgive" -> ForgiveSheet(api, books, v.id, false, close, done)
            "forgive-outside" -> ForgiveSheet(api, books, v.id, true, close, done)
            "invite" -> InviteSheet(api, books, v, close, done)
            else -> when {
                s.startsWith("opening/") -> OpeningSheet(api, books, v.id, s.removePrefix("opening/"), close, done)
                s.startsWith("entry/") -> PersonEntrySheet(api, books, v.id, s.removePrefix("entry/"), close, open, done) { sheet = "opening/$it" }
            }
        }
        fun act(message: String, work: suspend () -> Unit) = saving.run {
            work()
            done(message)
        }
        PageList(modifier) {
            item {
                val badges = listOfNotNull(if (v.archived) "archived" else null, if (state == "linked") "on finode" else null)
                val details = listOfNotNull(v.phone, v.email).joinToString(" · ")
                PageTitle(v.name, sub = (badges + listOfNotNull(details.ifEmpty { null })).joinToString(" · ").ifEmpty { null }, onBack = onBack) {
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
                            if (!v.archived && (state == "none" || state == "invited")) {
                                item(if (state == "invited") "Invite sent" else "Invite to finode") { sheet = "invite" }
                            }
                            if (state == "linked") {
                                item("Unlink") { act("Unlinked") { api.unlink(v.id, false) } }
                                item("Unlink and block", danger = true) { asking = "block" }
                            }
                            if (state == "blocked") item("Lift the block") { act("Block lifted") { api.unblock(v.id) } }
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
                }
            }
            v.notes?.takeIf { it.isNotBlank() }?.let { item { Text(it, color = t.muted, fontSize = 14.sp, modifier = Modifier.padding(horizontal = 16.dp)) } }
            saving.problem?.let { item { Text(it, color = t.danger, modifier = Modifier.padding(horizontal = 16.dp)) } }
            item {
                Box(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        Text(owesLine(v.net, v.name).replace("Settled up", "All settled up"), color = t.muted, fontSize = 15.sp)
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
                                fontSize = 13.sp,
                            )
                        }
                        if (state == "linked") {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                FinIcon("link", size = 16.dp, tint = t.muted)
                                Text("Linked · ${v.name} uses finode", color = t.muted, fontSize = 13.sp)
                            }
                        }
                    }
                }
            }
            if (!v.archived) {
                item {
                    // The short-hands: a bill shared with them, money lent or borrowed, and settling up.
                    val buttons = listOf(
                        GroupButton("Expense") { open("add/mode=split&with=${v.id}") },
                        GroupButton("Lend") { open("add/move=lend&with=${v.id}") },
                        GroupButton("Borrow") { open("add/move=borrow&with=${v.id}") },
                    ) + (if (owesInside) listOf(GroupButton("Settle", primary = true) { settling = true }) else emptyList()) +
                        if (owesOutside) {
                            listOf(GroupButton(if (owesInside) "Settle outside" else "Settle", primary = true) { open("add/move=settle&with=${v.id}&outside=1") })
                        } else {
                            emptyList()
                        }
                    ConnectedButtons(buttons, Modifier.padding(horizontal = 16.dp, vertical = 12.dp))
                }
            }
            if (v.waiting.isNotEmpty()) {
                item { SectionHeading("Shared with you", Modifier.padding(horizontal = 16.dp)) }
                itemsIndexed(v.waiting, key = { _, x -> x.id }) { i, p ->
                    Box(Modifier.listCardPiece(i, v.waiting.size)) {
                        ListRow(
                            "user",
                            p.description,
                            "Your share · tap to accept",
                            withCurrency(formatMoney(p.share, books.grouping), books.currency),
                            onClick = { accepting = p.id },
                            inCard = true,
                        )
                    }
                }
            }
            if (v.open.isNotEmpty()) {
                item { SectionHeading("Open", Modifier.padding(horizontal = 16.dp)) }
                itemsIndexed(v.open, key = { _, x -> "open-" + x.transactionId }) { i, o ->
                    Box(Modifier.listCardPiece(i, v.open.size)) {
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
                            inCard = true,
                        )
                    }
                }
            }
            item { SectionHeading("Activity", Modifier.padding(horizontal = 16.dp)) }
            if (v.activity.isEmpty()) item { Text("Nothing yet with ${v.name}.", color = t.muted, modifier = Modifier.padding(16.dp)) }
            itemsIndexed(v.activity, key = { _, x -> x.transactionId }) { i, a ->
                Box(Modifier.listCardPiece(i, v.activity.size)) {
                    ListRow(
                        icon = null,
                        title = a.title,
                        line = listOfNotNull(shortDate(a.date, books.today), a.sub, if (a.outside) "outside the budget" else null).joinToString(" · "),
                        figure = withCurrency(formatMoney(a.amount, books.grouping), books.currency),
                        figureColor = if (a.income) t.positive else t.text,
                        onClick = { sheet = "entry/${a.transactionId}" },
                        inCard = true,
                    )
                }
            }
            if (v.moreActivity > 0) {
                item {
                    Text(
                        "${v.moreActivity} older ${if (v.moreActivity == 1) "entry" else "entries"} not shown.",
                        color = t.muted,
                        fontSize = 13.sp,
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
            "block" -> AlertDialog(
                onDismissRequest = { asking = null },
                title = { Text("Unlink and block ${v.name}?") },
                text = { Text("They can't link with you again until you lift it. What you did together stays.") },
                confirmButton = {
                    TextButton(onClick = {
                        asking = null
                        act("Unlinked and blocked") { api.unlink(v.id, true) }
                    }) { Text("Unlink and block", color = t.danger) }
                },
                dismissButton = { TextButton(onClick = { asking = null }) { Text("Cancel") } },
            )
        }
    }
}

/** A person's details, and on a new person what they already owed (both or neither). */
@Composable
private fun PersonFormSheet(api: Api, books: Books, person: PersonView?, onDismiss: () -> Unit, done: Done) {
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
            Text("Already owed? (optional)", color = t.muted, fontSize = 13.sp)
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
                if (person == null) api.addPerson(body) else api.updatePerson(person.id, body)
                onDismiss()
                done(if (person == null) "Person added" else "Saved")
            }
        }
    }
}

/** What a person already owed before finode: a new opening balance, or one to change ([transactionId]). */
@Composable
private fun OpeningSheet(api: Api, books: Books, contactId: String, transactionId: String?, onDismiss: () -> Unit, done: Done) {
    ActionSheet(if (transactionId == null) "Opening balance" else "Edit opening balance", onDismiss) {
        SheetData("opening-$contactId-$transactionId", load = { api.openingForm(contactId, transactionId) }) { form: OpeningFormView ->
            OpeningFields(api, books, contactId, transactionId, form, onDismiss, done)
        }
    }
}

@Composable
private fun OpeningFields(api: Api, books: Books, contactId: String, transactionId: String?, form: OpeningFormView, onDismiss: () -> Unit, done: Done) {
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
            if (outside) "outside the budget it does not count in Ready to assign (a large loan)." else "it counts in Ready to assign.",
        color = t.muted,
        fontSize = 14.sp,
    )
    if (paid == null) {
        KindToggle(listOf("receivable" to "${form.personName} owes you", "payable" to "You owe ${form.personName}"), direction) { direction = it }
    }
    if (transactionId == null) {
        KindToggle(listOf("inside" to "Inside the budget", "outside" to "Outside the budget"), if (outside) "outside" else "inside") {
            outside = it == "outside"
        }
    } else if (outside) {
        Text("Outside the budget.", color = t.muted, fontSize = 13.sp)
    }
    MoneyField(amount, { amount = it }, "Amount")
    paid?.let { Text("${formatMoney(it, books.grouping)} of it is paid back already, so it can't go below that.", color = t.muted, fontSize = 13.sp) }
    DateChoice("Since", date, books) { date = it }
    FilledField(note, { note = it.take(200) }, label = { Text("Note (optional)") }, modifier = Modifier.fillMaxWidth())
    SaveButton("Save", saving) {
        if (isZero(amount)) {
            saving.problem = "Enter an amount"
            return@SaveButton
        }
        val body = OpeningBalance(direction, amount, date, note.trim(), outside)
        saving.run {
            if (transactionId == null) api.addOpening(contactId, body) else api.updateOpening(transactionId, body)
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
        fontSize = 14.sp,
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

/** A one-time link for a person to link with you on finode: made here, sent by you, good once and for a week. */
@Composable
private fun InviteSheet(api: Api, books: Books, person: PersonView, onDismiss: () -> Unit, done: Done) {
    val t = LocalTokens.current
    val context = LocalContext.current
    var address by rememberSaveable { mutableStateOf<String?>(null) }
    val saving = rememberSaving()
    ActionSheet("Invite ${person.name}", onDismiss) {
        Text(
            "If ${person.name} uses finode, link your contact with them: later you can send them a shared bill to accept. Their books stay " +
                "theirs and yours stay yours. You send the link yourself; it works once and only for a week.",
            color = t.muted,
            fontSize = 14.sp,
        )
        val link = address
        if (link != null) {
            Text(link, color = t.text, fontSize = 14.sp)
            SaveButton("Send the link", saving) {
                val send = Intent(Intent.ACTION_SEND).apply {
                    type = "text/plain"
                    putExtra(Intent.EXTRA_TEXT, "Link up with me on finode, ${person.name}: $link")
                }
                context.startActivity(Intent.createChooser(send, "Send the link"))
            }
        } else {
            if (person.link?.state == "invited") {
                val until = person.link.expiresAt?.take(10)?.let { "; it holds until " + dateChip(it, books.today) } ?: ""
                Text("You invited ${person.name} already$until. A new link replaces that one.", color = t.muted, fontSize = 13.sp)
            }
            SaveButton("Make a link", saving) {
                saving.run { address = api.web(api.makeInvite(person.id).path) }
            }
            if (person.link?.state == "invited") {
                TextButton(onClick = {
                    saving.run {
                        api.cancelInvite(person.id)
                        onDismiss()
                        done("Invite stopped")
                    }
                }, modifier = Modifier.fillMaxWidth()) { Text("Stop the invite", color = t.danger) }
            }
        }
    }
}

/** One entry with a person: its lines, and what can be done with it (edit an opening balance, send a shared bill to a
 * linked person, reverse it), or open it whole. */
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
        SheetData("person-entry-$contactId-$transactionId", load = { api.personEntry(contactId, transactionId) }) { e: PersonEntryView ->
            Text(e.title, color = t.text, fontSize = 18.sp)
            Text(shortDate(e.date, books.today) + " · " + withCurrency(formatMoney(e.amount, books.grouping), books.currency), color = t.muted, fontSize = 14.sp)
            e.notes.forEach { Text(it, color = t.text, fontSize = 14.sp) }
            val buttons = buildList {
                add(GroupButton("Open entry") {
                    onDismiss()
                    open("entry/${e.transactionId}")
                })
                if (e.canEdit) add(GroupButton("Edit") { onEditOpening(e.transactionId) })
                if (e.send == "can_send") {
                    add(GroupButton("Send the bill", primary = true) {
                        saving.run {
                            api.sendBill(contactId, e.transactionId)
                            onDismiss()
                            done("Bill sent")
                        }
                    })
                }
            }
            ConnectedButtons(buttons)
            if (e.send == "sent") Text("Sent to them on finode.", color = t.muted, fontSize = 13.sp)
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
                                api.reverseEntry(contactId, e.transactionId)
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

/** An invite someone sent you: paste their link, then link them with one of your people or a new one, or say no
 * (quietly: they only see their invite run out). Nothing in either person's books changes. */
@Composable
private fun AcceptInviteSheet(api: Api, books: Books, onDismiss: () -> Unit, done: Done) {
    val t = LocalTokens.current
    var pasted by rememberSaveable { mutableStateOf("") }
    var token by rememberSaveable { mutableStateOf<String?>(null) }
    var invite by remember { mutableStateOf<InviteView?>(null) }
    var existing by rememberSaveable { mutableStateOf(true) }
    var contactId by rememberSaveable { mutableStateOf<String?>(null) }
    var name by rememberSaveable { mutableStateOf("") }
    val saving = rememberSaving()
    ActionSheet("Open an invite", onDismiss) {
        val v = invite
        val tk = token
        if (v == null || tk == null) {
            Text("Paste the link someone sent you to link up on finode.", color = t.muted, fontSize = 14.sp)
            FilledField(pasted, { pasted = it }, label = { Text("Invite link") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            SaveButton("Open", saving) {
                val found = inviteToken(pasted)
                if (found == null) {
                    saving.problem = "Paste the whole link"
                    return@SaveButton
                }
                saving.run {
                    val opened = api.openInvite(found)
                    token = found
                    invite = opened
                    existing = opened.people.isNotEmpty()
                    name = opened.inviterName.take(30)
                }
            }
            return@ActionSheet
        }
        val who = v.inviterName
        Text("$who invited you", color = t.text, fontSize = 18.sp)
        Text(
            "Link $who with one of your people on finode, so the two of you can send each other shared bills to accept. Your books " +
                "stay yours: $who sees nothing in them. The invite holds until " + dateChip(v.expiresAt.take(10), books.today) + ".",
            color = t.muted,
            fontSize = 14.sp,
        )
        if (v.people.isNotEmpty()) {
            KindToggle(listOf("yes" to "In your people", "no" to "A new person"), if (existing) "yes" else "no") { existing = it == "yes" }
        }
        if (existing && v.people.isNotEmpty()) {
            val groups = listOf(PickGroup("People", v.people.map { PickOption(it.id, it.name) }))
            PickField("Person", groups, contactId, books) { contactId = it }
        } else {
            FilledField(name, { name = it.take(30) }, label = { Text("Name in your people") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        }
        SaveButton("Link", saving) {
            val useExisting = existing && v.people.isNotEmpty()
            val chosen = contactId
            when {
                useExisting && chosen == null -> saving.problem = "Choose who $who is in your people"
                !useExisting && name.isBlank() -> saving.problem = "Enter a name"
                else -> saving.run {
                    api.acceptInvite(if (useExisting) InviteAnswer(tk, contactId = chosen) else InviteAnswer(tk, name = name.trim()))
                    onDismiss()
                    done("Linked with $who")
                }
            }
        }
        TextButton(onClick = {
            saving.run {
                api.declineInvite(tk)
                onDismiss()
                done("Invite declined")
            }
        }, modifier = Modifier.fillMaxWidth()) { Text("No, thanks") }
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
