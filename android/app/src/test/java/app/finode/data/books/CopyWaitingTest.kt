package app.finode.data.books

import app.finode.data.api.ApiError
import app.finode.data.api.AccountUpdate
import app.finode.data.api.CategoryPartBody
import app.finode.data.api.CategoryUpdate
import app.finode.data.api.EntryForm
import app.finode.data.api.EntryRow as FormLine
import app.finode.data.api.EnvelopePartBody
import app.finode.data.api.Forgive
import app.finode.data.api.NewAccount
import app.finode.data.api.NewCategory
import app.finode.data.api.NewEnvelope
import app.finode.data.api.OpeningBalance
import app.finode.data.api.ProfileRead
import app.finode.data.api.ProfileUpdate
import app.finode.data.api.Share
import app.finode.data.api.ShareContact
import app.finode.data.api.SharePreviewAsk
import java.io.File
import java.time.LocalDate
import kotlin.random.Random
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

/** What is done on a phone: there at once, sent once, and never lost or laid over someone else's change. */
class CopyWaitingTest {
    private val example = Json.parseToJsonElement(File(System.getProperty("finode.worked")!!, "household.json").readText()).jsonObject
    private val server = Server(example)
    private val rows = server.rows()

    /** The way to the server: may fail before a change arrives, or after it was made. */
    private class Line(val server: Server) : Feed {
        var cut = false
        var loseAnswer = false
        var unread = false
        /** The server takes only newer versions of the app. */
        var tooOld = false
        /** What the server answers a change it can't read. */
        var unreadable: ApiError? = null
        val sent = mutableListOf<SyncSend>()

        override suspend fun read(epoch: String?, after: Long): SyncPage {
            if (tooOld) throw ApiError("Update finode to go on syncing.", 426, "app-too-old")
            if (cut || unread) throw ApiError("no network", offline = true)
            return server.read(epoch, after)
        }

        override suspend fun send(change: SyncSend): SyncSent {
            if (tooOld) throw ApiError("Update finode to go on syncing.", 426, "app-too-old")
            if (cut) throw ApiError("no network", offline = true)
            unreadable?.let { throw it }
            // As it goes over the wire.
            val text = json.encodeToString(SyncSend.serializer(), change)
            val answer = server.send(json.decodeFromString(SyncSend.serializer(), text))
            sent += change
            if (loseAnswer) throw ApiError("no answer", offline = true)
            return answer
        }

        companion object {
            val json = Json { explicitNulls = false; encodeDefaults = true }
        }
    }

    private inner class Phone {
        val shelf = MemoryShelf()
        val line = Line(server)
        var copy = open()
        var now = 1_788_000_000_000
        private fun open() = Copy(shelf, { LocalDate.parse("2026-09-10") }, { now }, line)

        /** The app is closed and opened again. */
        fun restart() {
            copy = open()
        }

        fun entry(id: String) = copy.pages()!!.entries.entry(id)
        fun make(vararg actions: Action, seen: String? = null) = assertTrue(copy.make(actions.toList(), seen))
        fun sync(): Boolean = runBlocking {
            try {
                copy.sync()
                true
            } catch (_: ApiError) {
                false
            }
        }

        val stuck get() = copy.waiting.value.filter { it.stuck != null }
    }

    private fun phone() = Phone().also { assertTrue(it.sync()) }

    private fun account(name: String) = rows.accounts.first { it.name == name && it.contactId == null && it.systemKey == null }.id
    private fun envelope(name: String) = rows.envelopes.first { it.name == name }.id
    private val hdfc = account("HDFC")
    private val visa = account("Visa")
    private val food = account("Food")

    private fun spent(amount: String, payee: String = "Tea", from: String = hdfc) = EntryForm(
        "expense", "2026-09-10", payee, rows = listOf(FormLine(food, "debit", amount), FormLine(from, "credit", amount)),
    )

    private fun lent(to: String, amount: String) =
        EntryForm("transfer", "2026-09-10", rows = listOf(FormLine(to, "debit", amount), FormLine(hdfc, "credit", amount)))

    /** A bill paid from HDFC and halved with someone. */
    private fun shared(with: String, amount: String) = EntryForm(
        "expense", "2026-09-10", "Dinner", rows = listOf(FormLine(hdfc, "credit", amount)), total = amount,
        share = Share("expense", method = "equal", contacts = listOf(ShareContact(with))),
    )

    private val tea = "11111111-1111-4111-8111-111111111111"

