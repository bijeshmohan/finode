package app.finode.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// The parts of the JSON API (frontend/openapi.json, docs/developer/api.md) this app reads and sends. Amounts are
// strings end to end, never Double. Unknown fields are ignored, so the server can add to a view without breaking the app.

@Serializable
data class TokenPair(
    @SerialName("access_token") val accessToken: String,
    @SerialName("refresh_token") val refreshToken: String,
    @SerialName("expires_in") val expiresIn: Int,
)

@Serializable
data class SignInBody(val email: String, val password: String)

@Serializable
data class AuthOptions(
    @SerialName("signup_enabled") val signupEnabled: Boolean = false,
    @SerialName("reset_enabled") val resetEnabled: Boolean = false,
    @SerialName("test_notice") val testNotice: Boolean = false,
)

@Serializable
data class SignUpBody(
    val email: String,
    val password: String,
    @SerialName("confirm_password") val confirmPassword: String,
    @SerialName("invite_code") val inviteCode: String,
    val accept: Boolean,
)

@Serializable
data class TokenSignUpResult(@SerialName("signed_in") val signedIn: Boolean, val session: TokenPair? = null)

@Serializable
data class RefreshBody(@SerialName("refresh_token") val refreshToken: String)

@Serializable
data class SessionRead(val email: String? = null, val today: String)

@Serializable
data class ProfileRead(
    @SerialName("default_currency") val currency: String? = null,
    @SerialName("first_name") val firstName: String? = null,
    @SerialName("last_name") val lastName: String? = null,
    @SerialName("account_type_order") val accountTypeOrder: List<String> = emptyList(),
)

/** A change to the profile: only what is set is sent (a blank name clears it). */
@Serializable
data class ProfileUpdate(
    @SerialName("first_name") val firstName: String? = null,
    @SerialName("last_name") val lastName: String? = null,
    @SerialName("default_currency") val currency: String? = null,
    @SerialName("account_type_order") val accountTypeOrder: List<String>? = null,
)

@Serializable
data class CurrencyRead(val code: String, val name: String, val decimals: Int, val symbol: String? = null)

@Serializable
data class Glance(
    @SerialName("has_budget") val hasBudget: Boolean,
    val left: String,
    val spent: String,
    val of: String,
    val percent: Int,
    val pace: Int? = null,
)

@Serializable
data class Step(val key: String, val title: String, val done: Boolean, val hint: String? = null)

@Serializable
data class HomeView(
    val greeting: String,
    val month: String,
    @SerialName("is_current") val isCurrent: Boolean,
    val spent: String,
    val glance: Glance,
    val steps: List<Step>? = null,
    @SerialName("steps_done") val stepsDone: Int = 0,
    @SerialName("steps_total") val stepsTotal: Int = 0,
    // Home's tiles (2026-12-13: the blend of directions A and B); defaults, so a Home saved for offline use before
    // them still opens.
    @SerialName("days_left") val daysLeft: Int = 0,
    @SerialName("per_day") val perDay: String? = null,
    val pace: HomePace? = null,
    val soon: HomeSoon? = null,
    val where: List<HomeShare> = emptyList(),
    val watch: List<HomeWatch> = emptyList(),
    val insight: HomeInsight? = null,
    val worth: HomeWorth? = null,
)

/** The pace chart: what was spent by the end of each day, in thousandths of the chart's height (the server scales them). */
@Serializable
data class HomePace(
    @SerialName("this_month") val thisMonth: List<Int>,
    @SerialName("last_month") val lastMonth: List<Int>,
    val budget: Int? = null,
    @SerialName("last_month_name") val lastMonthName: String,
    @SerialName("last_by_now") val lastByNow: String,
    @SerialName("versus_last") val versusLast: String,
)

/** A row of Next 7 days: an entry dated ahead, a rule's next time, or a card's bill. */
@Serializable
data class HomeSoonRow(
    val date: String,
    val title: String,
    val amount: String,
    val kind: String,
    val icon: String,
    val tint: String? = null,
    val line: List<LinePart> = emptyList(),
    val bill: Boolean = false,
    @SerialName("account_id") val accountId: String? = null,
)

@Serializable
data class HomeSoon(
    val rows: List<HomeSoonRow>,
    @SerialName("going_out") val goingOut: String,
    @SerialName("cash_after") val cashAfter: String,
)

/** A part of Where it went (Other has no id); [part] is its share in thousandths. */
@Serializable
data class HomeShare(
    @SerialName("category_id") val categoryId: String? = null,
    val name: String,
    val icon: String,
    val tint: String? = null,
    val amount: String,
    val part: Int,
)

/** A category worth a look: overspent ([left] below zero) or nearly out. */
@Serializable
data class HomeWatch(
    @SerialName("category_id") val categoryId: String,
    val name: String,
    val icon: String,
    val tint: String? = null,
    val spent: String,
    val of: String,
    val left: String,
)

