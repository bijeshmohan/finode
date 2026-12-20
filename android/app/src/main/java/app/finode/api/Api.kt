package app.finode.api

import app.finode.auth.TokenStore
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.withContext
import kotlinx.serialization.KSerializer
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.serializer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.Authenticator
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.Route
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlin.coroutines.AbstractCoroutineContextElement
import kotlin.coroutines.CoroutineContext

/** Pages open on the copy the phone kept of them, then read the server behind it (2026-12-13: the apps should feel
 * instant). While this is in the coroutine's context, a read answers from the copy kept on the phone without asking
 * the server, and throws when there is none. */
object SavedFirst : AbstractCoroutineContextElement(SavedFirst), CoroutineContext.Key<SavedFirst>

/** The copy of a read kept on the phone, or null when there is none: [load] is the same call a page makes. */
suspend fun <T> savedCopy(load: suspend () -> T): T? =
    try {
        withContext(SavedFirst) { load() }
    } catch (_: ApiError) {
        null
    } catch (_: kotlinx.serialization.SerializationException) {
        null
    }

/** A refusal in the server's own words ({"detail": ...}), or a plain network failure ([offline]). */
class ApiError(message: String, val status: Int = 0, val code: String? = null, val offline: Boolean = false) : Exception(message)

private const val UNREACHABLE = "Can't reach finode. Check your connection and try again."

private fun unreachable() = ApiError(UNREACHABLE, offline = true)

/** The JSON API under /api, signed in with the bearer token from /api/auth/token (renewed with the refresh token when
 * the server answers 401). Every call runs off the main thread. Every screen it reads is kept in [cache], and read
 * from there while there is no network; entries saved offline wait in [outbox]. */
class Api(baseUrl: String, private val tokens: TokenStore, private val cache: ViewCache? = null, val outbox: Outbox? = null) {
    private val base: HttpUrl = baseUrl.trimEnd('/').toHttpUrl()
    private val json = Json { ignoreUnknownKeys = true; explicitNulls = false; encodeDefaults = true }
    private val jsonType = "application/json".toMediaType()

    private val signedInState = MutableStateFlow(tokens.load() != null)

    /** False once the person signs out or the refresh token stops working: the app shows its sign-in again. */
    val signedIn: StateFlow<Boolean> = signedInState

    private val plain = OkHttpClient.Builder().callTimeout(30, TimeUnit.SECONDS).build()

    private val client = plain.newBuilder()
        .addInterceptor { chain ->
            val pair = tokens.load()
            val request = chain.request().newBuilder().apply {
                if (pair != null) header("Authorization", "Bearer ${pair.accessToken}")
            }.build()
            chain.proceed(request)
        }
        .authenticator(Renew())
        .build()

    /** On a 401, renew once with the refresh token (Supabase rotates it: keep the new one) and retry. */
    private inner class Renew : Authenticator {
        override fun authenticate(route: Route?, response: Response): Request? {
            if (response.priorResponse != null) return signOutLocally()
            val sent = response.request.header("Authorization")?.removePrefix("Bearer ")
            synchronized(this@Api) {
                val current = tokens.load() ?: return signOutLocally()
                // Another call may already have renewed it while this one waited.
                if (current.accessToken != sent) return retry(response.request, current.accessToken)
                val renewed = refresh(current.refreshToken) ?: return signOutLocally()
                tokens.save(renewed)
                return retry(response.request, renewed.accessToken)
            }
        }

        private fun retry(request: Request, access: String) =
            request.newBuilder().header("Authorization", "Bearer $access").build()

        private fun refresh(refreshToken: String): TokenPair? {
            val body = json.encodeToString(RefreshBody.serializer(), RefreshBody(refreshToken)).toRequestBody(jsonType)
            val request = Request.Builder().url(url("/api/auth/token/refresh")).post(body).build()
            // No network (IOException) is not a refused sign-in: it reaches the call as being offline, and the person
            // stays signed in.
            return plain.newCall(request).execute().use { r ->
                if (!r.isSuccessful) null else json.decodeFromString(TokenPair.serializer(), r.body.string())
            }
        }
    }