    @Test
    fun `an entry made with no network is on the pages at once and survives the app closing`() {
        val phone = phone()
        phone.line.cut = true
        phone.make(Record(tea, spent("120")))
        phone.make(SortEnvelopes(tea, 0, listOf(EnvelopePartBody(envelope("Shop"), "100"))))
        assertFalse(phone.sync())
        phone.restart()
        assertEquals("Tea", phone.entry(tea)!!.row.title)
        assertEquals(2, phone.copy.waiting.value.size)
        assertNull(server.rows().entries.firstOrNull { it.id == tea })

        phone.line.cut = false
        assertTrue(phone.sync())
        assertEquals(emptyList<Waiting>(), phone.copy.waiting.value)
        assertEquals(emptyList<Waiting>(), phone.shelf.kept)
        assertEquals(phone().entry(tea), phone.entry(tea))
    }

    /** Scrolling down an account, then a delete (2026-12-24): a part kept from before would still list what is gone. */
    @Test
    fun `an account read further down lists nothing deleted and nothing twice`() {
        val phone = phone()
        repeat(60) { i -> phone.make(Record(newId(), spent("10", "Tea $i").copy(date = "2026-09-%02d".format(10 - i / 10)))) }
        fun read(offset: Int = 0, shown: Int = 0) = phone.copy.pages()!!.accounts.account(hdfc, offset, atLeast = shown)!!
        val first = read()
        val second = read(first.nextOffset)
        assertTrue(first.hasMore)
        val shown = first.nextOffset + AccountPages.PAGE
        val both = read(shown = shown)
        assertEquals(first.entries + second.entries, both.entries)
        assertEquals(second.nextOffset to second.hasMore, both.nextOffset to both.hasMore)

        // One from the first part, which moves where that part ends, and one from the part after it.
        val gone = setOf(first.entries[0].id, second.entries[0].id)
        gone.forEach { phone.make(DeleteEntry(it, 0)) }
        val left = read(shown = shown).entries.map { it.id }
        assertEquals(emptySet<String>(), left.toSet() intersect gone)
        assertEquals(left.toSet().size, left.size)
        assertTrue(left.containsAll(both.entries.map { it.id } - gone))

        // The month's list reads as far down the same way.
        val month = phone.copy.pages()!!.lists.transactions("2026-09", limit = shown)
        val ids = month.rows.map { it.id }
        assertTrue(ids.size in shown..month.total)
        assertEquals(emptySet<String>(), ids.toSet() intersect gone)
        assertEquals(ids.toSet().size, ids.size)
    }

    @Test
    fun `a change whose answer was lost is made once`() {
        val phone = phone()
        phone.line.loseAnswer = true
        phone.make(MoveMoney(tea, MoveForm("2026-09-10", to = envelope("Home"), amount = "10")))
        assertFalse(phone.sync())
        phone.line.loseAnswer = false
        assertTrue(phone.sync())
        assertEquals(2, phone.line.sent.size)
        assertEquals(1, server.receipts.size)
        assertEquals(1, server.rows().moves.count { it.id == tea })
    }

    @Test
    fun `what the rules refuse changes nothing on the phone`() {
        val phone = phone()
        val said = assertThrows(Refused::class.java) {
            phone.copy.make(listOf(
                MoveMoney(tea, MoveForm("2026-09-10", to = envelope("Home"), amount = "10")),
                MoveMoney(tea.replace('1', '2'), MoveForm("2026-09-10", to = envelope("Spare"), amount = "10")),
            ))
        }
        assertTrue(said.message!!.contains("closed"))
        assertEquals(emptyList<Waiting>(), phone.copy.waiting.value)
    }

    @Test
    fun `of two changes to an entry the later stands, whichever arrives last, and nobody is asked`() {
        for (mine in listOf(true, false)) {
            val id = if (mine) tea else tea.replace('1', '3')
            val (one, two) = phone() to phone()
            one.make(Record(id, spent("120")))
            one.sync()
            two.sync()
            two.line.cut = true
            two.now += if (mine) 60_000 else 10_000
            two.make(ChangeEntry(id, 0, spent("130", "Mine")))
            two.make(SortCategories(id, 0, listOf(CategoryPartBody(food, "50"))))
            assertEquals("Mine", two.entry(id)!!.row.title)
            one.now += 30_000
            one.make(ChangeEntry(id, 0, spent("140", "Theirs")))
            one.sync()
            two.line.cut = false
            assertTrue(two.sync())
            assertEquals(emptyList<Waiting>(), two.copy.waiting.value)
            assertEquals(if (mine) "Mine" else "Theirs", server.rows().entries.first { it.id == id }.payee)
            assertEquals(if (mine) "Mine" else "Theirs", two.entry(id)!!.row.title)
        }
    }

