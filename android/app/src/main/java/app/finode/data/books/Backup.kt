package app.finode.data.books

import java.math.BigDecimal
import java.time.Instant
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json

/** Everything in the books, as finode's backup file (backend/finode/schemas/backup.py says what each part is): one made
 * here restores on the server, and the other way round. */
@Serializable
internal data class Backup(
    val format: String,
    val version: Int,
    @SerialName("exported_at") val exportedAt: String? = null,
    val profile: Settings,
    val accounts: List<Account>,
    val categories: List<Category> = emptyList(),
    val contacts: List<Contact> = emptyList(),
    @SerialName("party_transactions") val dealings: List<Dealing> = emptyList(),
    val obligations: List<Obligation> = emptyList(),
    val settlements: List<Settlement> = emptyList(),
    @SerialName("shared_expenses") val splits: List<Split> = emptyList(),
    val transactions: List<Entry> = emptyList(),
    val envelopes: List<Envelope> = emptyList(),
    @SerialName("credit_envelope_id") val creditDues: String? = null,
    @SerialName("envelope_moves") val moves: List<Move> = emptyList(),
) {
    @Serializable
    data class Settings(
        @SerialName("first_name") val firstName: String? = null,
        @SerialName("last_name") val lastName: String? = null,
        @SerialName("default_currency") val currency: String,
        @SerialName("account_type_order") val typeOrder: List<String>? = null,
    )

    @Serializable
    data class Account(
        val id: String,
        @SerialName("parent_id") val parentId: String? = null,
        val name: String,
        val details: String? = null,
        @SerialName("closed_on") val closedOn: String? = null,
        @SerialName("statement_day") val statementDay: Int? = null,
        @SerialName("due_day") val dueDay: Int? = null,
        @SerialName("bill_rounding") val billRounding: String = "none",
        val type: String? = null,
    )

    @Serializable
    data class Category(
        val id: String,
        val name: String,
        val kind: String,
        @SerialName("closed_on") val closedOn: String? = null,
        val icon: String? = null,
        val tint: String? = null,
    )

    @Serializable
    data class Contact(
        val id: String,
        val name: String,
        val email: String? = null,
        val phone: String? = null,
        val notes: String? = null,
        @SerialName("archived_at") val archivedAt: String? = null,
        @SerialName("receivable_account") val owesYou: String,
        @SerialName("payable_account") val youOwe: String,
        @SerialName("receivable_outside_account") val owesYouOutside: String? = null,
        @SerialName("payable_outside_account") val youOweOutside: String? = null,
    )

    @Serializable
    data class Dealing(val contact: String, val transaction: String, val purpose: String, val direction: String)

    @Serializable
    data class Obligation(
        val id: String,
        val contact: String,
        val transaction: String,
        @SerialName("source_type") val sourceType: String,
        val direction: String,
        val amount: String,
        val outside: Boolean = false,
    )

    @Serializable
    data class Settlement(val obligation: String, val transaction: String, val amount: String)

    @Serializable
    data class Split(
        val id: String,
        val transaction: String? = null,
        val description: String,
        val date: String,
        @SerialName("total_amount") val total: String,
        @SerialName("split_method") val method: String,
        val status: String,
        val shares: List<Share> = emptyList(),
    )

    @Serializable
    data class Share(
        val contact: String? = null,
        @SerialName("is_self") val isSelf: Boolean = false,
        @SerialName("share_amount") val amount: String,
        @SerialName("share_value") val value: String? = null,
    )

    @Serializable
    data class Entry(
        val id: String,
        val date: String,
        val payee: String? = null,
        val comment: String? = null,
        @SerialName("created_via") val createdVia: String? = null,
        @SerialName("updated_via") val updatedVia: String? = null,
        @SerialName("related_id") val relatedId: String? = null,
        val tags: List<String> = emptyList(),
        val source: String? = null,
        val postings: List<Line>,
        val envelopes: List<Part> = emptyList(),
    )

    @Serializable
    data class Line(
        val account: String,
        val side: String,
        val amount: String,
        val category: String? = null,
        @SerialName("posted_on") val postedOn: String? = null,
    )

    /** Above zero spent from the envelope, below zero given back to it. */
    @Serializable
    data class Part(val envelope: String, val amount: String)

    @Serializable
    data class Envelope(val id: String, val name: String, val details: String? = null, @SerialName("closed_on") val closedOn: String? = null)

    /** A side that is null is Unallocated. */
    @Serializable
    data class Move(
        val date: String,
        @SerialName("from_envelope_id") val from: String? = null,
        @SerialName("to_envelope_id") val to: String? = null,
        val amount: String,
        val note: String? = null,
    )

    fun text(): String = json.encodeToString(serializer(), this)

    companion object {
        const val FORMAT = "finode-backup"

        /** The one version this app writes and reads; the server also reads the older ones. */
        const val VERSION = 10

        private val json = Json { ignoreUnknownKeys = true; explicitNulls = false; encodeDefaults = true }

        @Serializable
        private data class Label(val format: String? = null, val version: Int = 0)

        /** @throws Refused for a file that is not a backup, or not of this version. */
        fun read(text: String): Backup = try {
            val label = json.decodeFromString(Label.serializer(), text)
            if (label.format != FORMAT) throw Refused("This is not a finode backup file.")
            if (label.version > VERSION) throw Refused("This backup is from a newer finode. Update the app, then try again.")
            if (label.version < VERSION) throw Refused("This backup is from an older finode, which this app can't read.")
            json.decodeFromString(serializer(), text)
        } catch (_: SerializationException) {
            throw Refused("This is not a finode backup file.")
        }
    }
}