    private fun signOutLocally(): Request? {
        tokens.clear()
        signedInState.value = false
        return null
    }

    private fun url(path: String, query: Map<String, String?> = emptyMap()): HttpUrl {
        val builder = base.newBuilder()
        path.trim('/').split('/').forEach { builder.addPathSegment(it) }
        if (path.endsWith("/")) builder.addPathSegment("")
        query.forEach { (k, v) -> if (v != null) builder.addQueryParameter(k, v) }
        return builder.build()
    }

    private suspend fun <T> call(request: Request, http: OkHttpClient, read: KSerializer<T>): T =
        withContext(Dispatchers.IO) {
            val response = try {
                http.newCall(request).execute()
            } catch (_: IOException) {
                throw unreachable()
            }
            response.use { r ->
                val text = r.body.string()
                if (!r.isSuccessful) throw refusal(r.code, text)
                json.decodeFromString(read, text)
            }
        }

    /** A call answered with no body (204). */
    private suspend fun send(request: Request) = withContext(Dispatchers.IO) {
        val response = try {
            client.newCall(request).execute()
        } catch (_: IOException) {
            throw unreachable()
        }
        response.use { r -> if (!r.isSuccessful) throw refusal(r.code, r.body.string()) }
    }

    /** The server's message: {"detail": "..."}, {"detail": {"message", "code"}} or a 422 list of field errors. */
    private fun refusal(status: Int, text: String): ApiError {
        val detail = runCatching { json.parseToJsonElement(text).jsonObject["detail"] }.getOrNull()
        return when (detail) {
            is JsonPrimitive -> ApiError(detail.content, status)
            is JsonObject -> ApiError(
                detail["message"]?.jsonPrimitive?.content ?: "Something went wrong.",
                status,
                detail["code"]?.jsonPrimitive?.content,
            )
            is JsonArray -> ApiError(
                detail.firstOrNull()?.jsonObject?.get("msg")?.jsonPrimitive?.content ?: "Please check what you entered.",
                status,
            )
            else -> ApiError(if (status >= 500) "finode is having trouble. Please try again." else "Something went wrong.", status)
        }
    }

    private suspend fun <T> get(path: String, read: KSerializer<T>, query: Map<String, String?> = emptyMap()): T =
        fetch(path, read, query).first

    /** A screen's data, and whether it came from the copy kept on the phone (no network) rather than the server. */
    private suspend fun <T> fetch(path: String, read: KSerializer<T>, query: Map<String, String?> = emptyMap()): Pair<T, Boolean> =
        withContext(Dispatchers.IO) {
            val address = url(path, query)
            val key = address.toString()
            if (coroutineContext[SavedFirst] != null) {
                val saved = cache?.read(key) ?: throw ApiError("Not saved on this phone yet.", offline = true)
                return@withContext json.decodeFromString(read, saved) to true
            }
            val response = try {
                client.newCall(Request.Builder().url(address).get().build()).execute()
            } catch (_: IOException) {
                val saved = cache?.read(key)
                    ?: throw ApiError("You're offline, and this page hasn't been opened on this phone yet.", offline = true)
                return@withContext json.decodeFromString(read, saved) to true
            }
            response.use { r ->
                val text = r.body.string()
                if (!r.isSuccessful) throw refusal(r.code, text)
                val value = json.decodeFromString(read, text)
                cache?.write(key, text)
                value to false
            }
        }

    private suspend fun <B, T> put(path: String, body: B, write: KSerializer<B>, read: KSerializer<T>): T {
        val payload = json.encodeToString(write, body).toRequestBody(jsonType)
        return call(Request.Builder().url(url(path)).put(payload).build(), client, read)
    }

    private suspend fun <B, T> post(path: String, body: B, write: KSerializer<B>, read: KSerializer<T>, http: OkHttpClient = client): T {
        val payload = json.encodeToString(write, body).toRequestBody(jsonType)
        return call(Request.Builder().url(url(path)).post(payload).build(), http, read)
    }

    suspend fun signIn(email: String, password: String) {
        val pair = post("/api/auth/token", SignInBody(email.trim(), password), SignInBody.serializer(), TokenPair.serializer(), plain)
        tokens.save(pair)
        signedInState.value = true
    }

