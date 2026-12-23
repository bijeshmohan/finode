package app.finode.books

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import java.math.BigDecimal
import java.util.concurrent.ConcurrentHashMap

/** The rows of the person's books as the server's change feed gives them (docs/developer/reference/sync.md), one class
 * a table. Days are "YYYY-MM-DD" and moments UTC to the microsecond, so both sort as text. */
@Serializable
data class ProfileRow(
    val currency: String = "INR",
    @SerialName("first_name") val firstName: String? = null,
    @SerialName("last_name") val lastName: String? = null,
    @SerialName("account_type_order") val accountTypeOrder: String? = null,
)

@Serializable
data class AccountRow(
    val id: String,
    val name: String,
    val details: String? = null,
    @SerialName("parent_id") val parentId: String? = null,
    val type: String? = null,
    @SerialName("system_key") val systemKey: String? = null,
    @SerialName("closed_on") val closedOn: String? = null,
    @SerialName("statement_day") val statementDay: Int? = null,
    @SerialName("due_day") val dueDay: Int? = null,
    @SerialName("bill_rounding") val billRounding: String = "none",
    val pinned: Boolean = false,
    @SerialName("contact_id") val contactId: String? = null,
    val icon: String? = null,
    val tint: String? = null,
)

@Serializable
data class EntryRow(
    val id: String,
    val date: String,
    val payee: String? = null,
    val comment: String? = null,
    @SerialName("related_id") val relatedId: String? = null,
    @SerialName("created_via") val createdVia: String? = null,
    @SerialName("updated_via") val updatedVia: String? = null,
    val source: String? = null,
    val created: String,
)

@Serializable
data class LineRow(
    val id: String,
    @SerialName("transaction_id") val entryId: String,
    @SerialName("account_id") val accountId: String,
    val side: String,
    val amount: String,
    @SerialName("posted_on") val postedOn: String? = null,
    val created: String,
) {
    val debit: Boolean get() = side == "debit"
}

@Serializable
data class TagRow(val id: String, val name: String)

@Serializable
data class EntryTagRow(@SerialName("transaction_id") val entryId: String, @SerialName("tag_id") val tagId: String)

@Serializable
data class LegRow(val id: String, @SerialName("move_id") val moveId: String, @SerialName("envelope_id") val envelopeId: String, val amount: String)

/** Everything the pages read, at one revision. */
data class Rows(
    val profile: ProfileRow = ProfileRow(),
    val accounts: List<AccountRow> = emptyList(),
    val entries: List<EntryRow> = emptyList(),
    val lines: List<LineRow> = emptyList(),
    val tags: List<TagRow> = emptyList(),
    val entryTags: List<EntryTagRow> = emptyList(),
)

val ZERO: BigDecimal = BigDecimal("0.00")

/** A line of an entry with its amount read once. */
class Line(val row: LineRow, val entry: EntryRow) {
    val amount: BigDecimal = BigDecimal(row.amount)
    val accountId: String get() = row.accountId
    val debit: Boolean get() = row.debit

    /** The day the account posts it: a card bills by this, everything else by the entry's own date. */
    val posted: String get() = row.postedOn ?: entry.date
}

/** The person's books in memory, never changed once made: a sync makes new ones. The pages are worked out from here by
 * the same rules as the server's (backend/finode/services), and backend/tests/worked holds both to the same answers. */
class Ledger(rows: Rows) {
    val profile: ProfileRow = rows.profile
    val accounts: Map<String, AccountRow> = rows.accounts.associateBy { it.id }
    val children: Map<String, List<AccountRow>> = rows.accounts.filter { it.parentId != null }.groupBy { it.parentId!! }

    /** Oldest first: by day, then by when it was recorded. */
    val entries: List<EntryRow> = rows.entries.sortedWith(compareBy({ it.date }, { it.created }, { it.id }))
    val entriesById: Map<String, EntryRow> = entries.associateBy { it.id }

    private val lines: List<Line> = rows.lines
        .sortedWith(compareBy({ it.created }, { it.id }))
        .mapNotNull { line -> entriesById[line.entryId]?.let { Line(line, it) } }
    private val byEntry: Map<String, List<Line>> = lines.groupBy { it.row.entryId }
    private val byAccount: Map<String, List<Line>> = lines.groupBy { it.accountId }