/** The books as a backup file, taken at [now]. */
internal fun Rows.backup(now: Instant): Backup {
    val ledger = Ledger(this)
    val byId = accounts.associateBy { it.id }
    val own = accounts.filter { it.systemKey != null }.mapTo(mutableSetOf()) { it.id }
    val categories = accounts.filter { ledger.isCategory(it) }
    val sorted = categories.mapTo(mutableSetOf()) { it.id }
    val linesOf = lines.sortedWith(compareBy({ !it.debit }, { it.created }, { it.id })).groupBy { it.entryId }
    val tagNames = tags.associate { it.id to it.name }
    val tagsOf = entryTags.groupBy({ it.entryId }, { tagNames.getValue(it.tagId) })
    val finodes = envelopes.filter { it.systemKey != null }.associate { it.id to it.systemKey }
    val legsOf = legs.groupBy { it.moveId }
    val moveOf = moves.filter { it.entryId != null }.associateBy { it.entryId }
    val sharesOf = shares.sortedWith(compareBy({ it.created }, { it.id })).groupBy { it.splitId }
    val contacts = accounts.filter { it.contactId != null }.associateBy({ it.contactId to it.type }, { it.id })

    /** finode's own parents are left out: what is under one is written under its root. */
    fun above(account: AccountRow): String? =
        generateSequence(account.parentId?.let(byId::get)) { it.parentId?.let(byId::get) }.firstOrNull { it.id !in own }?.id

    return Backup(
        format = Backup.FORMAT,
        version = Backup.VERSION,
        exportedAt = now.toString(),
        profile = Backup.Settings(profile.firstName, profile.lastName, profile.currency, ledger.typeOrder),
        accounts = accounts.filter { it.id !in own && it.id !in sorted }.map {
            val outside = it.contactId != null && it.type !in BUDGET_TYPES
            Backup.Account(
                it.id, above(it), if (outside) "${it.name} (outside)" else it.name, it.details, it.closedOn, it.statementDay, it.dueDay,
                it.billRounding, it.type.takeIf { _ -> it.contactId == null },
            )
        },
        categories = categories.map {
            Backup.Category(it.id, it.name, if (ledger.root(it.id) == "Income") "income" else "expense", it.closedOn, it.icon, it.tint)
        },
        contacts = contacts.map {
            fun account(type: String) = contacts[it.id to type]
            Backup.Contact(
                it.id, it.name, it.email, it.phone, it.notes, it.archivedAt,
                owesYou = account("assets.cash")!!,
                youOwe = account("liabilities.cards")!!,
                owesYouOutside = account("assets.investment"),
                youOweOutside = account("liabilities.loan"),
            )
        },
        dealings = dealings.map { Backup.Dealing(it.contactId, it.entryId, it.purpose, it.direction) },
        obligations = ledger.obligations.map {
            Backup.Obligation(it.id, it.contactId, it.entryId, it.sourceType, it.direction, it.amount, it.outside)
        },
        settlements = settlements.map { Backup.Settlement(it.obligationId, it.entryId, it.amount) },
        splits = splits.map { split ->
            Backup.Split(
                split.id, split.entryId, split.description, split.date, split.total, split.method,
                status = if (split.entryId == null) "draft" else "confirmed",
                shares = sharesOf[split.id].orEmpty().map { Backup.Share(it.contactId, it.isSelf, it.amount, it.value) },
            )
        },
        transactions = ledger.entries.map { entry ->
            Backup.Entry(
                entry.id, entry.date, entry.payee, entry.comment, entry.createdVia, entry.updatedVia, entry.relatedId,
                tagsOf[entry.id].orEmpty(), entry.source,
                postings = linesOf[entry.id].orEmpty().map {
                    val category = it.accountId.takeIf(sorted::contains)
                    val account = if (category == null) it.accountId else byId.getValue(category).parentId!!
                    Backup.Line(account, it.side, it.amount, category, it.postedOn)
                },
                envelopes = legsOf[moveOf[entry.id]?.id].orEmpty().filter { it.envelopeId !in finodes }
                    .map { Backup.Part(it.envelopeId, BigDecimal(it.amount).negate().money()) },
            )
        },
        envelopes = envelopes.filter { it.systemKey == null }.map { Backup.Envelope(it.id, it.name, it.details, it.closedOn) },
        creditDues = envelopes.firstOrNull { it.systemKey == "credit" }?.id,
        moves = moves.filter { it.entryId == null }.sortedWith(compareBy({ it.date }, { it.created }, { it.id })).map { move ->
            val (into, out) = legsOf.getValue(move.id).partition { BigDecimal(it.amount).signum() > 0 }
            fun end(leg: LegRow) = leg.envelopeId.takeIf { finodes[it] != "unallocated" }
            Backup.Move(move.date, end(out.first()), end(into.first()), into.first().amount, move.note)
        },
    )
}