@Serializable
data class HomeInsight(
    @SerialName("category_id") val categoryId: String,
    val name: String,
    val icon: String,
    val tint: String? = null,
    val difference: String,
    val less: Boolean,
    @SerialName("last_month_name") val lastMonthName: String,
)

@Serializable
data class HomeWorth(val total: String, val change: String)

@Serializable
data class LinePart(val joint: String = "", val text: String, val icon: String? = null)

@Serializable
data class TransactionRow(
    val id: String,
    val date: String,
    val title: String,
    val amount: String,
    val kind: String,
    val line: List<LinePart> = emptyList(),
    val icon: String = "",
    /** The colour picked for its category; null: the icon's own (2026-12-13). */
    val tint: String? = null,
)

@Serializable
data class FilterSummary(val count: Int, val total: String? = null, val word: String)

@Serializable
data class TransactionsView(
    val month: String,
    @SerialName("is_current") val isCurrent: Boolean,
    val rows: List<TransactionRow>,
    val total: Int,
    val summary: FilterSummary? = null,
    val upcoming: List<UpcomingRow> = emptyList(),
    @SerialName("upcoming_total") val upcomingTotal: String? = null,
    val applied: List<AppliedFilter> = emptyList(),
    /** What each day spent, for the days with more than one entry (a page holds whole days). */
    val days: List<DayTotal> = emptyList(),
)

/** What a day of a list spent: the figure at the right of its heading. */
@Serializable
data class DayTotal(val date: String, val spent: String)

/** A filter that is set: `key` account, category, merchant or tag; `label` what the line says. */
@Serializable
data class AppliedFilter(val key: String, val label: String, val name: String)

@Serializable
data class FilterChoice(val id: String, val name: String, val sub: String = "")

/** The Filter sheet's choices: accounts, categories and payees (most used first). */
@Serializable
data class FilterOptions(
    val accounts: List<FilterChoice> = emptyList(),
    val categories: List<FilterChoice> = emptyList(),
    val merchants: List<String> = emptyList(),
)

/** The Transactions filters: an account or category id, an exact payee, a tag. */
data class ListFilter(val account: String? = null, val category: String? = null, val merchant: String? = null, val tag: String? = null) {
    val count: Int get() = listOfNotNull(account, category, merchant, tag).size
}

@Serializable
data class PickOption(
    val id: String,
    val label: String,
    val budget: Boolean = false,
    val balance: String? = null,
    val icon: String? = null,
    /** The colour picked for a category; null: its icon's own. */
    val tint: String? = null,
)

@Serializable
data class PickGroup(val title: String, val options: List<PickOption>)

@Serializable
data class EntryFormView(
    val date: String,
    val groups: List<PickGroup>,
    val editing: Boolean = false,
    val kind: String = "expense",
    val total: String? = null,
    val payee: String = "",
    val comment: String = "",
    val tags: List<String> = emptyList(),
    val related: DetailRow? = null,
    @SerialName("payee_person") val payeePerson: PersonRef? = null,
    @SerialName("from_rows") val fromRows: List<FormRow> = emptyList(),
    @SerialName("to_rows") val toRows: List<FormRow> = emptyList(),
    val mode: String = "simple",
    @SerialName("person_page") val personPage: String? = null,
    // Money with a person kept outside the budget (their Outside account).
    val outside: Boolean = false,
)

/** One row of an entry as the Add screen starts it: an account, a category or a person, with its amount. */
@Serializable
data class FormRow(
    val choice: String? = null,
    val amount: String? = null,
    @SerialName("category_id") val categoryId: String? = null,
    @SerialName("posted_on") val postedOn: String? = null,
)

@Serializable
data class EntryRow(
    // An account or a category id; none for the one line of an entry that stays outside the budget (interest added to
    // a loan), which posts to plain Expenses or Income.
    val choice: String?,
    val side: String,
    val amount: String,
    @SerialName("category_id") val categoryId: String? = null,
    // The day the account posts this line, when it is not the entry's own.
    @SerialName("posted_on") val postedOn: String? = null,
)

@Serializable
data class EntryForm(
    val kind: String,
    val date: String,
    val payee: String? = null,
    val comment: String? = null,
    val rows: List<EntryRow> = emptyList(),
    val tags: List<String> = emptyList(),
    @SerialName("related_id") val relatedId: String? = null,
    // The person an expense or an income names after "@": a gift to or from them, nothing owed.
    @SerialName("payee_contact") val payeeContact: String? = null,
    // A bill shared with people: its amount and how it is shared, with no rows.
    val total: String? = null,
    val share: Share? = null,
    // A loan or borrowing with a person kept outside the budget; the person's row then says what it was for when the
    // other side is a Cash or Credit account.
    val outside: Boolean = false,
)

/** A person on a shared bill (`value`: their share by the method) or a shared income (`theirs`: their part). */
@Serializable
data class SharePerson(
    @SerialName("contact_id") val contactId: String,
    val value: String? = null,
    val theirs: String? = null,
    // What they paid of a bill, or received of an income for you.
    val paid: String? = null,
    val received: String? = null,
)