    @Test
    fun `what an older app asked about is sent for the server to settle`() {
        val phone = phone()
        phone.make(Record(tea, spent("120")))
        phone.line.cut = true
        phone.sync()
        phone.shelf.kept = phone.shelf.kept.map { it.copy(stuck = Stuck()) }
        phone.restart()
        phone.line.cut = false
        assertTrue(phone.sync())
        assertEquals("Tea", server.rows().entries.first { it.id == tea }.payee)
    }

    @Test
    fun `what is changed after seeing the last change stands, whatever the clock says`() {
        val (one, two) = phone() to phone()
        two.make(Record(tea, spent("120")))
        two.make(ChangeEntry(tea, 0, spent("121")))
        val mine = two.copy.seen(tea)
        two.sync()
        two.sync()
        two.make(ChangeEntry(tea, 0, spent("122", "Mine")), seen = mine)
        two.sync()
        assertEquals(emptyList<Waiting>(), two.copy.waiting.value)

        val open = two.copy.seen(tea)
        one.sync()
        one.now += 60_000
        one.make(ChangeEntry(tea, 0, spent("140", "Theirs")))
        one.sync()
        two.sync()
        assertEquals("Theirs", two.entry(tea)!!.row.title)
        two.make(ChangeEntry(tea, 0, spent("130", "Mine")), seen = open)
        two.sync()
        assertEquals("a clock that is behind says nothing about what was not seen", "Theirs", server.rows().entries.first { it.id == tea }.payee)
        two.make(ChangeEntry(tea, 0, spent("130", "Mine")))
        two.sync()
        assertEquals("Mine", server.rows().entries.first { it.id == tea }.payee)
    }

    @Test
    fun `an entry deleted elsewhere is back when it was changed after that`() {
        for (later in listOf(true, false)) {
            val id = if (later) tea else tea.replace('1', '3')
            val (one, two) = phone() to phone()
            one.make(Record(id, spent("120")))
            one.sync()
            two.sync()
            one.now += 30_000
            one.make(DeleteEntry(id, 0))
            one.sync()
            two.now += if (later) 60_000 else 10_000
            two.make(ChangeEntry(id, 0, spent("130", "Mine")))
            two.sync()
            assertEquals(emptyList<Waiting>(), two.copy.waiting.value)
            assertEquals(if (later) "Mine" else null, server.rows().entries.firstOrNull { it.id == id }?.payee)
            assertEquals(if (later) "Mine" else null, two.entry(id)?.row?.title)
        }
    }

    @Test
    fun `erased books keep what was recorded on the phone`() {
        val phone = phone()
        val old = rows.entries.first { it.payee == "DMart" }.id
        phone.line.cut = true
        phone.make(Record(tea, spent("120")), ChangeEntry(tea, 0, spent("121")))
        phone.make(ChangeEntry(old, 0, spent("5000", from = visa)))
        phone.line.cut = false
        server.restart("two")
        assertTrue(phone.sync())
        phone.sync()
        assertEquals(emptyList<Waiting>(), phone.copy.waiting.value)
        assertEquals("121.00", server.rows().lines.first { it.entryId == tea }.amount)
        assertEquals("5000.00", server.rows().lines.first { it.entryId == old }.amount)
    }

    private val axis = "22222222-2222-4222-8222-222222222222"
    private fun bank(name: String, holds: String = "100") = AddAccount(axis, "2026-09-10", newId(), "unused", NewAccount(name, "assets.cash", balance = holds))

    @Test
    fun `an account, a category and an envelope added with no network can be used at once`() {
        val phone = phone()
        val (gym, health) = newId() to newId()
        phone.line.cut = true
        phone.make(bank("Axis"))
        phone.make(AddCategory(gym, NewCategory("Gym", "expense", "dumbbell")))
        phone.make(AddEnvelope(health, NewEnvelope("Health")))
        phone.make(MoveMoney(newId(), MoveForm("2026-09-10", to = health, amount = "50")))
        val form = spent("40", from = axis)
        phone.make(Record(tea, form.copy(rows = form.rows.map { if (it.choice == food) it.copy(choice = gym) else it }, envelopes = listOf(EnvelopePartBody(health, "40")))))
        assertFalse(phone.sync())
        phone.restart()
        assertEquals("60.00", phone.copy.pages()!!.books.account(axis)!!.balance)
        assertEquals("10.00", phone.copy.pages()!!.books.merge(health, envelope("Home"))!!.balanceMoved)

        phone.line.cut = false
        assertTrue(phone.sync())
        assertEquals(emptyList<Waiting>(), phone.copy.waiting.value)
        assertEquals("60.00", phone().copy.pages()!!.books.account(axis)!!.balance)
    }

