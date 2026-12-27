package app.finode.data.books

import app.finode.data.api.AccountUpdate
import app.finode.data.api.CategoryPartBody
import app.finode.data.api.CategoryUpdate
import app.finode.data.api.EntryForm
import app.finode.data.api.EnvelopePartBody
import app.finode.data.api.Forgive
import app.finode.data.api.NewAccount
import app.finode.data.api.NewCategory
import app.finode.data.api.NewEnvelope
import app.finode.data.api.OpeningBalance
import app.finode.data.api.ProfileUpdate
import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonClassDiscriminator

/** Something the person did to their books on this phone, as `POST /api/sync` takes it (docs/developer/reference/sync.md):
 * what they did, not the rows it made. The phone names what is new, so it can be changed again before the server has it. */
@OptIn(ExperimentalSerializationApi::class)
@Serializable
@JsonClassDiscriminator("do")
sealed interface Action {
    /** What this is about: an entry, a move between envelopes, an account, a category, an envelope, a tag or a contact. */
    val id: String

    /** Whether it adds what it is about: until the server has it, nothing there goes by that id. */
    val adds: Boolean get() = false

    /** What else it names: accounts, categories, envelopes, another entry. */
    val names: List<String> get() = emptyList()
}

private val EntryForm.names: List<String>
    get() = rows.flatMap { listOfNotNull(it.choice, it.categoryId) } + envelopes.orEmpty().map { it.envelopeId } + listOfNotNull(relatedId, payeeContact) +
        share?.let { s -> s.contacts.map { it.contactId } + listOfNotNull(s.categoryId, s.accountId) }.orEmpty()

/** An action on an entry that was there before: [basedOn] is the revision of the books the person was looking at. */
sealed interface OnEntry : Action {
    val basedOn: Long
    fun basedOn(revision: Long): OnEntry
}

@Serializable
@SerialName("record")
data class Record(override val id: String, val form: EntryForm) : Action {
    override val adds get() = true
    override val names get() = form.names
}

@Serializable
@SerialName("change")
data class ChangeEntry(override val id: String, @SerialName("based_on") override val basedOn: Long, val form: EntryForm) : OnEntry {
    override val names get() = form.names
    override fun basedOn(revision: Long) = copy(basedOn = revision)
}

@Serializable
@SerialName("delete")
data class DeleteEntry(override val id: String, @SerialName("based_on") override val basedOn: Long) : OnEntry {
    override fun basedOn(revision: Long) = copy(basedOn = revision)
}

@Serializable
@SerialName("categories")
data class SortCategories(
    override val id: String,
    @SerialName("based_on") override val basedOn: Long,
    val parts: List<CategoryPartBody>,
) : OnEntry {
    override val names get() = parts.map { it.categoryId }
    override fun basedOn(revision: Long) = copy(basedOn = revision)
}

@Serializable
@SerialName("envelopes")
data class SortEnvelopes(
    override val id: String,
    @SerialName("based_on") override val basedOn: Long,
    val parts: List<EnvelopePartBody>,
) : OnEntry {
    override val names get() = parts.map { it.envelopeId }
    override fun basedOn(revision: Long) = copy(basedOn = revision)
}

@Serializable
@SerialName("move")
data class MoveMoney(override val id: String, val move: MoveForm) : Action {
    override val adds get() = true
    override val names get() = listOfNotNull(move.from, move.to)
}

/** Money into an envelope (from none: Unallocated), between two, or back (to none). */
@Serializable
data class MoveForm(
    val date: String,
    @SerialName("from_envelope_id") val from: String? = null,
    @SerialName("to_envelope_id") val to: String? = null,
    val amount: String,
    val note: String? = null,
    @SerialName("allow_short") val allowShort: Boolean = false,
)

/** An action on the person's accounts, categories, envelopes and tags themselves. It says only what they changed, and
 * whoever says it last is right, so none of these clashes with what was done elsewhere. */
sealed interface OnBooks : Action

/** A new account, and what is in it on [date]: recorded as the entry [entryId] against Opening Balances, which is made
 * under the name [openingId] when the books have none yet. */
@Serializable
@SerialName("add_account")
data class AddAccount(
    override val id: String,
    val date: String,
    @SerialName("entry_id") val entryId: String,
    @SerialName("opening_id") val openingId: String,
    val account: NewAccount,
) : OnBooks {
    override val adds get() = true
}

/** What [change] says of an account; a balance is what is in it on [date]. */
@Serializable
@SerialName("change_account")
data class ChangeAccount(
    override val id: String,
    val date: String,
    @SerialName("entry_id") val entryId: String,
    @SerialName("opening_id") val openingId: String,
    val change: AccountUpdate,
) : OnBooks

@Serializable
@SerialName("close_account")
data class CloseAccount(override val id: String, val date: String) : OnBooks

@Serializable
@SerialName("reopen_account")
data class ReopenAccount(override val id: String) : OnBooks

@Serializable
@SerialName("delete_account")
data class DeleteAccount(override val id: String) : OnBooks