/** A bill (`kind` expense: you paid all of it from `account_id`, shared by `method`) or an income (`kind` income: all
 * of it paid into `account_id`, part of it theirs) shared with people. */
@Serializable
data class Share(
    val kind: String,
    @SerialName("category_id") val categoryId: String,
    @SerialName("account_id") val accountId: String,
    val method: String? = null,
    @SerialName("self_value") val selfValue: String? = null,
    // What you paid of a bill; none is whatever the others did not.
    @SerialName("self_paid") val selfPaid: String? = null,
    val people: List<SharePerson>,
)

@Serializable
data class SharePreviewAsk(val total: String, val date: String, val payee: String, val share: Share)

@Serializable
data class ShareLine(@SerialName("is_self") val isSelf: Boolean, val name: String, @SerialName("share_amount") val shareAmount: String)

@Serializable
data class ExpensePreview(
    @SerialName("user_share") val userShare: String,
    val shares: List<ShareLine> = emptyList(),
    val owed: List<OwedLine> = emptyList(),
    // What of the bill no one has paid yet (negative when the payments are more than the bill).
    val unfunded: String = "0",
)

@Serializable
data class OwedLine(val name: String, val direction: String, val amount: String)

@Serializable
data class IncomePart(val name: String, val amount: String)

@Serializable
data class IncomePreview(
    @SerialName("your_income") val yourIncome: String,
    val theirs: List<IncomePart> = emptyList(),
    @SerialName("received_by") val receivedBy: List<IncomePart> = emptyList(),
)

@Serializable
data class SharePreview(val kind: String, val expense: ExpensePreview? = null, val income: IncomePreview? = null)

@Serializable
data class EntrySaved(@SerialName("transaction_id") val transactionId: String, val recorded: String)

@Serializable
data class AccountCard(
    val id: String,
    val name: String,
    val icon: String? = null,
    val balance: String,
    val owed: Boolean = false,
    val closed: Boolean = false,
    val pinned: Boolean = false,
    /** Cash and Credit are the budget (drawn blue), Reserve and Loan not (grey); null in a copy saved before 2026-12-14. */
    @SerialName("in_budget") val inBudget: Boolean? = null,
)

@Serializable
data class KindRow(
    val type: String,
    val name: String,
    val icon: String = "",
    @SerialName("in_budget") val inBudget: Boolean? = null,
    val total: String,
    val owed: Boolean = false,
    @SerialName("all_closed") val allClosed: Boolean = false,
    val cards: List<AccountCard> = emptyList(),
)

@Serializable
data class AccountsView(
    @SerialName("net_worth") val netWorth: String,
    @SerialName("net_worth_lines") val netWorthLines: List<NetWorthLine> = emptyList(),
    @SerialName("in_accounts") val inAccounts: String,
    @SerialName("owed_on_cards") val owedOnCards: String,
    /** The key under net worth (2026-12-14): the budget's accounts, Reserve and Loan's; null in an older saved copy. */
    @SerialName("in_budget") val inBudget: String? = null,
    @SerialName("outside_budget") val outsideBudget: String? = null,
    val pinned: List<AccountCard> = emptyList(),
    val kinds: List<KindRow> = emptyList(),
    @SerialName("has_closed") val hasClosed: Boolean = false,
)

/** A line of the sum behind net worth: Cash, Reserve, People owe you, less Credit, Loan, You owe people. */
@Serializable
data class NetWorthLine(val key: String, val name: String, val amount: String, val owed: Boolean = false)

@Serializable
data class CategoryRowRead(
    val id: String,
    val name: String,
    val icon: String = "",
    /** The colour picked for its category; null: the icon's own (2026-12-13). */
    val tint: String? = null,
    val details: String? = null,
    @SerialName("built_in") val builtIn: Boolean = false,
)

@Serializable
data class CategoriesView(val tab: String, val rows: List<CategoryRowRead> = emptyList())

@Serializable
data class RegisterRow(
    val id: String,
    val date: String,
    val title: String,
    val sub: String = "",
    val amount: String,
    val balance: String? = null,
    val inflow: Boolean = false,
    val outflow: Boolean = false,
    val icon: String? = null,
    /** The colour picked for its category; null: the icon's own (2026-12-13). */
    val tint: String? = null,
)

@Serializable
data class CardBill(
    val bill: String,
    @SerialName("due_date") val dueDate: String,
    @SerialName("days_to_due") val daysToDue: Int,
    @SerialName("statement_date") val statementDate: String,
    @SerialName("owed_total") val owedTotal: String,
    @SerialName("spent_since") val spentSince: String,
    @SerialName("paid_since") val paidSince: String = "0",
    @SerialName("statement_due") val statementDue: String = "0",
    @SerialName("rounded_by") val roundedBy: String = "0",
)