    /** Someone new, money lent, a bill shared and what is owed settled in part, all before the server has heard of any. */
    @Test
    fun `everything done with a contact works with no network`() {
        val phone = phone()
        val (gita, loan, bill) = listOf(newId(), newId(), newId())
        phone.line.cut = true
        phone.make(AddContact(gita, NewContact("Gita", phone = "98")), OpenBalance(newId(), gita, "unused", OpeningBalance("payable", "30", "2026-09-01")))
        phone.make(Record(loan, lent(gita, "100")))
        phone.make(Record(bill, shared(gita, "50.01")))
        phone.make(Settle(newId(), gita, Settlement("received", "20", "2026-09-10", hdfc)))
        phone.make(ChangeContact(gita, ContactChange("Gita K", phone = "")))
        assertFalse(phone.sync())
        phone.restart()
        fun contact() = phone.copy.pages()!!.contacts.contact(gita)!!
        // 100 lent and 25 of the bill, less the 30 owed to her (evened out) and the 20 she paid back.
        assertEquals("75.00", contact().net)
        assertEquals("Gita K", contact().name)
        assertNull(contact().phone)
        assertEquals("75.00", phone.copy.pages()!!.dealings.forgive(gita, outside = false)!!.owed)
        assertThrows(Refused::class.java) { phone.copy.make(listOf(DeleteEntry(loan, 0))) }
        phone.make(DeleteEntry(bill, 0))
        assertEquals("50.00", contact().net)

        phone.line.cut = false
        assertTrue(phone.sync())
        assertEquals(emptyList<Waiting>(), phone.copy.waiting.value)
        assertEquals("50.00", phone().copy.pages()!!.contacts.contact(gita)!!.net)
    }

    /** A phone that never syncs: books of its own, whole after every start, that ask nothing of the server. */
    @Test
    fun `books that only the phone has need no server`() {
        val phone = Phone()
        phone.line.cut = true
        assertFalse(phone.copy.own)
        assertTrue(phone.copy.begin("USD"))
        assertFalse("there are books already", phone.copy.begin("INR"))
        // As the server makes them for someone new.
        fun told(rows: Rows): Set<List<String?>> {
            val names = rows.accounts.associate { it.id to it.name }
            return (rows.accounts.map { listOf(it.name, it.details, it.parentId?.let(names::get), it.systemKey, it.type) } +
                rows.envelopes.map { listOf(it.name, it.details, it.systemKey) }).toSet()
        }
        val new = workedRows("new-contact")
        assertEquals(told(new), told(Tables.of(phone.shelf.stored!!.rows).rows()))

        val (gita, food, bill) = listOf(newId(), newId(), newId())
        fun open() = phone.copy.pages()!!
        phone.make(bank("Axis"))
        phone.make(AddCategory(food, NewCategory("Food", "expense", "utensils")), AddContact(gita, NewContact("Gita")))
        phone.make(Record(bill, EntryForm(
            "expense", "2026-09-10", "Dinner", rows = listOf(FormLine(food, "debit", "30"), FormLine(axis, "credit", "30")), total = "30",
            share = Share("expense", method = "equal", contacts = listOf(ShareContact(gita))),
        )))
        phone.make(DeleteEntry(bill, 0))
        phone.make(Record(tea, EntryForm("expense", "2026-09-10", "Tea", rows = listOf(FormLine(food, "debit", "40.50"), FormLine(axis, "credit", "40.50")))))
        fun change(change: ProfileUpdate) = phone.make(ChangeSettings(change))
        change(ProfileUpdate(firstName = " Asha ", lastName = "Rao", currency = "EUR"))
        change(ProfileUpdate(lastName = " ", accountTypeOrder = TYPE_NAMES.keys.reversed()))
        assertThrows(Refused::class.java) { change(ProfileUpdate(firstName = "a".repeat(41))) }
        val before = open().accounts.accounts()
        phone.restart()
        assertTrue(phone.sync())
        assertTrue(phone.copy.own)
        assertEquals(before, open().accounts.accounts())
        assertEquals("59.50", open().books.account(axis)!!.balance)
        assertEquals("0.00", open().contacts.contact(gita)!!.net)
        assertEquals(ProfileRead("EUR", "Asha", null, TYPE_NAMES.keys.reversed()), open().profile)
        assertEquals(emptyList<Waiting>(), phone.copy.waiting.value)
        assertEquals(emptyList<SyncSend>(), phone.line.sent)
        assertFalse("nothing of what was deleted stays", phone.shelf.stored!!.rows.any { it.table in setOf("splits", "shares", "obligations", "dealings") })
        assertThrows(Refused::class.java) { phone.make(AddContact(newId(), NewContact("gita"))) }

        // Its backup file opens on another phone, but only over books with nothing in them.
        val file = phone.copy.backup()!!
        assertFalse(phone.copy.restore(file))
        assertFalse(phone().copy.restore(file))
        val other = Phone()
        other.line.cut = true
        assertTrue(other.copy.begin("USD"))
        assertTrue(other.copy.restore(file))
        other.restart()
        assertEquals(before, other.copy.pages()!!.accounts.accounts())
        assertEquals(open().profile, other.copy.pages()!!.profile)
        assertTrue(Phone().copy.restore(file))
        assertTrue(other.copy.sameAs(phone.copy))
        other.make(DeleteEntry(tea, 0))
        assertFalse(other.copy.sameAs(phone.copy))
    }

