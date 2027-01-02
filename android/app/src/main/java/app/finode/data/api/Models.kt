package app.finode.data.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// The parts of the JSON API (shared/api/openapi.json, docs/developer/api.md) this app reads and sends. Amounts are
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
    /** Anyone may sign up: no invite code, and a code is emailed that finishes it. */
    @SerialName("signup_open") val signupOpen: Boolean = false,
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
data class TokenSignUpResult(
    val session: TokenPair? = null,
    @SerialName("check_email") val checkEmail: Boolean = false,
)

@Serializable
data class SignUpCodeBody(val email: String)

@Serializable
data class SignUpConfirmBody(val email: String, val code: String, val password: String)

/** What signing up came to. */
enum class SignUpOutcome { SignedIn, SignInNext, CodeEmailed }

/** The second step of signing in: [pending] comes with the refusal that asks for the code. */
@Serializable
data class SignInCodeBody(val pending: String, val code: String)

@Serializable
data class TwoStepRead(val on: Boolean)

/** The key for an authenticator app, as text and as a link that opens one. */
@Serializable
data class TwoStepSetup(@SerialName("factor_id") val factorId: String, val secret: String, val uri: String)

@Serializable
data class TwoStepBody(@SerialName("factor_id") val factorId: String? = null, val code: String)

/** [session] takes the place of the one the phone had, which can't be renewed any more. */
@Serializable
data class TwoStepChanged(val on: Boolean, val session: TokenPair? = null)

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
)

/** The month at a glance, for the widgets: Home itself is put off for the first release (2026-12-23). */
@Serializable
data class HomeView(val month: String, val spent: String, val glance: Glance)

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

/** One bar of a page's months: the month ("YYYY-MM") and its figure (services/pages/month_bars.py). */
@Serializable
data class MonthBar(val month: String, val amount: String)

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
    /** For a month with nothing in it: the nearest day that has an entry, before it if there is one (2026-12-25). */
    val nearest: String? = null,
    /** Every month from the first with an entry to this one, oldest first, each with what was spent in it. */
    val months: List<MonthBar> = emptyList(),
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
    @SerialName("payee_contact") val payeeContact: ContactRef? = null,
    @SerialName("from_rows") val fromRows: List<FormRow> = emptyList(),
    @SerialName("to_rows") val toRows: List<FormRow> = emptyList(),
    val mode: String = "simple",
    @SerialName("contact_page") val contactPage: String? = null,
    // Money with a contact kept outside the budget (their Outside account).
    val outside: Boolean = false,
    // The envelopes it can take from, each with what it holds without this entry, and what each has of it.
    val envelopes: List<PickOption> = emptyList(),
    @SerialName("envelope_rows") val envelopeRows: List<EnvelopePartBody> = emptyList(),
    // How a bill or an income is shared, for its kind ([mode] `split`).
    @SerialName("expense_share") val expenseShare: Share = Share("expense", method = "equal", contacts = emptyList()),
    @SerialName("income_share") val incomeShare: Share = Share("income", contacts = emptyList()),
    @SerialName("usual_accounts") val usualAccounts: UsualAccounts = UsualAccounts(),
)

/** The accounts the person usually picks for each kind of entry, most used first: offered in one tap, none chosen. */
@Serializable
data class UsualAccounts(
    val expense: List<String> = emptyList(),
    val income: List<String> = emptyList(),
    @SerialName("transfer_from") val transferFrom: List<String> = emptyList(),
    @SerialName("transfer_to") val transferTo: List<String> = emptyList(),
)

/** One row of an entry as the Add screen starts it: an account, a category or a contact, with its amount. */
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
    // Shared with contacts: its amount and how it is shared. A bill's rows are the accounts it was paid from; an income
    // has none.
    val total: String? = null,
    val share: Share? = null,
    // A loan or borrowing with a contact kept outside the budget; the contact's row then says what it was for when the
    // other side is a Cash or Credit account.
    val outside: Boolean = false,
    // How much of it each envelope covers; null says nothing (a new entry waits to be sorted, a change keeps its split).
    val envelopes: List<EnvelopePartBody>? = null,
)

/** A person on a shared bill (`value`: their share by the method) or a shared income (`theirs`: their part, `received`:
 * what they received of it for you). */
@Serializable
data class ShareContact(
    @SerialName("contact_id") val contactId: String,
    val value: String? = null,
    val theirs: String? = null,
    val received: String? = null,
)

/** A bill (`kind` expense: you paid all of it, from the accounts in the entry's rows, shared by `method`) or an income
 * (`kind` income, from `category_id`: all of it paid into `account_id`, part of it theirs) shared with contacts. */