    /** What the sign-in screen offers on this server (sign-up is invite-only and may be off). */
    suspend fun options(): AuthOptions =
        call(Request.Builder().url(url("/api/auth/options")).get().build(), plain, AuthOptions.serializer())

    /** Signs up with an invite code. True when signed in straight away; false when the account was made but signing
     * in failed, and the person signs in. */
    suspend fun signUp(body: SignUpBody): Boolean {
        val answer = post("/api/auth/token/sign-up", body.copy(email = body.email.trim()), SignUpBody.serializer(), TokenSignUpResult.serializer(), plain)
        val pair = answer.session ?: return false
        tokens.save(pair)
        signedInState.value = true
        return true
    }

    /** Signing out on purpose: nothing of the person's stays on the phone (saved screens, entries not yet sent). */
    fun signOut() {
        cache?.clear()
        Prefetch.forget()
        outbox?.clear()
        signOutLocally()
    }

    suspend fun session(): SessionRead = get("/api/auth/session", SessionRead.serializer())

    /** The session, and whether it is the copy kept on the phone (so its day may be an old one). */
    suspend fun sessionOrSaved(): Pair<SessionRead, Boolean> = fetch("/api/auth/session", SessionRead.serializer())

    suspend fun profile(): ProfileRead = get("/api/profile/", ProfileRead.serializer())

    suspend fun home(month: String? = null): HomeView = get("/api/views/home", HomeView.serializer(), mapOf("month" to month))

    suspend fun transactions(month: String? = null, offset: Int = 0, tag: String? = null, filter: ListFilter = ListFilter()): TransactionsView = get(
        "/api/views/transactions",
        TransactionsView.serializer(),
        mapOf(
            "month" to month,
            "offset" to offset.toString(),
            "tag" to (tag ?: filter.tag),
            "account" to filter.account,
            "category" to filter.category,
            "merchant" to filter.merchant,
        ),
    )

    suspend fun transactionFilters(): FilterOptions = get("/api/views/transaction-filters", FilterOptions.serializer())

    /** The Envelopes page and one envelope's page (classic envelopes, 2026-12-17). */
    suspend fun envelopes(): EnvelopesView = get("/api/views/envelopes", EnvelopesView.serializer())

    suspend fun envelope(envelopeId: String): EnvelopeView = get("/api/views/envelope/$envelopeId", EnvelopeView.serializer())

    /** Moves money into, between or out of envelopes; refused, in the server's words, when it would leave one short
     * unless [EnvelopeMoveBody.allowShort]. */
    suspend fun moveEnvelopeMoney(body: EnvelopeMoveBody) {
        post("/api/envelopes/moves", body, EnvelopeMoveBody.serializer(), JsonElement.serializer())
    }

    /** Fills several envelopes at once from Unallocated. */
    suspend fun fillEnvelopes(fills: Map<String, String>) {
        post("/api/envelopes/fill", EnvelopeFillBody(fills), EnvelopeFillBody.serializer(), JsonElement.serializer())
    }

    /** To sort (2026-12-20): entries not all in envelopes, or with a part on no category. */
    suspend fun toSort(): ToSortView = get("/api/views/to-sort", ToSortView.serializer())

    /** An entry's whole category split; what the parts leave waits on its root. */
    suspend fun setEntryCategories(transactionId: String, parts: List<CategoryPartBody>) {
        put("/api/transactions/$transactionId/categories", CategorySplitBody(parts), CategorySplitBody.serializer(), JsonElement.serializer())
    }

    /** An entry's whole envelope split; what the parts leave is in no envelope. */
    suspend fun setEntryEnvelopes(transactionId: String, parts: List<EnvelopePartBody>) {
        put("/api/envelopes/entries/$transactionId", EnvelopeSplitBody(parts), EnvelopeSplitBody.serializer(), JsonElement.serializer())
    }

    /** The open categories of a kind (`expense` or `income`), for a split's choices. */
    suspend fun categoryChoices(kind: String): List<CategoryRead> =
        get("/api/categories/", ListSerializer(CategoryRead.serializer()), mapOf("kind" to kind))
            .filter { it.systemKey == null && it.closedOn == null }