    private val tagNames: Map<String, String> = rows.tags.associate { it.id to it.name }
    private val tagsByEntry: Map<String, List<String>> = rows.entryTags
        .groupBy({ it.entryId }, { tagNames[it.tagId] })
        .mapValues { (_, names) -> names.filterNotNull().sorted() }

    fun linesOf(entryId: String): List<Line> = byEntry[entryId].orEmpty()
    fun linesOn(accountId: String): List<Line> = byAccount[accountId].orEmpty()
    fun tagsOf(entryId: String): List<String> = tagsByEntry[entryId].orEmpty()

    private val roots: Map<String, String> = rows.accounts.associate { it.id to rootName(it) }

    private fun rootName(account: AccountRow): String {
        var current = account
        while (true) current = current.parentId?.let { accounts[it] } ?: return current.name
    }

    /** The name of the account's top-level account: Assets, Liabilities, Equity, Income or Expenses. */
    fun root(accountId: String): String? = roots[accountId]

    /** A line on Expenses or Income: spending or earning, on a category or on none yet. */
    fun isCategoryLine(line: Line): Boolean = root(line.accountId) in CATEGORY_ROOTS

    /** The category a line is on: null on the root itself (not sorted yet), and on any other account. */
    fun categoryOf(line: Line): AccountRow? =
        accounts[line.accountId]?.takeIf { it.parentId != null && isCategoryLine(line) }

    fun isCategory(account: AccountRow): Boolean = account.parentId != null && root(account.id) in CATEGORY_ROOTS

    val openingBalances: String? =
        rows.accounts.firstOrNull { it.name == OPENING_BALANCES && root(it.id) == "Equity" }?.id

    /** The account and every account under it. */
    fun subtree(accountId: String): Set<String> {
        val found = linkedSetOf(accountId)
        val waiting = ArrayDeque(listOf(accountId))
        while (waiting.isNotEmpty()) children[waiting.removeFirst()].orEmpty().forEach { if (found.add(it.id)) waiting.add(it.id) }
        return found
    }

    /** Whether the account grows with its debits (what is owned or spent) or its credits (what is owed or earned). */
    fun growsByDebit(accountId: String): Boolean = root(accountId) in setOf("Assets", "Expenses")

    /** Debits less credits on each account itself, up to a day. Kept for the last days asked about. */
    private val debitsByDay = ConcurrentHashMap<String, Map<String, BigDecimal>>()

    private fun debits(today: String): Map<String, BigDecimal> = debitsByDay.getOrPut(today) {
        byAccount.mapValues { (_, on) ->
            on.fold(ZERO) { sum, l -> if (l.entry.date > today) sum else if (l.debit) sum + l.amount else sum - l.amount }
        }
    }

    /** What the account and those under it hold (or, for a liability, owe) on a day. */
    fun balance(accountId: String, today: String): BigDecimal {
        val own = debits(today)
        val sum = subtree(accountId).fold(ZERO) { total, id -> total + (own[id] ?: ZERO) }
        return if (growsByDebit(accountId)) sum else ZERO - sum
    }

    /** Four kinds of account, in the person's own order. */
    val typeOrder: List<String> = profile.accountTypeOrder.orEmpty().split(",")
        .map { LEGACY_TYPES[it] ?: it }.filter { it in TYPE_NAMES }.distinct()
        .let { saved -> saved + TYPE_NAMES.keys.filter { it !in saved } }
}

const val OPENING_BALANCES = "Opening Balances"

/** What the Expenses and Income roots read as: money not sorted into a category yet. */
const val UNCATEGORISED_NAME = "Uncategorised"
val CATEGORY_ROOTS = setOf("Expenses", "Income")

/** services/account_types.py: the types, whether each is in the budget, its root and its icon. */
val TYPE_NAMES = linkedMapOf(
    "assets.cash" to "Cash",
    "liabilities.cards" to "Credit",
    "assets.investment" to "Reserve",
    "liabilities.loan" to "Loan",
)
val TYPE_ICONS = mapOf(
    "assets.cash" to "banknote",
    "liabilities.cards" to "credit-card",
    "assets.investment" to "trending-up",
    "liabilities.loan" to "landmark",
)
val BUDGET_TYPES = setOf("assets.cash", "liabilities.cards")
private val LEGACY_TYPES = mapOf("assets.bank" to "assets.cash", "assets.wallet" to "assets.cash")
val CONTACT_PARENTS = TYPE_NAMES.keys.map { "$it.contacts" }.toSet()

fun owes(type: String): Boolean = type.startsWith("liabilities.")