/** One billing cycle of a card, from the day after a statement to the next statement day (`end`, which names it). */
@Serializable
data class CardCycle(
    val start: String,
    val end: String,
    val current: Boolean,
    @SerialName("latest_statement") val latestStatement: Boolean,
    val spent: String,
    val paid: String,
    @SerialName("statement_balance") val statementBalance: String? = null,
    @SerialName("due_date") val dueDate: String? = null,
    val previous: String? = null,
    val next: String? = null,
    /** Every cycle, newest first, for the cycle menu (empty from a server older than the menu). */
    val cycles: List<CycleChoice> = emptyList(),
)

/** One of a card's cycles as the cycle menu lists it. */
@Serializable
data class CycleChoice(
    val start: String,
    val end: String,
    val current: Boolean,
    val spent: String,
    @SerialName("statement_balance") val statementBalance: String? = null,
)

/** One month of a Cash account: where it started and ended, money in and out. */
@Serializable
data class AccountMonth(
    val month: String,
    val current: Boolean,
    val opening: String,
    val closing: String,
    @SerialName("money_in") val moneyIn: String,
    @SerialName("money_out") val moneyOut: String,
    val next: String? = null,
)

/** An entry dated ahead, as the upcoming card lists it. */
@Serializable
data class UpcomingRow(
    val id: String,
    val date: String,
    val title: String,
    val line: List<LinePart> = emptyList(),
    val amount: String,
    val kind: String,
    val icon: String = "",
    /** The colour picked for its category; null: the icon's own (2026-12-13). */
    val tint: String? = null,
)

@Serializable
data class AccountView(
    val id: String,
    val name: String,
    val icon: String? = null,
    val details: String? = null,
    val badge: String? = null,
    @SerialName("closed_on") val closedOn: String? = null,
    val balance: String,
    @SerialName("balance_after") val balanceAfter: String? = null,
    val sub: String = "",
    val bill: CardBill? = null,
    val cycle: CardCycle? = null,
    val month: AccountMonth? = null,
    @SerialName("bill_soon") val billSoon: Boolean = false,
    @SerialName("can_set_days") val canSetDays: Boolean = false,
    @SerialName("can_pin") val canPin: Boolean = false,
    val pinned: Boolean = false,
    @SerialName("can_edit") val canEdit: Boolean = false,
    val postable: Boolean = false,
    val upcoming: List<UpcomingRow> = emptyList(),
    @SerialName("upcoming_total") val upcomingTotal: String? = null,
    val entries: List<RegisterRow> = emptyList(),
    @SerialName("has_more") val hasMore: Boolean = false,
    @SerialName("next_offset") val nextOffset: Int = 0,
)

@Serializable
data class CategoryBudget(
    val assigned: String = "0",
    val activity: String,
    val available: String,
    val of: String? = null,
    val percent: Int = 0,
    val over: Boolean = false,
)

@Serializable
data class CategoryView(
    val id: String,
    @SerialName("built_in") val builtIn: Boolean = false,
    @SerialName("closed_on") val closedOn: String? = null,
    @SerialName("can_delete") val canDelete: Boolean = false,
    val name: String,
    val icon: String = "",
    /** The colour picked for its category; null: the icon's own (2026-12-13). */
    val tint: String? = null,
    val kind: String,
    val month: String,
    @SerialName("is_current") val isCurrent: Boolean = true,
    val total: String,
    val budget: CategoryBudget? = null,
    val entries: List<RegisterRow> = emptyList(),
)

@Serializable
data class PersonRow(val id: String, val name: String, val net: String, val sub: String = "")

@Serializable
data class PeopleView(
    val label: String,
    val difference: String,
    val waiting: Int = 0,
    val rows: List<PersonRow> = emptyList(),
    // Which people are listed: all, owed (they owe you), owe (you owe them) or archived.
    val show: String = "all",
    val shows: List<ShowChoice> = emptyList(),
    @SerialName("has_archived") val hasArchived: Boolean = false,
    // Whether there is anyone not archived.
    val everyone: Boolean = true,
)

@Serializable
data class ShowChoice(val key: String, val name: String)

@Serializable
data class ActivityRow(
    @SerialName("transaction_id") val transactionId: String,
    val title: String,
    val date: String,
    val sub: String? = null,
    val amount: String,
    val income: Boolean = false,
    // Done with what is owed outside the budget.
    val outside: Boolean = false,
)

@Serializable
data class LinkState(val state: String, @SerialName("expires_at") val expiresAt: String? = null)

@Serializable
data class Proposal(
    val id: String,
    val description: String,
    val share: String,
    val paid: String = "0",
    val owed: String = "0",
    val date: String,
    @SerialName("from_name") val fromName: String,
)