    /** An envelope's own fields, and adding, changing or removing one (envelopes are apart from categories). */
    suspend fun envelopeInfo(id: String): EnvelopeInfo = get("/api/envelopes/$id", EnvelopeInfo.serializer())

    suspend fun newEnvelope(body: NewEnvelope) {
        post("/api/envelopes/", body, NewEnvelope.serializer(), JsonElement.serializer())
    }

    suspend fun updateEnvelope(id: String, change: CategoryUpdate) {
        val body = json.encodeToJsonElement(CategoryUpdate.serializer(), change).jsonObject.toMutableMap()
        if (change.sendsTint) body["tint"] = change.tint?.let { JsonPrimitive(it) } ?: JsonNull
        patch("/api/envelopes/$id", JsonObject(body).toString())
    }

    suspend fun deleteEnvelope(id: String): EnvelopeDeleted =
        call(Request.Builder().url(url("/api/envelopes/$id")).delete().build(), client, EnvelopeDeleted.serializer())

    suspend fun accounts(): AccountsView = get("/api/views/accounts", AccountsView.serializer())

    /** The categories of one kind: `expense` (spending) or `income` (earning). */
    suspend fun categories(tab: String): CategoriesView = get("/api/views/categories", CategoriesView.serializer(), mapOf("tab" to tab))

    /** An account's page: `cycle` (a statement date) picks a card's billing cycle, `month` a Cash account's month. */
    suspend fun account(id: String, offset: Int = 0, cycle: String? = null, month: String? = null): AccountView = get(
        "/api/views/accounts/$id",
        AccountView.serializer(),
        mapOf("offset" to offset.takeIf { it > 0 }?.toString(), "cycle" to cycle, "month" to month),
    )

    suspend fun category(id: String, month: String? = null): CategoryView =
        get("/api/views/categories/$id", CategoryView.serializer(), mapOf("month" to month))

    /** `show`: all, owed (they owe you), owe (you owe them) or archived. */
    suspend fun people(show: String = "all"): PeopleView = get("/api/views/people", PeopleView.serializer(), mapOf("show" to show))

    suspend fun personEntry(contactId: String, transactionId: String): PersonEntryView =
        get("/api/views/people/$contactId/entries/$transactionId", PersonEntryView.serializer())

    suspend fun addPerson(body: ContactWrite) {
        post("/api/contacts/", body, ContactWrite.serializer(), JsonElement.serializer())
    }

    suspend fun updatePerson(id: String, body: ContactWrite) =
        patch("/api/contacts/$id", json.encodeToString(ContactWrite.serializer(), body.copy(opening = null)))

    /** `archive` or `restore`. */
    suspend fun personAction(id: String, action: String) {
        post("/api/contacts/$id/$action", JsonObject(emptyMap()), JsonObject.serializer(), JsonElement.serializer())
    }

    /** Removes someone never dealt with; anyone else is archived. The answer says which: deleted or archived. */
    suspend fun removePerson(id: String): String =
        call(Request.Builder().url(url("/api/contacts/$id")).delete().build(), client, ContactDeleted.serializer()).outcome

    suspend fun openingForm(contactId: String, transactionId: String? = null): OpeningFormView =
        get("/api/views/opening-form", OpeningFormView.serializer(), mapOf("contact_id" to contactId, "transaction_id" to transactionId))

    suspend fun addOpening(contactId: String, body: OpeningBalance) {
        post("/api/contacts/$contactId/opening-balance", body, OpeningBalance.serializer(), JsonElement.serializer())
    }

    suspend fun updateOpening(transactionId: String, body: OpeningBalance) =
        patch("/api/transfers/$transactionId", json.encodeToString(OpeningBalance.serializer(), body))

    suspend fun forgiveForm(contactId: String, outside: Boolean = false): ForgiveFormView =
        get("/api/views/people/$contactId/forgive", ForgiveFormView.serializer(), mapOf("outside" to if (outside) "true" else null))

    suspend fun forgive(contactId: String, body: Forgive) {
        post("/api/contacts/$contactId/forgive", body, Forgive.serializer(), JsonElement.serializer())
    }