@Serializable
data class Share(
    val kind: String,
    @SerialName("category_id") val categoryId: String? = null,
    @SerialName("account_id") val accountId: String? = null,
    val method: String? = null,
    @SerialName("self_value") val selfValue: String? = null,
    val contacts: List<ShareContact>,
)

@Serializable
data class SharePreviewAsk(val total: String, val date: String, val payee: String, val share: Share)

/** One share of a bill: yours ([contactId] null) or a contact's. */
@Serializable
data class ShareLine(
    @SerialName("is_self") val isSelf: Boolean,
    @SerialName("contact_id") val contactId: String? = null,
    val name: String,
    @SerialName("share_amount") val shareAmount: String,
)

@Serializable
data class ExpensePreview(
    @SerialName("user_share") val userShare: String,
    val shares: List<ShareLine> = emptyList(),
    // What the others owe you for it, together.
    @SerialName("others_owe") val othersOwe: String,
)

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
data class AccountCard(
    val id: String,
    val name: String,
    val icon: String? = null,
    val balance: String,
    val owed: Boolean = false,
    val closed: Boolean = false,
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
    /** The part of the total on contacts' accounts of this type; null in a copy saved before 2026-12-22. */
    val contacts: String? = null,
    @SerialName("all_closed") val allClosed: Boolean = false,
    val cards: List<AccountCard> = emptyList(),
)

@Serializable
data class AccountsView(
    @SerialName("net_worth") val netWorth: String,
    @SerialName("net_worth_lines") val netWorthLines: List<NetWorthLine> = emptyList(),
    @SerialName("in_accounts") val inAccounts: String,
    @SerialName("owed_on_cards") val owedOnCards: String,
    /** The key under net worth (2026-12-14): the budget's accounts, Reserve and Loan's. */
    @SerialName("in_budget") val inBudget: String,
    @SerialName("outside_budget") val outsideBudget: String,
    val kinds: List<KindRow> = emptyList(),
    @SerialName("has_closed") val hasClosed: Boolean = false,
)

/** A line of the sum behind net worth: Cash and Reserve, less Credit and Loan (contacts' accounts count with their type). */
@Serializable
data class NetWorthLine(val key: String, val name: String, val amount: String, val owed: Boolean = false)