@Serializable
data class PersonView(
    val id: String,
    val name: String,
    val net: String,
    val link: LinkState? = null,
    val activity: List<ActivityRow> = emptyList(),
    val waiting: List<Proposal> = emptyList(),
    val phone: String? = null,
    val email: String? = null,
    val notes: String? = null,
    val archived: Boolean = false,
    val receivable: String = "0",
    val payable: String = "0",
    // What is owed outside the budget (a large loan), and each side on its own (above zero they owe you).
    @SerialName("receivable_outside") val receivableOutside: String = "0",
    @SerialName("payable_outside") val payableOutside: String = "0",
    @SerialName("inside_net") val insideNet: String? = null,
    @SerialName("outside_net") val outsideNet: String? = null,
    val open: List<OpenRow> = emptyList(),
    // How many older entries are not listed.
    @SerialName("more_activity") val moreActivity: Int = 0,
)

/** Something still owed with a person: what it was, what is left of it, and (when part was paid back) of what. */
@Serializable
data class OpenRow(
    @SerialName("transaction_id") val transactionId: String,
    val name: String,
    val date: String,
    val who: String? = null,
    val settled: String? = null,
    val original: String,
    val outstanding: String,
    val receivable: Boolean,
    // Owed outside the budget rather than inside it.
    val outside: Boolean = false,
)

/** One entry with a person, as its sheet shows it: what can be done with it. */
@Serializable
data class PersonEntryView(
    @SerialName("transaction_id") val transactionId: String,
    val title: String,
    val date: String,
    val amount: String,
    val notes: List<String> = emptyList(),
    @SerialName("can_edit") val canEdit: Boolean = false,
    @SerialName("can_reverse") val canReverse: Boolean = false,
    // A bill shared with this person alone, while linked: can_send or sent.
    val send: String? = null,
)

/** A person's details; on a new person, what they already owed (`opening`). Blank details are cleared. */
@Serializable
data class ContactWrite(
    val name: String,
    val phone: String = "",
    val email: String = "",
    val notes: String = "",
    val opening: OpeningBalance? = null,
)

/** What a person already owed before finode: `receivable` they owe you, `payable` you owe them. */
@Serializable
data class OpeningBalance(
    val direction: String,
    val amount: String,
    val date: String,
    val description: String = "",
    // Owed outside the budget: it does not count in Unallocated.
    val outside: Boolean = false,
)

@Serializable
data class OpeningFormView(
    @SerialName("person_name") val personName: String,
    val editing: Boolean = false,
    val direction: String = "receivable",
    val amount: String? = null,
    val date: String,
    val description: String = "",
    // What was already paid back (editing only): the amount can't go below it and the direction can't change.
    val paid: String? = null,
    // Owed outside the budget (chosen when it is made; it stays so).
    val outside: Boolean = false,
)

@Serializable
data class ForgiveFormView(
    @SerialName("person_name") val personName: String,
    // Who owes whom now; none when nothing is owed either way.
    val direction: String? = null,
    val owed: String = "0",
    val date: String,
    val categories: List<PickGroup> = emptyList(),
    // What is owed outside the budget: let go outside it, with no category.
    val outside: Boolean = false,
)

@Serializable
data class Forgive(
    val direction: String,
    val amount: String,
    // None outside the budget, where no category is taken.
    @SerialName("category_id") val categoryId: String?,
    val date: String,
    val description: String? = null,
    val outside: Boolean = false,
)

/** A new one-time invite: `path` is the address to send, on finode's own address. */
@Serializable
data class InviteRead(val token: String, val path: String, @SerialName("expires_at") val expiresAt: String)

@Serializable
data class Unlink(val block: Boolean)

@Serializable
data class ProposalSend(@SerialName("transaction_id") val transactionId: String)

@Serializable
data class ContactDeleted(val outcome: String)

/** An invite someone sent you: who, until when, and your own people it could be linked with. */
@Serializable
data class InviteView(
    @SerialName("inviter_name") val inviterName: String,
    @SerialName("expires_at") val expiresAt: String,
    val people: List<PersonRef> = emptyList(),
)

@Serializable
data class InviteToken(val token: String)

/** Linking the sender with one of your people (`contact_id`) or a new one (`name`): exactly one. */
@Serializable
data class InviteAnswer(val token: String, @SerialName("contact_id") val contactId: String? = null, val name: String? = null)

@Serializable
data class TodoBill(@SerialName("account_id") val accountId: String, val name: String, val bill: String, @SerialName("due_date") val dueDate: String, @SerialName("days_to_due") val daysToDue: Int)

@Serializable
data class TodoRule(val name: String, val error: String)

@Serializable
data class TodoView(@SerialName("card_bills") val cardBills: List<TodoBill> = emptyList(), @SerialName("failing_rules") val failingRules: List<TodoRule> = emptyList(), val count: Int = 0)

@Serializable
data class ComingRow(
    val title: String,
    val amount: String,
    val kind: String,
    val icon: String = "",
    /** The colour picked for its category; null: the icon's own (2026-12-13). */
    val tint: String? = null,
    val line: List<LinePart> = emptyList(),
    @SerialName("transaction_id") val transactionId: String? = null,
)

@Serializable
data class ComingDay(val date: String, val rows: List<ComingRow> = emptyList())