    /** The name and the order of the types are changed at once, and sent like anything else. */
    @Test
    fun `settings changed without a network are sent later`() {
        val phone = phone()
        phone.line.cut = true
        phone.make(ChangeSettings(ProfileUpdate(firstName = "Asha")))
        assertEquals("Asha", phone.copy.pages()!!.profile.firstName)
        phone.line.cut = false
        assertTrue(phone.sync())
        assertEquals(emptyList<Waiting>(), phone.copy.waiting.value)
        assertEquals("Asha", server.rows().profile.firstName)
    }

    /** Turning sync on takes the account's books whole; turning it off leaves them here, with what was not sent yet. */
    @Test
    fun `sync is turned on and off`() {
        val phone = Phone()
        assertTrue(phone.copy.begin("USD"))
        assertNull(phone.copy.size)
        val passing = Passing()
        val theirs = Copy(passing, { LocalDate.parse("2026-09-10") }, { 1_788_000_000_000 }, phone.line)
        runBlocking { theirs.sync() }
        assertFalse(phone.copy.sameAs(theirs))
        phone.copy.take(passing.stored!!, "asha")
        assertEquals("asha", phone.copy.owner)
        assertEquals(theirs.size, phone.copy.size)
        assertTrue(phone.copy.sameAs(theirs))
        phone.restart()
        phone.make(Record(tea, spent("40")))
        assertTrue(phone.sync())
        assertEquals(1, server.rows().entries.count { it.id == tea })

        phone.line.cut = true
        phone.make(DeleteEntry(tea, 0))
        assertTrue(phone.copy.part())
        phone.line.cut = false
        phone.restart()
        assertTrue(phone.copy.own)
        assertNull(phone.copy.owner)
        assertNull(phone.entry(tea))
        assertTrue(phone.sync())
        assertEquals("the account's stay as they were", 1, server.rows().entries.count { it.id == tea })
        assertEquals(1, phone.line.sent.size)
        assertEquals(theirs.size, phone.copy.size)
    }

    /** What the Add page says of a bill or an income as it is shared: each part, or why it can't be saved yet. */
    @Test
    fun `sharing says each part before anything is saved`() {
        val phone = phone()
        val (gita, bala) = newId() to newId()
        phone.make(AddContact(gita, NewContact("Gita")), AddContact(bala, NewContact("Bala")))
        fun ask(total: String, share: Share) = phone.copy.pages()!!.dealings.share(SharePreviewAsk(total, "2026-09-10", "", share))
        val both = listOf(ShareContact(gita), ShareContact(bala))
        val bill = ask("100", Share("expense", method = "equal", contacts = both)).expense!!
        assertEquals(listOf("You" to "33.34", "Gita" to "33.33", "Bala" to "33.33"), bill.shares.map { it.name to it.shareAmount })
        assertEquals("66.66", bill.othersOwe)
        val income = ask("900", Share("income", accountId = hdfc, contacts = listOf(ShareContact(gita, theirs = "200"), ShareContact(bala, received = "300")))).income!!
        assertEquals("700.00", income.yourIncome)
        assertEquals(listOf("Gita" to "200.00"), income.theirs.map { it.name to it.amount })
        assertEquals(listOf("Bala" to "300.00"), income.receivedBy.map { it.name to it.amount })
        fun why(total: String, share: Share) = assertThrows(Refused::class.java) { ask(total, share) }.message
        assertEquals("choose who shares it!", why("100", Share("expense", method = "equal", contacts = emptyList())))
        val typed = listOf(ShareContact(gita, "50"))
        assertEquals("the percentages add up to 90, not 100!", why("100", Share("expense", method = "percentage", selfValue = "40", contacts = typed)))
    }