@Serializable
data class CategoryRowRead(
    val id: String,
    val name: String,
    val icon: String = "",
    /** The colour picked for its category; null: the icon's own (2026-12-13). */
    val tint: String? = null,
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

/** One month of an account that shows no billing cycle: where it started and ended, money in and out. What is owed
 * ([owed]: a loan, a card without its bill days) counts what was added to it as in, and what was repaid as out. */
@Serializable
data class AccountMonth(
    val month: String,
    val current: Boolean,
    val owed: Boolean = false,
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
    /** How many entries up to today the page has in all (its cycle's or its month's). */
    val total: Int = 0,
    @SerialName("bill_soon") val billSoon: Boolean = false,
    @SerialName("can_set_days") val canSetDays: Boolean = false,
    @SerialName("can_edit") val canEdit: Boolean = false,
    val postable: Boolean = false,
    val upcoming: List<UpcomingRow> = emptyList(),
    @SerialName("upcoming_total") val upcomingTotal: String? = null,
    val entries: List<RegisterRow> = emptyList(),
    @SerialName("has_more") val hasMore: Boolean = false,
    @SerialName("next_offset") val nextOffset: Int = 0,
    /** For a month or a cycle with nothing in it: the nearest day that has an entry, before it if there is one; null when there never
     * was one (2026-12-27). */
    val nearest: String? = null,
    /** Every month from the first with an entry to this one, oldest first, each with the balance it ended on (a card's bars are its cycles). */
    val months: List<MonthBar> = emptyList(),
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
    val entries: List<RegisterRow> = emptyList(),
    /** For a month with nothing in it: the nearest day that has an entry, before it if there is one; null when there never
     * was one (2026-12-27). */
    val nearest: String? = null,
    /** Every month from the first with an entry to this one, oldest first, each with what it came to. */
    val months: List<MonthBar> = emptyList(),
)

@Serializable
data class ContactRowRead(val id: String, val name: String, val net: String, val sub: String = "")

@Serializable
data class ContactsView(
    val label: String,
    val difference: String,
    val rows: List<ContactRowRead> = emptyList(),
    // Which contacts are listed: all, owed (they owe you), owe (you owe them) or archived.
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
data class ContactView(
    val id: String,
    val name: String,
    val net: String,
    val activity: List<ActivityRow> = emptyList(),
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

/** Something still owed with a contact: what it was, what is left of it, and (when part was paid back) of what. */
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

/** One entry with a contact, as its sheet shows it: what can be done with it. */
@Serializable
data class ContactEntryView(
    @SerialName("transaction_id") val transactionId: String,
    val title: String,
    val date: String,
    val amount: String,
    val notes: List<String> = emptyList(),
    @SerialName("can_edit") val canEdit: Boolean = false,
    @SerialName("can_reverse") val canReverse: Boolean = false,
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
    @SerialName("contact_name") val contactName: String,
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
    @SerialName("contact_name") val contactName: String,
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
    @SerialName("category_id") val categoryId: String? = null,
    val date: String,
    val description: String? = null,
    val outside: Boolean = false,
)

@Serializable
data class ContactDeleted(val outcome: String)

@Serializable
data class TodoBill(@SerialName("account_id") val accountId: String, val name: String, val bill: String, @SerialName("due_date") val dueDate: String, @SerialName("days_to_due") val daysToDue: Int)

@Serializable
data class TodoView(
    @SerialName("card_bills") val cardBills: List<TodoBill> = emptyList(),
    val count: Int = 0,
    /** The bill that comes after the ones due now, for when nothing needs the person (2026-12-25). */
    @SerialName("next_bill") val nextBill: TodoBill? = null,
)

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
data class DetailLine(
    val name: String,
    val amount: String,
    @SerialName("posted_on") val postedOn: String? = null,
    /** The account behind it, its mark, whose it is and whether it is in the budget; none for a category's line. */
    @SerialName("account_id") val accountId: String? = null,
    val icon: String? = null,
    @SerialName("contact_id") val contactId: String? = null,
    @SerialName("in_budget") val inBudget: Boolean = false,
)

@Serializable
data class DetailRow(
    val id: String,
    val title: String,
    val amount: String,
    val kind: String,
    val date: String,
    val icon: String = "",
    val line: List<LinePart> = emptyList(),
    val tint: String? = null,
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
    val contact: ContactRef? = null,
    /** Whether an entry made with a contact is still changed here (a loan, a bill shared); the rest is on their page. */
    @SerialName("loan_like") val loanLike: Boolean = false,
    @SerialName("with_names") val withNames: List<String> = emptyList(),
    val source: String? = null,
    @SerialName("added_by") val addedBy: String? = null,
    @SerialName("changed_by") val changedBy: String? = null,
    /** Its two parts (2026-12-20): categories (what the money was for) and envelopes (which part of the budget paid). */
    val categories: CategorySplit? = null,
    val envelopes: EnvelopeSplit? = null,
    /** A bill shared with contacts (2026-12-22): your share, and what each of them still owes. Its categories and
     * envelopes split only your share. */
    @SerialName("shared_with") val sharedWith: SharedWith? = null,
)

@Serializable
data class SharedWith(
    @SerialName("your_share") val yourShare: String,
    @SerialName("still_owed") val stillOwed: String,
    val contacts: List<SharedContact> = emptyList(),
)

/** A person on a shared bill: [direction] "receivable" (they owe you) or "payable", and the day the last of it was paid
 * back, once nothing is owed. */
@Serializable
data class SharedContact(
    @SerialName("contact_id") val contactId: String,
    val name: String,
    val share: String,
    val direction: String,
    val outstanding: String,
    @SerialName("settled_on") val settledOn: String? = null,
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
    /** What came out of Credit Dues when nothing crossed the edge (a card's bill paid). */
    val dues: String = "0",
)

@Serializable
data class EnvelopePart(
    @SerialName("envelope_id") val envelopeId: String,
    val name: String,
    val amount: String,
    /** What it holds today. */
    val balance: String? = null,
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
    val details: String? = null,
    val closed: Boolean = false,
)

@Serializable
data class NewEnvelope(val name: String, val details: String? = null)

/** The envelope that takes over another. */
@Serializable
data class EnvelopeMergeBody(val into: String)

/** What merging an envelope into another did or, asked first (a dry run), would do. */
@Serializable
data class EnvelopeMerge(
    val source: String,
    val into: String,
    /** What the merged envelope holds, what the other holds, and what the other holds with both. */
    @SerialName("balance_moved") val balanceMoved: String,
    @SerialName("into_balance") val intoBalance: String,
    @SerialName("balance_after") val balanceAfter: String,
    @SerialName("entries_moved") val entriesMoved: Int = 0,
    @SerialName("fills_moved") val fillsMoved: Int = 0,
) {
    /** What happens, before it is done. */
    val says: String
        get() {
            val entries = if (entriesMoved == 1) "1 entry" else "$entriesMoved entries"
            val fills = if (fillsMoved == 1) "1 fill or move" else "$fillsMoved fills and moves"
            return "$into takes over $entries and $fills from $source, and $source is deleted. " +
                "Unallocated and your accounts stay as they are. This can’t be undone."
        }
}

@Serializable
data class EnvelopeDeleted(val outcome: String)

@Serializable
data class ContactRef(val id: String, val name: String)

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
    @SerialName("statement_day") val statementDay: Int? = null,
    @SerialName("due_day") val dueDay: Int? = null,
    @SerialName("bill_rounding") val billRounding: String? = null,
)

@Serializable
data class CategoryFormView(
    val editing: Boolean = false,
    val kind: String = "spending",
    val name: String = "",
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

/** `kind` is `expense` or `income`; `icon` one of the category icons. */
@Serializable
data class NewCategory(
    val name: String,
    val kind: String,
    val icon: String,
    val tint: String? = null,
)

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
    @SerialName("recurring_left_out") val recurringLeftOut: Int = 0,
    val tags: Int = 0,
    @SerialName("date_from") val dateFrom: String? = null,
)

// ---- payee chips

@Serializable
data class PayeeSuggestions(val names: List<String> = emptyList(), val contacts: List<ContactRef> = emptyList())

// ---------------------------------------------------------------- Envelopes

/** One envelope (classic envelopes, docs/developer/reference/budget.md): a part of the budget seen as an account
 * outside the ledger. What is in it now, and its last fill or spend. */
@Serializable
data class EnvelopeRowRead(
    @SerialName("envelope_id") val envelopeId: String,
    val name: String,
    val balance: String,
    val short: Boolean = false,
    /** What moving in would make it not short ("0" when it is not). */
    @SerialName("to_cover") val toCover: String = "0",
    /** Credit Dues only: what is owed on Credit accounts, which it should hold. */
    val owed: String? = null,
    @SerialName("last_kind") val lastKind: String? = null,
    @SerialName("last_amount") val lastAmount: String? = null,
    @SerialName("last_date") val lastDate: String? = null,
)

/** The Envelopes page: Unallocated, the short envelopes (each with Cover), then the others, fullest first. */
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
    /** finode's own Credit Dues: money kept for what is owed on Credit accounts. Short, with Cover, once money was
     * moved out of it (never in [short] or [rows]). None without a Credit account. */
    val credit: EnvelopeRowRead? = null,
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
                "reserved" -> payee ?: note ?: "Spent on credit"
                "repaid" -> payee ?: note ?: "Repaid"
                else -> payee ?: note ?: "Spent"
            }
        }
}