@Serializable
data class ComingUpView(val days: List<ComingDay> = emptyList())

@Serializable
data class DetailLine(val name: String, val amount: String, @SerialName("posted_on") val postedOn: String? = null)

@Serializable
data class DetailRow(
    val id: String,
    val title: String,
    val amount: String,
    val kind: String,
    val date: String,
    val icon: String = "",
    val line: List<LinePart> = emptyList(),
    val recurring: Boolean = false,
)

@Serializable
data class TransactionDetails(
    val row: DetailRow,
    @SerialName("from_label") val fromLabel: String,
    @SerialName("from_lines") val fromLines: List<DetailLine> = emptyList(),
    @SerialName("to_label") val toLabel: String,
    @SerialName("to_lines") val toLines: List<DetailLine> = emptyList(),
    val comment: String? = null,
    val tags: List<String> = emptyList(),
    @SerialName("related_to") val relatedTo: DetailRow? = null,
    val related: List<DetailRow> = emptyList(),
    val person: PersonRef? = null,
    @SerialName("with_names") val withNames: List<String> = emptyList(),
    val source: String? = null,
    @SerialName("added_by") val addedBy: String? = null,
    @SerialName("changed_by") val changedBy: String? = null,
    /** Its two parts (2026-12-20): categories (what the money was for) and envelopes (which part of the budget paid). */
    val categories: CategorySplit? = null,
    val envelopes: EnvelopeSplit? = null,
)

/** How an entry's expense or income is split across categories; [left] still waits on the root. Kind "none": a
 * transfer, which takes no category. */
@Serializable
data class CategorySplit(
    val kind: String,
    val total: String = "0",
    val split: String = "0",
    val left: String = "0",
    val parts: List<CategoryPart> = emptyList(),
    val editable: Boolean = true,
    val reason: String? = null,
)

@Serializable
data class CategoryPart(
    @SerialName("category_id") val categoryId: String,
    val name: String,
    val icon: String = "",
    val tint: String? = null,
    val amount: String,
)

/** How the money an entry moved across the budget's edge is split across envelopes. Direction "out": it left the
 * budget; "in": it came in; "none": nothing crossed. */
@Serializable
data class EnvelopeSplit(
    val direction: String,
    val flow: String = "0",
    val split: String = "0",
    val left: String = "0",
    val parts: List<EnvelopePart> = emptyList(),
)

@Serializable
data class EnvelopePart(
    @SerialName("envelope_id") val envelopeId: String,
    val name: String,
    val icon: String = "",
    val tint: String? = null,
    val amount: String,
)

@Serializable
data class CategoryPartBody(@SerialName("category_id") val categoryId: String, val amount: String)

@Serializable
data class CategorySplitBody(val parts: List<CategoryPartBody>)

@Serializable
data class EnvelopePartBody(@SerialName("envelope_id") val envelopeId: String, val amount: String)

@Serializable
data class EnvelopeSplitBody(val parts: List<EnvelopePartBody>)

/** To sort (2026-12-20): entries not all in envelopes or not all categorised, newest first. */
@Serializable
data class ToSortView(
    val count: Int = 0,
    @SerialName("envelope_total") val envelopeTotal: String = "0",
    val uncategorised: Int = 0,
    val entries: List<ToSortEntry> = emptyList(),
)

@Serializable
data class ToSortEntry(
    val row: TransactionRow,
    @SerialName("envelope_left") val envelopeLeft: String = "0",
    @SerialName("category_left") val categoryLeft: String = "0",
    val kind: String = "none",
)

/** A category as /api/categories/ lists it (the choices of a split). */
@Serializable
data class CategoryRead(
    val id: String,
    val name: String,
    val kind: String,
    val icon: String = "",
    val tint: String? = null,
    @SerialName("system_key") val systemKey: String? = null,
    @SerialName("closed_on") val closedOn: String? = null,
)

/** An envelope's own fields (its form). */
@Serializable
data class EnvelopeInfo(
    val id: String = "",
    val name: String = "",
    val icon: String = "",
    val tint: String? = null,
    val details: String? = null,
    val closed: Boolean = false,
)

@Serializable
data class NewEnvelope(val name: String, val icon: String, val tint: String? = null, val details: String? = null)

@Serializable
data class EnvelopeDeleted(val outcome: String)

@Serializable
data class PersonRef(val id: String, val name: String)

// ---- actions

@Serializable
data class AccountTypeChoice(val key: String, val name: String, val icon: String)

@Serializable
data class AccountFormView(
    val types: List<AccountTypeChoice> = emptyList(),
    val editing: Boolean = false,
    val name: String = "",
    val details: String? = null,
    val balance: String? = null,
    val type: String? = null,
    @SerialName("statement_day") val statementDay: Int? = null,
    @SerialName("due_day") val dueDay: Int? = null,
    @SerialName("bill_rounding") val billRounding: String = "none",
)