    /** Its name was taken on the web meanwhile: what was spent from it is not sent on its own, to be refused for want of the
     * account, but waits for the person's choice too. */
    @Test
    fun `what was done with an account that could not be added waits with it`() {
        val phone = phone()
        phone.line.cut = true
        phone.make(bank("Axis"))
        phone.make(Record(tea, spent("40", from = axis)))
        phone.make(SortCategories(tea, 0, listOf(CategoryPartBody(food, "10"))))
        phone.make(Record(newId(), spent("5", "Apart")))
        server.make(AddAccount(newId(), "2026-09-10", newId(), "unused", NewAccount("axis", "assets.cash")))
        phone.line.cut = false
        assertTrue(phone.sync())
        assertEquals(listOf(axis), phone.stuck.map { it.action.id })
        assertEquals(3, phone.copy.waiting.value.size)
        assertNull(phone.entry(tea))
        assertEquals(1, server.rows().entries.count { it.payee == "Apart" })

        // The other one goes by another name: trying again brings everything along.
        server.make(ChangeAccount(server.rows().accounts.first { it.name == "axis" }.id, "2026-09-10", newId(), "unused", AccountUpdate("Old Axis")))
        phone.copy.again(phone.stuck.single().key)
        assertTrue(phone.sync())
        assertEquals(emptyList<Waiting>(), phone.copy.waiting.value)
        assertEquals("60.00", phone.copy.pages()!!.books.account(axis)!!.balance)
    }

    @Test
    fun `a change that touches many entries is no clash with one's own next change to them`() {
        val phone = phone()
        phone.make(Record(tea, spent("120").copy(tags = listOf("trip"), envelopes = listOf(EnvelopePartBody(envelope("Shop"), "100")))))
        phone.sync()
        for (sentBetween in listOf(false, true)) {
            phone.line.cut = !sentBetween
            if (sentBetween) phone.make(RenameTag("goa", "trip")) else phone.make(MergeEnvelope(envelope("Shop"), envelope("Home")), RenameTag("trip", "goa"))
            val open = phone.copy.seen(tea)
            // Sent, but not read back when the change is made.
            if (sentBetween) phone.line.unread = true
            phone.sync()
            phone.line.unread = false
            phone.make(ChangeEntry(tea, 0, spent("130").copy(tags = listOf("goa"))), seen = open)
            phone.line.cut = false
            assertTrue(phone.sync())
            assertEquals("$sentBetween", emptyList<Waiting>(), phone.copy.waiting.value)
        }
        assertEquals("130.00", server.rows().lines.first { it.entryId == tea }.amount)
    }

    @Test
    fun `what is let go with a contact who could not be added waits with them`() {
        val phone = phone()
        val gita = newId()
        phone.line.cut = true
        phone.make(AddContact(gita, NewContact("Gita")), OpenBalance(newId(), gita, "unused", OpeningBalance("receivable", "30", "2026-09-01")))
        val gone = newId()
        phone.make(LetGo(gone, gita, Forgive("receivable", "30", food, "2026-09-10")))
        server.make(AddContact(newId(), NewContact("gita")))
        phone.line.cut = false
        assertTrue(phone.sync())
        assertEquals(listOf(gita), phone.stuck.map { it.action.id })
        assertEquals(3, phone.copy.waiting.value.size)
        assertNull(phone.entry(gone))
    }

    @Test
    fun `a change the server can't read is the person's to decide on, and any other trouble waits`() {
        val phone = phone()
        phone.line.unreadable = ApiError("Busy.", 503)
        phone.make(Record(tea, spent("120")))
        assertFalse(phone.sync())
        assertEquals(emptyList<Waiting>(), phone.stuck)
        phone.line.unreadable = ApiError("Please check what you entered.", 422)
        assertTrue(phone.sync())
        assertEquals("Please check what you entered.", phone.stuck.single().stuck!!.reason)
    }