/** The books a backup file holds, made anew at [now]. What finode makes itself (its accounts and envelopes, and what each
 * entry moved in the budget) is made again, as the server does.
 *
 * @throws Refused when the file does not hold together. */
internal fun Backup.rows(now: Instant): Rows = try {
    Restoring(this, now).rows()
} catch (_: NoSuchElementException) {
    throw Refused("This backup file is damaged: something in it is missing.")
}

private class Restoring(private val file: Backup, now: Instant) {
    private val at = Changing(Rows(), now, "")
    private var made = 0

    /** Rows keep the order of the file. */
    private fun next() = at.moment(made++)

    fun rows(): Rows {
        val new = newBooks(file.profile.currency)
        val roots = new.accounts.filter { it.parentId == null }.associateBy({ it.name }, { it.id })
        val types = new.accounts.filter { it.systemKey != null }.associateBy({ it.systemKey!! }, { it.id })
        val finodes = new.envelopes.associateBy({ it.systemKey }, { it.id })
        // The ids the file has for what is finode's own.
        val rootOf = file.accounts.filter { it.parentId == null }.associate { it.id to roots.getValue(it.name) }
        val contacts = file.contacts.flatMap { listOfNotNull(it.owesYou, it.youOwe, it.owesYouOutside, it.youOweOutside) }.toSet()

        val contactsUnder = if (file.contacts.isEmpty()) emptyMap() else types.mapValues { (type, id) -> Dealings.contactsParent(type, id) }
        val accounts = new.accounts + contactsUnder.values +
            file.accounts.filter { it.parentId != null && it.id !in contacts }.map {
                AccountRow(
                    it.id, it.name, it.details, parentId = if (it.type == null) rootOf.getValue(it.parentId!!) else types.getValue(it.type),
                    type = it.type, closedOn = it.closedOn, statementDay = it.statementDay, dueDay = it.dueDay, billRounding = it.billRounding,
                )
            } +
            file.categories.map {
                val root = roots.getValue(if (it.kind == "income") "Income" else "Expenses")
                AccountRow(it.id, it.name, parentId = root, closedOn = it.closedOn, icon = it.icon ?: "tag", tint = it.tint)
            } +
            file.contacts.flatMap { contact ->
                mapOf(
                    "assets.cash" to contact.owesYou,
                    "liabilities.cards" to contact.youOwe,
                    "assets.investment" to contact.owesYouOutside,
                    "liabilities.loan" to contact.youOweOutside,
                ).map { (type, id) ->
                    AccountRow(id ?: newId(), contact.name, parentId = contactsUnder.getValue(type).id, type = type, contactId = contact.id)
                }
            }
        val envelopes = new.envelopes + file.envelopes.map { EnvelopeRow(it.id, it.name, it.details, closedOn = it.closedOn) }
        val known = accounts.mapTo(mutableSetOf()) { it.id }
        val held = envelopes.mapTo(mutableSetOf()) { it.id }
        fun account(id: String) = (rootOf[id] ?: id).also { if (it !in known) throw NoSuchElementException() }
        fun envelope(id: String?) = when (id) {
            null -> finodes.getValue("unallocated")
            file.creditDues -> finodes.getValue("credit")
            else -> id.also { if (it !in held) throw NoSuchElementException() }
        }

        val budget = Changing(Rows(accounts = accounts, envelopes = envelopes), Instant.EPOCH, "")
        val tags = file.transactions.flatMap { it.tags }.distinct().associateWith { TagRow(newId(), it) }
        val entries = mutableListOf<EntryRow>()
        val lines = mutableListOf<LineRow>()
        val moves = mutableListOf<MoveRow>()
        val legs = mutableListOf<LegRow>()
        fun moved(move: MoveRow, parts: Map<String, BigDecimal>) {
            if (parts.isEmpty()) return
            moves += move
            legs += parts.map { (id, amount) -> LegRow(newId(), move.id, id, amount.money()) }
        }
        for (entry in file.transactions) {
            entries += EntryRow(entry.id, entry.date, entry.payee, entry.comment, entry.relatedId, entry.createdVia, entry.updatedVia, entry.source, next())
            val own = entry.postings.map { LineRow(newId(), entry.id, account(it.category ?: it.account), it.side, amount(it.amount).money(), it.postedOn, next()) }
            fun total(debit: Boolean) = own.filter { it.debit == debit }.fold(ZERO) { sum, it -> sum + BigDecimal(it.amount) }
            if (own.size < 2 || total(true).compareTo(total(false)) != 0) throw Refused("This backup file is damaged: an entry in it doesn't add up.")
            lines += own
            moved(MoveRow(newId(), entry.id, entry.date, created = next()), budget.legs(own, entry.envelopes.associate { envelope(it.envelope) to amount(it.amount) }))
        }
        for (move in file.moves) {
            val amount = amount(move.amount)
            moved(MoveRow(newId(), null, move.date, move.note, next()), mapOf(envelope(move.from) to amount.negate(), envelope(move.to) to amount))
        }
        val there = entries.mapTo(mutableSetOf()) { it.id }
        val contacts = file.contacts.mapTo(mutableSetOf()) { it.id }
        val owed = file.obligations.mapTo(mutableSetOf()) { it.id }
        fun entry(id: String) = id.also { if (it !in there) throw NoSuchElementException() }
        fun contact(id: String) = id.also { if (it !in contacts) throw NoSuchElementException() }
        return Rows(
            profile = ProfileRow(file.profile.currency, file.profile.firstName, file.profile.lastName, file.profile.typeOrder?.joinToString(",")),
            accounts = accounts,
            entries = entries.map { if (it.relatedId == null || it.relatedId in there) it else it.copy(relatedId = null) },
            lines = lines,
            tags = tags.values.toList(),
            entryTags = file.transactions.flatMap { entry -> entry.tags.distinct().map { EntryTagRow(entry.id, tags.getValue(it).id) } },
            envelopes = envelopes,
            moves = moves,
            legs = legs,
            contacts = file.contacts.map { ContactRow(it.id, it.name, it.email, it.phone, it.notes, it.archivedAt) },
            dealings = file.dealings.map { DealingRow(newId(), contact(it.contact), entry(it.transaction), it.purpose, it.direction, next()) },
            obligations = file.obligations.map {
                ObligationRow(it.id, contact(it.contact), entry(it.transaction), it.sourceType, it.direction, it.outside, amount(it.amount).money(), next())
            },
            settlements = file.settlements.map {
                if (it.obligation !in owed) throw NoSuchElementException()
                SettlementRow(newId(), it.obligation, entry(it.transaction), amount(it.amount).money())
            },
            splits = file.splits.map { SplitRow(it.id, it.transaction?.let(::entry), it.description, it.date, it.total, it.method) },
            shares = file.splits.flatMap { split ->
                split.shares.map { ShareRow(newId(), split.id, it.contact?.let(::contact), it.isSelf, it.amount, it.value, next()) }
            },
        )
    }

    private fun amount(text: String) = text.toBigDecimalOrNull() ?: throw NoSuchElementException()
}