/** A change to an account: only what is set is sent. `balance` is recorded as an adjustment. */
@Serializable
data class AccountUpdate(
    val name: String? = null,
    val details: String? = null,
    val balance: String? = null,
    val pinned: Boolean? = null,
    @SerialName("statement_day") val statementDay: Int? = null,
    @SerialName("due_day") val dueDay: Int? = null,
    @SerialName("bill_rounding") val billRounding: String? = null,
)

@Serializable
data class CategoryFormView(
    val editing: Boolean = false,
    val kind: String = "spending",
    val name: String = "",
    val details: String? = null,
    val icon: String? = null,
    @SerialName("icon_fixed") val iconFixed: Boolean = false,
    /** The colour picked (null: the icon's own) and the eight the form offers (2026-12-13). */
    val tint: String? = null,
    val tints: List<String> = listOf("amber", "orange", "rose", "violet", "blue", "cyan", "olive", "slate"),
)

@Serializable
data class CategoryUpdate(
    val name: String? = null,
    val details: String? = null,
    val icon: String? = null,
    /** Sent when [sendsTint], as null too (Api.updateCategory): null goes back to the icon's own colour. */
    val tint: String? = null,
    @kotlinx.serialization.Transient val sendsTint: Boolean = false,
)

@Serializable
data class CategoryDeleted(val outcome: String)

@Serializable
data class NewAccount(
    val name: String,
    val type: String,
    val details: String? = null,
    val balance: String = "0",
    @SerialName("statement_day") val statementDay: Int? = null,
    @SerialName("due_day") val dueDay: Int? = null,
)

/** `kind` is `spending` or `earning`; `icon` one of the category icons. */
@Serializable
data class NewCategory(
    val name: String,
    val kind: String,
    val icon: String,
    val tint: String? = null,
    val details: String? = null,
)

@Serializable
data class ProposalFormView(val proposal: Proposal, val categories: List<PickGroup> = emptyList(), val accounts: List<PickGroup> = emptyList())

@Serializable
data class AcceptBill(
    @SerialName("proposal_id") val proposalId: String,
    @SerialName("category_id") val categoryId: String,
    @SerialName("account_id") val accountId: String? = null,
)

@Serializable
data class DeclineBill(@SerialName("proposal_id") val proposalId: String)

@Serializable
data class Settle(val direction: String, val amount: String, @SerialName("account_id") val accountId: String)

// ---- recurring

@Serializable
data class RuleRow(
    val id: String,
    val title: String,
    val amount: String,
    val schedule: String,
    val status: String,
    @SerialName("next_date") val nextDate: String,
    @SerialName("last_error") val lastError: String? = null,
)

@Serializable
data class RecurringView(val live: List<RuleRow> = emptyList(), val stopped: List<RuleRow> = emptyList())

/** A rule made from the Add screen's rows: `frequency` daily, weekly, monthly or yearly, from `start_date`. */
@Serializable
data class RecurringForm(
    val payee: String = "",
    val comment: String = "",
    val tags: List<String> = emptyList(),
    val rows: List<EntryRow>,
    val frequency: String,
    val every: Int = 1,
    @SerialName("start_date") val startDate: String,
    @SerialName("end_date") val endDate: String? = null,
)

/** One of the schedules a rule can have: `value` monthly, `name` "month" ("Every month", "Every 2 months"). */
@Serializable
data class FrequencyChoice(val value: String, val name: String)

/** Where the recurring form starts: a blank rule (an expense, monthly, from today) or a rule's rows and schedule, and
 * for a rule being edited where it stands. */
@Serializable
data class RecurringFormView(
    val editing: Boolean = false,
    val kind: String = "expense",
    val total: String? = null,
    val payee: String = "",
    val comment: String = "",
    val tags: List<String> = emptyList(),
    @SerialName("from_rows") val fromRows: List<FormRow> = emptyList(),
    @SerialName("to_rows") val toRows: List<FormRow> = emptyList(),
    val groups: List<PickGroup> = emptyList(),
    val frequency: String = "monthly",
    val every: Int = 1,
    @SerialName("start_date") val startDate: String,
    @SerialName("end_date") val endDate: String? = null,
    val frequencies: List<FrequencyChoice> = emptyList(),
    val status: String? = null,
    val schedule: String? = null,
    @SerialName("next_date") val nextDate: String? = null,
    @SerialName("last_date") val lastDate: String? = null,
    @SerialName("skipped_date") val skippedDate: String? = null,
    @SerialName("last_error") val lastError: String? = null,
) {
    /** The rule's rows as the Add screen starts from them. */
    fun asEntryForm() = EntryFormView(
        date = startDate,
        groups = groups,
        editing = editing,
        kind = kind,
        total = total,
        payee = payee,
        comment = comment,
        tags = tags,
        fromRows = fromRows,
        toRows = toRows,
    )
}

// ---- tags

@Serializable
data class TagRead(val tag: String, val uses: Int, @SerialName("last_used") val lastUsed: String)

@Serializable
data class TagRename(val name: String)