    @Test
    fun `a tag deleted here counts for what an entry was seen with`() {
        val phone = phone()
        phone.make(Record(tea, spent("120").copy(tags = listOf("trip"))))
        val before = phone.copy.seen(tea)
        phone.line.cut = true
        phone.make(DeleteTag("trip"))
        assertFalse(before == phone.copy.seen(tea))
        assertEquals("tag:trip", phone.copy.waiting.value.last().action.id)
        assertEquals(emptyList<String>(), phone.entry(tea)!!.tags)
    }

    /** An app too old for the server goes on as with no network: pages open, and what is done waits, never stuck. */
    @Test
    fun `an app too old to sync loses nothing`() {
        val phone = phone()
        phone.line.tooOld = true
        phone.make(Record(tea, spent("120")))
        runBlocking { phone.copy.freshen() }
        assertEquals(listOf(null), phone.copy.waiting.value.map { it.stuck })
        assertNull(server.rows().entries.firstOrNull { it.id == tea })
        phone.line.tooOld = false // updated
        assertTrue(phone.sync())
        assertEquals(emptyList<Waiting>(), phone.copy.waiting.value)
        assertEquals("120.00", server.rows().lines.first { it.entryId == tea }.amount)
    }

    @Test
    fun `what was deleted elsewhere has nothing left to change, and deleting it too is no trouble`() {
        val (one, two) = phone() to phone()
        val (spare, home) = envelope("Spare") to envelope("Home")
        one.make(AddCategory(tea, NewCategory("Gym", "expense", "dumbbell")))
        one.sync()
        two.sync()
        two.line.cut = true
        two.make(ChangeCategory(tea, CategoryUpdate("Fitness")), MergeEnvelope(home, envelope("Shop")))
        one.make(RemoveCategory(tea, "2026-09-10"), MergeEnvelope(home, envelope("Shop")))
        one.sync()
        two.line.cut = false
        two.sync()
        assertEquals(emptyList<Waiting>(), two.copy.waiting.value)
        assertEquals(listOf(false, true), listOf(home, spare).map { id -> server.rows().envelopes.any { it.id == id } })
    }

    @Test
    fun `a file that does not open for a while loses nothing`() {
        val phone = phone()
        phone.line.cut = true
        phone.make(Record(tea, spent("120")))
        phone.line.cut = false
        phone.shelf.shut = true
        phone.restart()
        assertTrue(phone.sync())
        assertNull(phone.copy.pages())
        phone.shelf.shut = false
        assertEquals("Tea", phone.entry(tea)!!.row.title)
        phone.sync()
        assertEquals(1, server.rows().entries.count { it.id == tea })
    }

    @Test
    fun `a copy thrown away does not take what waits with it`() {
        val phone = phone()
        phone.make(Record(tea, spent("120")))
        phone.shelf.stored = phone.shelf.stored!!.let { s -> Stored(s.mark, s.rows - s.rows.first { it.table == "postings" }) }
        phone.line.cut = true
        phone.restart()
        assertEquals("Tea", phone.entry(tea)!!.row.title)
        phone.line.cut = false
        phone.sync()
        assertEquals(phone().entry(tea), phone.entry(tea))
    }

