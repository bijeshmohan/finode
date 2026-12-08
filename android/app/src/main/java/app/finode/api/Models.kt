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
data class RefreshBody(@SerialName("refresh_token") val refreshToken: String)

@Serializable
data class SessionRead(val email: String? = null, val today: String)

@Serializable
data class ProfileRead(
    @SerialName("default_currency") val currency: String? = null,
    @SerialName("first_name") val firstName: String? = null,
)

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
)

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
)

@Serializable
data class PickOption(
    val id: String,
    val label: String,
    val budget: Boolean = false,
    val balance: String? = null,
    val icon: String? = null,
)

@Serializable
data class PickGroup(val title: String, val options: List<PickOption>)

@Serializable
data class EntryFormView(val date: String, val groups: List<PickGroup>)

@Serializable
data class EntryRow(
    // An account or a category id; none for the one line of an entry that stays outside the budget (interest added to
    // a loan), which posts to plain Expenses or Income.
    val choice: String?,
    val side: String,
    val amount: String,
    @SerialName("category_id") val categoryId: String? = null,
)

@Serializable
data class EntryForm(
    val kind: String,
    val date: String,
    val payee: String? = null,
    val comment: String? = null,
    val rows: List<EntryRow>,
)

@Serializable
data class EntrySaved(@SerialName("transaction_id") val transactionId: String, val recorded: String)

@Serializable
data class BudgetRowRead(
    @SerialName("category_id") val categoryId: String,
    val name: String,
    val icon: String = "",
    val assigned: String,
    val activity: String,
    val available: String,
    val of: String? = null,
    val percent: Int = 0,
    val over: Boolean = false,
)

@Serializable
data class BudgetView(
    val month: String,
    @SerialName("is_current") val isCurrent: Boolean,
    @SerialName("ready_to_assign") val readyToAssign: String,
    val pace: Int? = null,
    @SerialName("has_budget_accounts") val hasBudgetAccounts: Boolean = true,
    val rows: List<BudgetRowRead> = emptyList(),
)

@Serializable
data class CardNote(val kind: String, val on: String? = null, val soon: Boolean = false)

@Serializable
data class AccountCard(
    val id: String,
    val name: String,
    val icon: String? = null,
    val balance: String,
    val owed: Boolean = false,
    val closed: Boolean = false,
    val note: CardNote? = null,
)

@Serializable
data class KindRow(
    val type: String,
    val name: String,
    val icon: String = "",
    val total: String,
    val owed: Boolean = false,
    @SerialName("all_closed") val allClosed: Boolean = false,
    val cards: List<AccountCard> = emptyList(),
)

@Serializable
data class AccountsView(
    @SerialName("net_worth") val netWorth: String,
    @SerialName("in_accounts") val inAccounts: String,
    @SerialName("owed_on_cards") val owedOnCards: String,
    val kinds: List<KindRow> = emptyList(),
)

@Serializable
data class CategoryRowRead(val id: String, val name: String, val icon: String = "", val details: String? = null)

@Serializable
data class CategoriesView(val tab: String, val rows: List<CategoryRowRead> = emptyList())