@Serializable
@SerialName("add_category")
data class AddCategory(override val id: String, val category: NewCategory) : OnBooks {
    override val adds get() = true
}

/** [ownTint]: back to its icon's own colour, since what is null is not sent. */
@Serializable
@SerialName("change_category")
data class ChangeCategory(
    override val id: String,
    val change: CategoryUpdate,
    @SerialName("own_tint") val ownTint: Boolean = false,
) : OnBooks

/** Deletes an unused category, or closes one with history. */
@Serializable
@SerialName("remove_category")
data class RemoveCategory(override val id: String, val date: String) : OnBooks

@Serializable
@SerialName("reopen_category")
data class ReopenCategory(override val id: String) : OnBooks

@Serializable
@SerialName("add_envelope")
data class AddEnvelope(override val id: String, val envelope: NewEnvelope) : OnBooks {
    override val adds get() = true
}

@Serializable
@SerialName("change_envelope")
data class ChangeEnvelope(override val id: String, val change: CategoryUpdate) : OnBooks

/** Deletes an envelope nothing went through, or closes one with history: what is in it goes back to Unallocated, as the
 * move [moveId]. */
@Serializable
@SerialName("remove_envelope")
data class RemoveEnvelope(override val id: String, val date: String, @SerialName("move_id") val moveId: String) : OnBooks

@Serializable
@SerialName("merge_envelope")
data class MergeEnvelope(override val id: String, val into: String) : OnBooks {
    override val names get() = listOf(into)
}

/** Tags go by their names: one made on this phone has another id on the server. */
@Serializable
@SerialName("rename_tag")
data class RenameTag(val tag: String, val name: String) : OnBooks {
    override val id get() = "tag:$tag"
}

@Serializable
@SerialName("delete_tag")
data class DeleteTag(val tag: String) : OnBooks {
    override val id get() = "tag:$tag"
}

/** The person's own settings: their name, the currency, the order of the account types. What is null stays. */
@Serializable
@SerialName("settings")
data class ChangeSettings(val change: ProfileUpdate) : OnBooks {
    override val id get() = "settings"
}

/** An action on someone, or on what is owed between them and the person. Money lent, borrowed and shared is an entry's
 * form ([Record], [ChangeEntry]), and undoing any of it is [DeleteEntry]. */
sealed interface OnContacts : Action

/** Someone new; what they already owed is an [OpenBalance] after it. */
@Serializable
data class NewContact(val name: String, val email: String? = null, val phone: String? = null, val notes: String? = null)

/** What the person changed of someone: an empty detail clears it, null leaves it. */
@Serializable
data class ContactChange(val name: String? = null, val email: String? = null, val phone: String? = null, val notes: String? = null)

@Serializable
@SerialName("add_contact")
data class AddContact(override val id: String, val contact: NewContact) : OnContacts {
    override val adds get() = true
}

@Serializable
@SerialName("change_contact")
data class ChangeContact(override val id: String, val change: ContactChange) : OnContacts

@Serializable
@SerialName("archive_contact")
data class ArchiveContact(override val id: String) : OnContacts

@Serializable
@SerialName("restore_contact")
data class RestoreContact(override val id: String) : OnContacts

/** Deletes someone nothing was ever done with, or archives them. */
@Serializable
@SerialName("remove_contact")
data class RemoveContact(override val id: String) : OnContacts

/** What was owed before finode, as the entry [id] ([openingId]: see [AddAccount]). */
@Serializable
@SerialName("open_balance")
data class OpenBalance(
    override val id: String,
    @SerialName("contact_id") val contactId: String,
    @SerialName("opening_id") val openingId: String,
    val opening: OpeningBalance,
) : OnContacts {
    override val adds get() = true
    override val names get() = listOf(contactId)
}

@Serializable
data class OpeningChange(val direction: String? = null, val amount: String? = null, val date: String? = null, val description: String? = null)

@Serializable
@SerialName("change_opening")
data class ChangeOpening(override val id: String, @SerialName("based_on") override val basedOn: Long, val change: OpeningChange) : OnContacts, OnEntry {
    override fun basedOn(revision: Long) = copy(basedOn = revision)
}

/** Money that pays back what is owed: `received` when they pay the person, `sent` when the person pays them.
 * Never more than is owed: what is more is recorded as an entry with them. */
@Serializable
data class Settlement(
    val direction: String,
    val amount: String,
    val date: String,
    @SerialName("account_id") val accountId: String,
    val description: String? = null,
    val outside: Boolean = false,
)

/** What is owed is paid back, the oldest first, as the entry [id]. */
@Serializable
@SerialName("settle")
data class Settle(override val id: String, @SerialName("contact_id") val contactId: String, val settlement: Settlement) : OnContacts {
    override val adds get() = true
    override val names get() = listOf(contactId, settlement.accountId)
}

/** What is owed is let go, as the entry [id]. */
@Serializable
@SerialName("forgive")
data class LetGo(override val id: String, @SerialName("contact_id") val contactId: String, val forgive: Forgive) : OnContacts {
    override val adds get() = true
    override val names get() = listOfNotNull(contactId, forgive.categoryId)
}