/** One month of an envelope (2026-12-25). What is in it carries on: a month starts with what the last one left. For
 * Credit Dues, filled is what was kept for new debts and spent what was repaid. */
@Serializable
data class EnvelopeMonth(
    val month: String,
    val current: Boolean,
    val opening: String,
    val closing: String,
    val filled: String,
    val spent: String,
    @SerialName("moved_out") val movedOut: String,
)

/** One envelope's page: its row as it stands today, the month shown and that month's lines (newest first), and every
 * other open envelope, for the Move sheet. */
@Serializable
data class EnvelopeView(
    val envelope: EnvelopeRowRead,
    val month: EnvelopeMonth,
    val closed: Boolean = false,
    /** finode's own (Credit Dues): money moves in and out of it, but it is never renamed, merged or deleted. */
    val system: Boolean = false,
    val lines: List<EnvelopeLine> = emptyList(),
    val others: List<EnvelopeRowRead> = emptyList(),
    /** Credit Dues, for this envelope's Move sheet (none on its own page). */
    val credit: EnvelopeRowRead? = null,
    /** For a month with nothing in it: the nearest day that has an entry, before it if there is one; null when there never
     * was one (2026-12-27). */
    val nearest: String? = null,
    /** Every month from the first with an entry to this one, oldest first, each with what was spent from the envelope. */
    val months: List<MonthBar> = emptyList(),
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

/** finode crashed (`crash/CrashReports.kt`): what failed and where in the code, never the error's message. */
@Serializable
data class CrashReport(
    val version: String,
    val system: String,
    val device: String,
    val error: String,
    val places: List<String>,
) {
    // Always sent: the app's own Json writes defaults, and the file it waits in needs none.
    @SerialName("app") val app: String = "android"
}