    /** Two phones and the web on the same books, with the network coming and going and the apps closed in between: in
     * the end all three agree, and every change was made at most once, or something later stands in its place. */
    @Test
    fun `whatever happens the books agree`() {
        for (seed in 1..40) {
            val dice = Random(seed)
            val books = Server(example)
            val phones = List(2) { PhoneOn(books) }
            val entries = mutableListOf<String>()
            val envelopes = mutableListOf(envelope("Shop"))
            var made = 0
            var dropped = 0
            val gita = newId()
            books.make(AddContact(gita, NewContact("Gita")))
            fun some(): Action? {
                val id = entries.randomOrNull(dice)
                val amount = "${dice.nextInt(1, 90)}.${dice.nextInt(10, 99)}"
                return when (dice.nextInt(15)) {
                    12 -> Record(newId().also { entries += it }, lent(gita, amount))
                    13 -> Record(newId().also { entries += it }, shared(gita, amount))
                    14 -> Settle(newId().also { entries += it }, gita, Settlement("received", "1", "2026-09-10", hdfc))
                    7 -> AddEnvelope(newId().also { envelopes += it }, NewEnvelope("Envelope $made"))
                    8 -> envelopes.randomOrNull(dice)?.let { MoveMoney(newId(), MoveForm("2026-09-10", to = it, amount = amount)) }
                    9 -> envelopes.randomOrNull(dice)?.let { from -> MergeEnvelope(from, envelopes.random(dice)) }
                    10 -> envelopes.randomOrNull(dice)?.let { ChangeEnvelope(it, CategoryUpdate("Renamed $made")) }
                    11 -> envelopes.randomOrNull(dice)?.let { RemoveEnvelope(it, "2026-09-10", newId()) }
                    0, 1 -> Record(newId().also { entries += it }, spent(amount, "New $made", if (dice.nextBoolean()) hdfc else visa))
                    2 -> id?.let { ChangeEntry(it, 0, spent(amount, "Changed $made", if (dice.nextBoolean()) hdfc else visa)) }
                    3 -> id?.let { DeleteEntry(it, 0) }
                    4 -> id?.let { SortEnvelopes(it, 0, listOf(EnvelopePartBody(envelope("Shop"), amount))) }
                    5 -> id?.let { SortCategories(it, 0, listOf(CategoryPartBody(food, "1"))) }
                    else -> MoveMoney(newId(), MoveForm("2026-09-10", to = envelope("Home"), amount = amount))
                }
            }
            repeat(60) {
                val phone = phones.random(dice)
                when (dice.nextInt(8)) {
                    0, 1, 2 -> some()?.let { if (phone.tryMake(it)) made++ }
                    3 -> some()?.let { runCatching { books.make(it) } }
                    4 -> phone.line.cut = dice.nextBoolean()
                    5 -> phone.line.loseAnswer = dice.nextInt(3) == 0
                    6 -> phone.restart()
                    else -> phone.sync()
                }
                phone.stuck().randomOrNull(dice)?.takeIf { dice.nextInt(3) == 0 }?.let {
                    val before = phone.copy.waiting.value.size
                    if (dice.nextBoolean()) phone.copy.again(it.key)
                    else phone.copy.giveUp(it.key).also { dropped += before - phone.copy.waiting.value.size }
                }
            }
            for (phone in phones) {
                phone.line.cut = false
                phone.line.loseAnswer = false
                repeat(20) {
                    phone.sync()
                    phone.stuck().firstOrNull()?.let {
                        val before = phone.copy.waiting.value.size
                        phone.copy.giveUp(it.key)
                        dropped += before - phone.copy.waiting.value.size
                    }
                }
                assertEquals("seed $seed", emptyList<Waiting>(), phone.copy.waiting.value)
            }
            phones.forEach { it.sync() }
            val fresh = PhoneOn(books).also { it.sync() }
            for (phone in phones) {
                assertEquals("seed $seed", fresh.stored(), phone.stored())
                assertEquals("seed $seed", fresh.copy.pages()!!.accounts.accounts(), phone.copy.pages()!!.accounts.accounts())
                assertEquals("seed $seed", fresh.copy.pages()!!.lists.transactions(), phone.copy.pages()!!.lists.transactions())
            }
            val superseded = phones.sumOf { it.superseded }
            assertTrue("seed $seed", books.receipts.size + books.overtaken.size + dropped + superseded >= made)
            assertTrue("seed $seed: nothing was made twice", books.receipts.size <= made)
        }
    }

    /** A phone on its own books, for the random histories. */
    private inner class PhoneOn(books: Server) {
        val shelf = MemoryShelf()
        val line = Line(books)
        var copy = open()
        var superseded = 0
        private val clock = Random(1)
        private fun open() = Copy(shelf, { LocalDate.parse("2026-09-10") }, { 1_788_000_000_000 + 1000 * clock.nextLong(100) }, line)
        fun restart() {
            copy = open()
            copy.pages()
        }

        fun sync() = runBlocking { runCatching { copy.sync() } }.isSuccess
        fun stuck() = copy.waiting.value.filter { it.stuck != null }
        fun tryMake(action: Action): Boolean {
            val before = copy.waiting.value.size
            val made = try {
                copy.make(listOf(action))
            } catch (_: Refused) {
                false
            }
            if (made) superseded += before + 1 - copy.waiting.value.size
            return made
        }

        fun stored() = shelf.stored!!.rows.toSet()
    }
}