    /** Undoes an entry with a person (it records the opposite). */
    suspend fun reverseEntry(contactId: String, transactionId: String) {
        send(Request.Builder().url(url("/api/contacts/$contactId/entries/$transactionId/reverse")).post("{}".toRequestBody(jsonType)).build())
    }

    /** A new one-time invite for a person to link with you on finode (it replaces their open one). */
    suspend fun makeInvite(contactId: String): InviteRead =
        post("/api/contacts/$contactId/invite", JsonObject(emptyMap()), JsonObject.serializer(), InviteRead.serializer())

    suspend fun cancelInvite(contactId: String) {
        send(Request.Builder().url(url("/api/contacts/$contactId/invite")).delete().build())
    }

    suspend fun unlink(contactId: String, block: Boolean) {
        post("/api/contacts/$contactId/unlink", Unlink(block), Unlink.serializer(), JsonElement.serializer())
    }

    suspend fun unblock(contactId: String) {
        post("/api/contacts/$contactId/unblock", JsonObject(emptyMap()), JsonObject.serializer(), JsonElement.serializer())
    }

    /** What an invite someone sent you shows; the token travels in the body, so it stays out of the server's logs. */
    suspend fun openInvite(token: String): InviteView =
        post("/api/invites/open", InviteToken(token), InviteToken.serializer(), InviteView.serializer())

    suspend fun acceptInvite(answer: InviteAnswer) {
        post("/api/invites/accept", answer, InviteAnswer.serializer(), JsonElement.serializer())
    }

    /** Says no, quietly: the sender sees their invite run out as usual. */
    suspend fun declineInvite(token: String) {
        val payload = json.encodeToString(InviteToken.serializer(), InviteToken(token)).toRequestBody(jsonType)
        send(Request.Builder().url(url("/api/invites/decline")).post(payload).build())
    }

    /** Sends a bill shared with this person alone to them on finode, to accept into their own books. */
    suspend fun sendBill(contactId: String, transactionId: String) {
        post("/api/contacts/$contactId/proposals", ProposalSend(transactionId), ProposalSend.serializer(), JsonElement.serializer())
    }

    suspend fun person(id: String): PersonView = get("/api/views/people/$id", PersonView.serializer())

    suspend fun todo(): TodoView = get("/api/views/todo", TodoView.serializer())

    suspend fun comingUp(): ComingUpView = get("/api/views/coming-up", ComingUpView.serializer())

    suspend fun entry(id: String): TransactionDetails = get("/api/views/transactions/$id", TransactionDetails.serializer())

    /** Deletes an entry for good (finode keeps no history). */
    suspend fun deleteEntry(id: String) = send(Request.Builder().url(url("/api/transactions/$id")).delete().build())

    /** The Add screen's start: blank, or an entry to edit (`transactionId`). */
    /** Where the Add screen starts: an entry to edit, or a new one started from somewhere (`ask`: pay, amount…). */
    suspend fun entryForm(transactionId: String? = null, ask: Map<String, String> = emptyMap()): EntryFormView =
        get("/api/views/entry-form", EntryFormView.serializer(), ask + mapOf("transaction_id" to transactionId))

    /** Changes an entry into what the form now says, all of it or nothing. */
    suspend fun updateEntry(id: String, form: EntryForm): EntrySaved {
        val payload = json.encodeToString(EntryForm.serializer(), form).toRequestBody(jsonType)
        return call(Request.Builder().url(url("/api/entries/$id")).put(payload).build(), client, EntrySaved.serializer())
    }

    /** Records a new entry. [key] (an entry saved offline sends its own) makes a retry answer with the same entry. */
    suspend fun saveEntry(form: EntryForm, key: String? = null): EntrySaved {
        val payload = json.encodeToString(EntryForm.serializer(), form).toRequestBody(jsonType)
        val request = Request.Builder().url(url("/api/entries")).post(payload).apply {
            if (key != null) header("Idempotency-Key", key)
        }.build()
        return call(request, client, EntrySaved.serializer())
    }