// ---- import and restore: what a file would do (dry run) or did; errors mean nothing is saved

@Serializable
data class ImportSummary(
    val errors: List<String> = emptyList(),
    val warnings: List<String> = emptyList(),
    @SerialName("new_accounts") val newAccounts: List<String> = emptyList(),
    @SerialName("new_categories") val newCategories: List<String> = emptyList(),
    val transactions: Int = 0,
    @SerialName("date_from") val dateFrom: String? = null,
    @SerialName("date_to") val dateTo: String? = null,
)

@Serializable
data class RestoreSummary(
    val errors: List<String> = emptyList(),
    val accounts: Int = 0,
    val categories: Int = 0,
    val contacts: Int = 0,
    val transactions: Int = 0,
    val recurring: Int = 0,
    val tags: Int = 0,
    @SerialName("date_from") val dateFrom: String? = null,
)

// ---- payee chips

@Serializable
data class PayeeSuggestions(val names: List<String> = emptyList(), val people: List<PersonRef> = emptyList())

// ---------------------------------------------------------------- Envelopes

/** One envelope (classic envelopes, docs/developer/envelopes.md): a spending category seen as an account outside the
 * ledger. What is in it now, its last fill or spend for the second line, and how far its bar runs (what is left of the
 * last fill, 0 to 100; null when never filled). */
@Serializable
data class EnvelopeRowRead(
    @SerialName("envelope_id") val envelopeId: String,
    val name: String,
    val icon: String = "",
    val tint: String? = null,
    val balance: String,
    val short: Boolean = false,
    @SerialName("last_kind") val lastKind: String? = null,
    @SerialName("last_amount") val lastAmount: String? = null,
    @SerialName("last_date") val lastDate: String? = null,
    val percent: Int? = null,
)

/** The Envelopes page: Unallocated as the hero, the short envelopes (each with Cover), then the others. */
@Serializable
data class EnvelopesView(
    val unallocated: String,
    val cash: String = "0",
    @SerialName("in_envelopes") val inEnvelopes: String = "0",
    @SerialName("short_total") val shortTotal: String = "0",
    @SerialName("show_intro") val showIntro: Boolean = false,
    @SerialName("has_budget_accounts") val hasBudgetAccounts: Boolean = true,
    val short: List<EnvelopeRowRead> = emptyList(),
    val rows: List<EnvelopeRowRead> = emptyList(),
    /** Entries to sort (2026-12-20): not all in envelopes, or with a part on no category. */
    @SerialName("to_sort") val toSort: Int = 0,
    /** What of their money that left the budget is in no envelope. */
    @SerialName("to_file_total") val toFileTotal: String = "0",
)

/** A line of an envelope's register, with what was in the envelope after it. [amount] is signed: what it did to the
 * envelope. A fill or move has its other envelope (null: Unallocated); a spend or refund its entry and payee. */
@Serializable
data class EnvelopeLine(
    val date: String,
    val kind: String,
    val amount: String,
    val balance: String,
    @SerialName("move_id") val moveId: String? = null,
    @SerialName("other_envelope_id") val otherEnvelopeId: String? = null,
    @SerialName("other_name") val otherName: String? = null,
    val note: String? = null,
    @SerialName("transaction_id") val transactionId: String? = null,
    val payee: String? = null,
) {
    /** What the line says, in the register. */
    val title: String
        get() {
            val other = otherName ?: "Unallocated"
            return when (kind) {
                "fill" -> "Filled from Unallocated"
                "take_back" -> "Back to Unallocated"
                "move_in" -> "Moved from $other"
                "move_out" -> "Moved to $other"
                "refund" -> payee ?: note ?: "Refund"
                else -> payee ?: note ?: "Spent"
            }
        }
}

/** One envelope's page: its row, this month's fills, spending and moves out, the register (newest first) and every
 * other open envelope, for the Move sheet. */
@Serializable
data class EnvelopeView(
    val envelope: EnvelopeRowRead,
    @SerialName("filled_this_month") val filledThisMonth: String = "0",
    @SerialName("spent_this_month") val spentThisMonth: String = "0",
    @SerialName("moved_out_this_month") val movedOutThisMonth: String = "0",
    val closed: Boolean = false,
    val lines: List<EnvelopeLine> = emptyList(),
    val others: List<EnvelopeRowRead> = emptyList(),
)

/** Money into an envelope from Unallocated (no from), between two, or back to Unallocated (no to). Taking more than an
 * envelope holds makes it short: only with [allowShort]. */
@Serializable
data class EnvelopeMoveBody(
    @SerialName("from_envelope_id") val fromEnvelopeId: String? = null,
    @SerialName("to_envelope_id") val toEnvelopeId: String? = null,
    val amount: String,
    @SerialName("allow_short") val allowShort: Boolean = false,
)

/** The Fill envelopes sheet: several envelopes at once from Unallocated, envelope id to amount. */
@Serializable
data class EnvelopeFillBody(val fills: Map<String, String>)