    /** What a bill shared with people would do, with nothing saved; refused with the reason while it can't be saved. */
    suspend fun sharePreview(ask: SharePreviewAsk): SharePreview =
        post("/api/views/entry-share-preview", ask, SharePreviewAsk.serializer(), SharePreview.serializer())

    // ---- actions (step 3): each answers once the server has saved it; the screens then read the books again.

    suspend fun accountForm(accountId: String? = null): AccountFormView =
        get("/api/views/account-form", AccountFormView.serializer(), mapOf("account_id" to accountId))

    private suspend fun patch(path: String, payload: String) =
        call(Request.Builder().url(url(path)).patch(payload.toRequestBody(jsonType)).build(), client, JsonElement.serializer())

    suspend fun updateAccount(id: String, change: AccountUpdate) {
        patch("/api/accounts/$id", json.encodeToString(AccountUpdate.serializer(), change))
    }

    /** `close` or `reopen`. */
    suspend fun accountAction(id: String, action: String) {
        call(Request.Builder().url(url("/api/accounts/$id/$action")).post("{}".toRequestBody(jsonType)).build(), client, JsonElement.serializer())
    }

    suspend fun deleteAccount(id: String) = send(Request.Builder().url(url("/api/accounts/$id")).delete().build())

    suspend fun categoryForm(categoryId: String?, root: String = "expense"): CategoryFormView =
        get("/api/views/category-form", CategoryFormView.serializer(), mapOf("category_id" to categoryId, "root" to root))

    suspend fun updateCategory(id: String, change: CategoryUpdate) {
        // Nulls are left out of what is sent, but a colour going back to the icon's own is sent as null.
        val body = json.encodeToJsonElement(CategoryUpdate.serializer(), change).jsonObject.toMutableMap()
        if (change.sendsTint) body["tint"] = change.tint?.let { JsonPrimitive(it) } ?: JsonNull
        patch("/api/categories/$id", JsonObject(body).toString())
    }

    /** Removes an unused category for good, or closes one with history: the answer says which. */
    suspend fun deleteCategory(id: String): CategoryDeleted =
        call(Request.Builder().url(url("/api/categories/$id/delete")).post("{}".toRequestBody(jsonType)).build(), client, CategoryDeleted.serializer())

    suspend fun reopenCategory(id: String) {
        call(Request.Builder().url(url("/api/categories/$id/reopen")).post("{}".toRequestBody(jsonType)).build(), client, JsonElement.serializer())
    }

    suspend fun newAccount(body: NewAccount) {
        post("/api/accounts/", body, NewAccount.serializer(), JsonElement.serializer())
    }

    suspend fun newCategory(body: NewCategory) {
        post("/api/categories/", body, NewCategory.serializer(), JsonElement.serializer())
    }

    suspend fun proposalForm(id: String): ProposalFormView =
        get("/api/views/proposal-form", ProposalFormView.serializer(), mapOf("proposal_id" to id))

    suspend fun acceptBill(body: AcceptBill) {
        post("/api/proposals/accept", body, AcceptBill.serializer(), JsonElement.serializer())
    }

    suspend fun declineBill(id: String) {
        val payload = json.encodeToString(DeclineBill.serializer(), DeclineBill(id)).toRequestBody(jsonType)
        send(Request.Builder().url(url("/api/proposals/decline")).post(payload).build())
    }

    /** Settles up with a person, oldest amounts first: `received` when they pay you back, `sent` when you pay them. */
    suspend fun settle(contactId: String, body: Settle) {
        post("/api/contacts/$contactId/settlements", body, Settle.serializer(), JsonElement.serializer())
    }

    // ---- recurring

    suspend fun recurring(): RecurringView = get("/api/views/recurring", RecurringView.serializer())

    suspend fun saveRecurring(form: RecurringForm) {
        post("/api/recurring/form", form, RecurringForm.serializer(), JsonElement.serializer())
    }

    /** A blank recurring form, or a rule's ([recurringId]) as the form shows it. */
    suspend fun recurringForm(recurringId: String? = null): RecurringFormView =
        get("/api/views/recurring-form", RecurringFormView.serializer(), mapOf("recurring_id" to recurringId))

    /** Changes a rule into what the form now says; what it already recorded stays. */
    suspend fun updateRecurring(id: String, form: RecurringForm) {
        put("/api/recurring/$id/form", form, RecurringForm.serializer(), JsonElement.serializer())
    }

    /** The chips under the payee: names that match what is typed, or after an "@" people (`only` people: just them). */
    suspend fun payeeSuggestions(payee: String, peopleOnly: Boolean): PayeeSuggestions = get(
        "/api/transactions/payee-suggestions",
        PayeeSuggestions.serializer(),
        mapOf("payee" to payee, "only" to if (peopleOnly) "people" else null),
    )

    /** `pause`, `resume` or `skip` (leave the next one out). */
    suspend fun ruleAction(id: String, action: String) {
        val empty = "{}".toRequestBody(jsonType)
        call(Request.Builder().url(url("/api/recurring/$id/$action")).post(empty).build(), client, JsonElement.serializer())
    }

    /** Deletes a rule; what it already recorded stays. */
    suspend fun deleteRule(id: String) = send(Request.Builder().url(url("/api/recurring/$id")).delete().build())

    // ---- settings

    /** A page of finode on the web (the same address as the API), for what the app leaves to the web. */
    fun web(path: String): String = base.newBuilder().encodedPath(path).build().toString()

    suspend fun updateProfile(change: ProfileUpdate): ProfileRead {
        val payload = json.encodeToString(ProfileUpdate.serializer(), change).toRequestBody(jsonType)
        return call(Request.Builder().url(url("/api/profile/")).patch(payload).build(), client, ProfileRead.serializer())
    }

    suspend fun currencies(): List<CurrencyRead> = get("/api/profile/currencies", ListSerializer(CurrencyRead.serializer()))

    /** A file the server sends to download (export, backup): its name and its bytes. */
    suspend fun download(path: String, query: Map<String, String?> = emptyMap()): Pair<String, ByteArray> =
        withContext(Dispatchers.IO) {
            val response = try {
                client.newCall(Request.Builder().url(url(path, query)).get().build()).execute()
            } catch (_: IOException) {
                throw unreachable()
            }
            response.use { r ->
                if (!r.isSuccessful) throw refusal(r.code, r.body.string())
                val name = Regex("filename=\"([^\"]+)\"").find(r.header("Content-Disposition") ?: "")?.groupValues?.get(1)
                (name ?: path.substringAfterLast('/')) to r.body.bytes()
            }
        }

    /** Sends a file to import or restore: `dryRun` only says what it would do. */
    private suspend fun <T> upload(path: String, name: String, bytes: ByteArray, dryRun: Boolean, read: KSerializer<T>): T {
        val body = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("file", name, bytes.toRequestBody("application/octet-stream".toMediaType()))
            .build()
        val request = Request.Builder().url(url(path, mapOf("dry_run" to dryRun.toString()))).post(body).build()
        return call(request, client, read)
    }

    suspend fun importFile(name: String, bytes: ByteArray, dryRun: Boolean): ImportSummary =
        upload("/api/import", name, bytes, dryRun, ImportSummary.serializer())

    suspend fun restoreFile(name: String, bytes: ByteArray, dryRun: Boolean): RestoreSummary =
        upload("/api/restore", name, bytes, dryRun, RestoreSummary.serializer())

    // ---- tags

    suspend fun tags(): List<TagRead> = get("/api/tags/", ListSerializer(TagRead.serializer()))

    /** The tags the Add page's row offers: the payee's usual ones first, then the most recent. */
    suspend fun tagSuggestions(payee: String): List<String> =
        get("/api/tags/suggestions", ListSerializer(String.serializer()), mapOf("payee" to payee))

    /** Renames a tag; naming another of your tags merges the two. */
    suspend fun renameTag(name: String, to: String) {
        val payload = json.encodeToString(TagRename.serializer(), TagRename(to)).toRequestBody(jsonType)
        call(Request.Builder().url(url("/api/tags/$name")).patch(payload).build(), client, JsonElement.serializer())
    }

    suspend fun deleteTag(name: String) = send(Request.Builder().url(url("/api/tags/$name")).delete().build())
}
