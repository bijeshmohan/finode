package app.finode.data.api

import app.finode.BuildConfig
import app.finode.data.books.Action
import app.finode.data.books.AddAccount
import app.finode.data.books.AddCategory
import app.finode.data.books.AddEnvelope
import app.finode.data.books.AddContact
import app.finode.data.books.ArchiveContact
import app.finode.data.books.ChangeAccount
import app.finode.data.books.ChangeCategory
import app.finode.data.books.ChangeEntry
import app.finode.data.books.ChangeEnvelope
import app.finode.data.books.ChangeOpening
import app.finode.data.books.ChangeContact
import app.finode.data.books.CloseAccount
import app.finode.data.books.Copy
import app.finode.data.books.DeleteAccount
import app.finode.data.books.DeleteEntry
import app.finode.data.books.DeleteTag
import app.finode.data.books.Passing
import app.finode.data.books.BooksSize
import app.finode.data.books.ChangeSettings
import app.finode.data.books.Feed
import app.finode.data.books.LetGo
import app.finode.data.books.ListPages
import app.finode.data.books.MergeEnvelope
import app.finode.data.books.MoveForm
import app.finode.data.books.MoveMoney
import app.finode.data.books.NewContact
import app.finode.data.books.OpenBalance
import app.finode.data.books.OpeningChange
import app.finode.data.books.Pages
import app.finode.data.books.ContactChange
import app.finode.data.books.Record
import app.finode.data.books.Refused
import app.finode.data.books.Stored
import app.finode.data.books.RemoveCategory
import app.finode.data.books.RemoveEnvelope
import app.finode.data.books.RemoveContact
import app.finode.data.books.RenameTag
import app.finode.data.books.ReopenAccount
import app.finode.data.books.ReopenCategory
import app.finode.data.books.RestoreContact
import app.finode.data.books.Said
import app.finode.data.books.Settle
import app.finode.data.books.Settlement
import app.finode.data.books.Shelf
import app.finode.data.books.SortCategories
import app.finode.data.books.SortEnvelopes
import app.finode.data.books.SyncPage
import app.finode.data.books.SyncSend
import app.finode.data.books.SyncSent
import app.finode.data.books.Waiting
import app.finode.data.books.unsent
import app.finode.entry.TagRules
import java.io.IOException
import java.time.LocalDate
import java.util.Base64
import java.util.UUID
import java.util.concurrent.TimeUnit
import kotlin.coroutines.CoroutineContext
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
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.Authenticator
import okhttp3.Call
import okhttp3.Callback
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.Route

/** The app's version and build, as the store and a person asking for help name them. */
val appVersion = "${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})"

/** Pages open on the copy the phone kept of them, then read the server behind it (2026-12-13: the apps should feel
 * instant). While this is in the coroutine's context, a read answers from the copy kept on the phone without asking
 * the server, and throws when there is none. It names itself as its key only once it exists: handed to a parent's
 * constructor it would still be null, and every page would crash as it opened (2026-12-24). */
object SavedFirst : CoroutineContext.Element, CoroutineContext.Key<SavedFirst> {
    override val key: CoroutineContext.Key<*> get() = this
}

/** The copy of a read kept on the phone, or null when there is none: [load] is the same call a page makes. */
suspend fun <T> savedCopy(load: suspend () -> T): T? =
    try {
        withContext(SavedFirst) { load() }
    } catch (_: ApiError) {
        null
    } catch (_: kotlinx.serialization.SerializationException) {
        null
    }

/** A refusal in the server's own words ({"detail": ...}), or a plain network failure ([offline]). [pending] is what a
 * sign-in's second step goes on with (`code-needed`), [update] where a newer version of the app is (`app-too-old`). */
class ApiError(
    message: String,
    val status: Int = 0,
    val code: String? = null,
    val offline: Boolean = false,
    val pending: String? = null,
    val update: String? = null,
) : Exception(message)

/** The server takes only newer versions of the app; [update] is where they are, when it knows. */
data class OldVersion(val update: String?)

private const val UNREACHABLE = "Can't reach finode. Check your connection and try again."

private fun unreachable() = ApiError(UNREACHABLE, offline = true)

/** Where the sign-in is kept between runs. */
interface SignInStore {
    fun load(): TokenPair?
    fun save(tokens: TokenPair)
    fun clear()
}

/** What the phone and the account have in their books, when both have some. */
data class TwoBooks(val phone: BooksSize, val account: BooksSize)

/** The JSON API under /api, signed in with the bearer token from /api/auth/token (renewed with the refresh token when
 * the server answers 401). Every call runs off the main thread. The books are kept on the phone (on [shelf]) and the
 * pages and forms worked out from them; Home, which the server still answers, is kept in [cache] and read from there while
 * there is no network. What the person does is done to the books on the phone and sent from there ([toSend] asks for that
 * to happen even when the app is closed). */
class Api(
    baseUrl: String,
    private val tokens: SignInStore,
    private val cache: ViewCache? = null,
    shelf: Shelf? = null,
    private val currencyFile: () -> String = { "[]" },
    private val toSend: () -> Unit = {},
    http: OkHttpClient = OkHttpClient(),
) {
    private val base: HttpUrl = baseUrl.trimEnd('/').toHttpUrl()
    private val json = Json { ignoreUnknownKeys = true; explicitNulls = false; encodeDefaults = true }
    private val jsonType = "application/json".toMediaType()

    private val signedInState = MutableStateFlow(tokens.load() != null)

    /** False once the person signs out or the refresh token stops working: the app shows its sign-in again. */
    val signedIn: StateFlow<Boolean> = signedInState

    private val oldState = MutableStateFlow<OldVersion?>(null)

    /** Set while this version is too old to sync with the server; nothing on the phone changes. */
    val old: StateFlow<OldVersion?> = oldState

    private val plain = http.newBuilder().callTimeout(30, TimeUnit.SECONDS)
        // Which app and version asks, for the server's log.
        .addInterceptor { it.proceed(it.request().newBuilder().header("X-Finode-Client", "android/$appVersion").build()) }
        .build()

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
    }

    /** The renewed pair, or null when the server refuses the sign-in. No network (IOException) is not a refusal, nor is
     * a server in trouble: both reach the call as being offline, and the person stays signed in. */
    private fun refresh(refreshToken: String): TokenPair? {
        val body = json.encodeToString(RefreshBody.serializer(), RefreshBody(refreshToken)).toRequestBody(jsonType)
        val request = Request.Builder().url(url("/api/auth/token/refresh")).post(body).build()
        return plain.newCall(request).execute().use { r ->
            when {
                r.isSuccessful -> json.decodeFromString(TokenPair.serializer(), r.body.string())
                r.code == 401 -> null
                else -> throw IOException("finode is having trouble (${r.code})")
            }
        }
    }

    /** After a page where the account can be deleted: signs out, leaving nothing on the phone, if the sign-in is gone. */
    suspend fun leaveIfDeleted() = withContext(Dispatchers.IO) {
        val gone = synchronized(this@Api) {
            val current = tokens.load() ?: return@withContext
            try {
                val renewed = refresh(current.refreshToken)
                if (renewed != null) tokens.save(renewed)
                renewed == null
            } catch (_: IOException) {
                false
            }
        }
        if (gone) signOut()
    }

    /** Ends a sign-in at the server as well, so a copy of it is worth nothing. Nobody waits for it: with no network the
     * phone has still let go of it, and that is what the person asked for. */
    private fun endAtServer(pair: TokenPair) {
        val body = json.encodeToString(RefreshBody.serializer(), RefreshBody(pair.refreshToken)).toRequestBody(jsonType)
        plain.newCall(Request.Builder().url(url("/api/auth/token/sign-out")).post(body).build()).enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) = Unit
            override fun onResponse(call: Call, response: Response) = response.close()
        })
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

    /** The person's books on this phone, brought up to date from the server's change feed. */
    private val books: Copy? = shelf?.let { kept ->
        Copy(kept, feed = ServerFeed(client))
    }

    /** The change feed, asked as whoever [http] is signed in as. */
    private inner class ServerFeed(private val http: OkHttpClient) : Feed {
        override suspend fun read(epoch: String?, after: Long): SyncPage {
            val query = if (epoch == null) emptyMap() else mapOf("epoch" to epoch, "after" to after.toString())
            return heard { call(Request.Builder().url(url("/api/sync", query)).get().build(), http, SyncPage.serializer()) }
        }

        override suspend fun send(change: SyncSend): SyncSent {
            val payload = json.encodeToString(SyncSend.serializer(), change).toRequestBody(jsonType)
            return heard { answer(Request.Builder().url(url("/api/sync")).post(payload).build(), http, SyncSent.serializer()) }
        }

        /** The feed is what tells an app too old for the server, and that it no longer is. */
        private suspend fun <T> heard(ask: suspend () -> T): T =
            try {
                ask().also { oldState.value = null }
            } catch (e: ApiError) {
                if (e.code == "app-too-old") oldState.value = OldVersion(e.update)
                throw e
            }
    }

    /** What was done on this phone and is not back from the server yet, oldest first. */
    val waiting: StateFlow<List<Waiting>> = books?.waiting ?: MutableStateFlow(emptyList())

    /** Sends what waits and reads what changed. False while something still waits to be sent. */
    suspend fun sendWaiting(): Boolean = withContext(Dispatchers.IO) {
        val copy = books?.takeIf { signedIn.value } ?: return@withContext true
        copy.pages() // opens the books: what waits is read with them
        copy.sync()
        copy.waiting.value.unsent().isEmpty()
    }

    /** Does something to the books on the phone, to be sent when it can be. False while the phone has no books yet: only
     * the server can do it then. */
    private suspend fun make(vararg actions: Action, seen: String? = null): Boolean = withContext(Dispatchers.IO) {
        val made = try {
            books?.belongTo(tokens.load()?.let { personOf(it.accessToken) })
            books?.make(actions.toList(), seen) == true
        } catch (e: Refused) {
            throw ApiError(e.message ?: "Something went wrong.", 400)
        } catch (_: RuntimeException) {
            // The phone cannot keep it (no room left): the server may, once someone is signed in.
            if (tokens.load() == null) throw ApiError("finode couldn’t save that on this phone. Free some space, then try again.")
            false
        }
        if (made) toSend()
        made
    }

    /** What the phone has of an entry right now, taken just before reading it to show or change it: a change says what it
     * was made from, so nothing done elsewhere meanwhile is written over unseen. */
    suspend fun seen(entryId: String): String? = withContext(Dispatchers.IO) { books?.seen(entryId) }

    /** What a change made here says, for the person to decide on one that is stuck. */
    suspend fun said(change: Waiting): Said? = local(now = true) { it.forms.said(change.action) }

    /** A change that is stuck: `again` sends it over what the server has, otherwise it is dropped. */
    suspend fun decide(change: Waiting, again: Boolean) = withContext(Dispatchers.IO) {
        if (again) books?.again(change.key) else books?.giveUp(change.key)
        if (again) toSend()
    }

    /** Brings the books on the phone up to date; true when that changed them. The first time, downloads them all. */
    suspend fun refreshBooks(): Boolean = withContext(Dispatchers.IO) {
        val copy = books?.takeIf { signedIn.value } ?: return@withContext false
        val before = copy.revision
        copy.freshen()
        copy.revision != before
    }

    /** Whether the phone has the books, so the pages worked out from them need no saved copy. */
    val hasBooks: Boolean get() = books?.revision != null

    /** Clears away saved answers a month old, once the phone has the books and has just read the rest again. */
    suspend fun forgetOldCopies() = withContext(Dispatchers.IO) {
        if (hasBooks) cache?.forgetBefore(System.currentTimeMillis() - TimeUnit.DAYS.toMillis(30))
    }

    /** A page worked out from the books on the phone, up to date when the server can be reached; null while the phone
     * has no books yet (the server's page is read then). Straight from the phone under [SavedFirst], and for what
     * must not wait at all ([now]). */
    private suspend fun <T> local(now: Boolean = false, work: (Pages) -> T?): T? = withContext(Dispatchers.IO) {
        val copy = books ?: return@withContext null
        if (copy.pages() == null) return@withContext null
        if (!now && signedIn.value && coroutineContext[SavedFirst] == null) copy.freshen()
        copy.pages()?.let(work)
    }

    private suspend fun <T> call(request: Request, http: OkHttpClient, read: KSerializer<T>): T =
        if (request.method == "GET" || http !== client) answer(request, http, read) else inOrder { answer(request, http, read) }

    private suspend fun <T> answer(request: Request, http: OkHttpClient, read: KSerializer<T>): T =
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
    private suspend fun send(request: Request) = inOrder { tell(request) }

    private suspend fun tell(request: Request, http: OkHttpClient = client) = withContext(Dispatchers.IO) {
        val response = try {
            http.newCall(request).execute()
        } catch (_: IOException) {
            throw unreachable()
        }
        response.use { r -> if (!r.isSuccessful) throw refusal(r.code, r.body.string()) }
    }

    /** Says that finode crashed, without who says so. On its own, apart from the books: it neither waits for what is still
     * to be sent nor has the pages read again. */
    suspend fun crashed(report: CrashReport) {
        val payload = json.encodeToString(CrashReport.serializer(), report).toRequestBody(jsonType)
        tell(Request.Builder().url(url("/api/crashes")).post(payload).build(), plain)
    }

    /** Something only the server does, after what was done on the phone before it: it may be about the same entry. */
    private suspend fun <T> inOrder(write: suspend () -> T): T {
        if (waiting.value.unsent().isNotEmpty()) sendWaiting()
        try {
            return write()
        } finally {
            books?.touch() // saved, refused or never answered: the books may have changed
        }
    }

    /** The server's message: {"detail": "..."}, {"detail": {"message", "code"}} or a 422 list of field errors. */
    private fun refusal(status: Int, text: String): ApiError {
        val detail = runCatching { json.parseToJsonElement(text).jsonObject["detail"] }.getOrNull()
        return when (detail) {
            is JsonPrimitive -> ApiError(detail.content, status)
            is JsonObject -> ApiError(
                detail["message"]?.jsonPrimitive?.content ?: "Something went wrong.",
                status,
                detail["code"]?.jsonPrimitive?.contentOrNull,
                pending = detail["pending"]?.jsonPrimitive?.contentOrNull,
                update = detail["update_url"]?.jsonPrimitive?.contentOrNull,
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

    private suspend fun <B, T> post(
        path: String,
        body: B,
        write: KSerializer<B>,
        read: KSerializer<T>,
        http: OkHttpClient = client,
        query: Map<String, String?> = emptyMap(),
    ): T {
        val payload = json.encodeToString(write, body).toRequestBody(jsonType)
        return call(Request.Builder().url(url(path, query)).post(payload).build(), http, read)
    }

    /** Signs in and turns sync on. When the phone and the account both have books, nothing is changed yet: the answer says
     * how much is in each, and [keep] goes on with the ones the person picks. With two-step sign-in it is refused as
     * `code-needed`, and [giveCode] goes on. */
    suspend fun signIn(email: String, password: String): TwoBooks? {
        val pair = try {
            post("/api/auth/token", SignInBody(email.trim(), password), SignInBody.serializer(), TokenPair.serializer(), plain)
        } catch (e: ApiError) {
            half = e.pending?.let { it to password }
            throw e
        }
        return begin(pair, password)
    }

    /** A sign-in whose password was right and which waits for the code of the person's authenticator app: what the server
     * gave for it, and the password. */
    private var half: Pair<String, String>? = null

    /** The second step: the code the person's authenticator app shows. */
    suspend fun giveCode(code: String): TwoBooks? {
        val (pending, password) = half ?: throw ApiError("That took too long. Please sign in again.", code = "session-ended")
        val pair = post("/api/auth/token/code", SignInCodeBody(pending, code), SignInCodeBody.serializer(), TokenPair.serializer(), plain)
        half = null
        return begin(pair, password)
    }

    // The sign-in's own questions have nothing to do with the books: nothing is sent before them, and nothing kept.
    private suspend fun <T> asked(path: String, read: KSerializer<T>): T = answer(Request.Builder().url(url(path)).get().build(), client, read)

    private suspend fun <T> told(path: String, payload: String, read: KSerializer<T>): T =
        answer(Request.Builder().url(url(path)).post(payload.toRequestBody(jsonType)).build(), client, read)

    /** Whether signing in asks for a code as well. Only the server knows, so with no network this fails. */
    suspend fun twoStep(): Boolean = asked("/api/auth/two-step", TwoStepRead.serializer()).on

    /** A key for the person's authenticator app; nothing changes until a code from it comes back. */
    suspend fun startTwoStep(): TwoStepSetup = told("/api/auth/two-step/start", "", TwoStepSetup.serializer())

    /** Turns it on with the first code for the key [factorId], or off with a code when there is none. Answers whether it
     * is on now. The other devices are signed out as it is turned on. */
    suspend fun turnTwoStep(factorId: String?, code: String): Boolean {
        val body = json.encodeToString(TwoStepBody.serializer(), TwoStepBody(factorId, code))
        val answer = told("/api/auth/two-step/${if (factorId == null) "off" else "on"}", body, TwoStepChanged.serializer())
        answer.session?.let {
            withContext(Dispatchers.IO) {
                synchronized(this@Api) {
                    tokens.save(it)
                    signedInState.value = true
                }
            }
        }
        return answer.on
    }

    suspend fun signOutOthers() = tell(Request.Builder().url(url("/api/auth/sign-out-others")).post("".toRequestBody(jsonType)).build())

    /** Someone who signed in, before any of it is kept: their books as the server has them, read whole. */
    private inner class Joining(val pair: TokenPair, val password: String) {
        val who = personOf(pair.accessToken)
        val http: OkHttpClient = plain.newBuilder().callTimeout(5, TimeUnit.MINUTES).readTimeout(5, TimeUnit.MINUTES).addInterceptor {
            it.proceed(it.request().newBuilder().header("Authorization", "Bearer ${pair.accessToken}").build())
        }.build()
        private var shelf = Passing()
        lateinit var theirs: Copy
            private set
        val rows: Stored get() = shelf.stored ?: throw ApiError("Something went wrong.")

        /** Reads the account's books, all of them. */
        suspend fun read() {
            shelf = Passing()
            theirs = Copy(shelf, feed = ServerFeed(http))
            theirs.sync()
            if (theirs.pages() == null) throw ApiError("finode couldn't read your account's books. Please try again.")
        }
    }

    private var joining: Joining? = null

    /** Someone signed in: the phone's books and the account's become the same ones, and only then is the sign-in kept. A
     * phone that stops before that still has its own books as they were. */
    private suspend fun begin(pair: TokenPair, password: String): TwoBooks? = withContext(Dispatchers.IO) {
        val join = Joining(pair, password)
        val copy = books
        copy?.pages()
        if (copy == null || (join.who != null && copy.owner == join.who)) { // signing in again: what waits is sent
            copy?.touch()
            stay(pair)
            return@withContext null
        }
        join.read()
        val here = copy.size
        val there = join.theirs.size
        when {
            there == null && copy.pages() != null -> hand(copy, join, instead = false)
            here == null || copy.sameAs(join.theirs) -> take(copy, join)
            else -> {
                joining = join
                return@withContext TwoBooks(here, there!!)
            }
        }
        null
    }

    /** Gives the account the phone's books, [instead] of its own (which takes the password), and reads them back: from
     * then on both go by the server's names. */
    private suspend fun hand(copy: Copy, join: Joining, instead: Boolean) {
        val file = copy.backup() ?: throw ApiError("Something went wrong.")
        val body = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("file", "backup.json", file.encodeToByteArray().toRequestBody("application/octet-stream".toMediaType()))
            .apply { if (instead) addFormDataPart("password", join.password) }
            .build()
        val answer = call(Request.Builder().url(url("/api/restore")).post(body).build(), join.http, RestoreSummary.serializer())
        answer.errors.firstOrNull()?.let { throw ApiError(it) }
        join.read()
        take(copy, join)
    }

    private fun take(copy: Copy, join: Joining) {
        copy.take(join.rows, join.who)
        joining = null
        stay(join.pair)
    }

    private fun stay(pair: TokenPair) {
        cache?.clear()
        tokens.save(pair)
        signedInState.value = true
    }

    /** The books that [keep] would leave behind, as a backup file: its name and what is in it. */
    suspend fun leftBehind(phones: Boolean): Pair<String, ByteArray> = withContext(Dispatchers.IO) {
        val join = joining ?: throw ApiError("Something went wrong.")
        backupFile(if (phones) join.theirs else books, if (phones) "account" else "phone")
    }

    /** Goes on with one of the two: the phone's books take the place of the account's, or the other way round. */
    suspend fun keep(phones: Boolean) = withContext(Dispatchers.IO) {
        val join = joining ?: throw ApiError("Something went wrong.")
        val copy = books ?: throw ApiError("Something went wrong.")
        if (phones) hand(copy, join, instead = true) else take(copy, join)
    }

    /** Neither: the phone stays as it was, not signed in. */
    fun keepNeither() {
        joining?.let { endAtServer(it.pair) }
        joining = null
    }

    /** Turns sync off: the books stay on this phone, with what was not sent yet, and the account's stay on the server. */
    suspend fun stopSync() = withContext(Dispatchers.IO) {
        try {
            sendWaiting()
        } catch (_: ApiError) {
            // What the server does not get stays here with the rest.
        }
        if (books?.part() == false) throw ApiError("Your books aren't on this phone yet. Try again once they are.")
        cache?.clear()
        val ended = synchronized(this@Api) { tokens.load().also { signOutLocally() } }
        ended?.let(::endAtServer)
        Unit
    }

    private fun backupFile(copy: Copy?, of: String? = null): Pair<String, ByteArray> {
        val text = copy?.backup() ?: throw ApiError("Your books aren't on this phone yet. Try again once they are.")
        return listOfNotNull("finode-backup", of, LocalDate.now()).joinToString("-") + ".json" to text.encodeToByteArray()
    }

    /** The books as a file other programs read: `csv` for a spreadsheet, or a `ledger` journal. Made on the phone. */
    suspend fun export(kind: String): Pair<String, ByteArray> {
        val text = local { with(it.export) { if (kind == "csv") csv() else journal() } } ?: return download("/api/export", mapOf("format" to kind))
        return "finode-${today()}.$kind" to text.encodeToByteArray()
    }

    /** Everything in the books, as a file: made on the phone, whether they are synced or not. */
    suspend fun backup(): Pair<String, ByteArray> {
        refreshBooks()
        return if (hasBooks) withContext(Dispatchers.IO) { backupFile(books) } else download("/api/backup")
    }

    /** Whose token it is: the id in it, the same at every sign-in. */
    private fun personOf(token: String): String? = runCatching {
        val claims = Base64.getUrlDecoder().decode(token.split('.')[1]).decodeToString()
        json.parseToJsonElement(claims).jsonObject.getValue("sub").jsonPrimitive.content
    }.getOrNull()

    /** What the sign-in screen offers on this server (sign-up may be by invite, open or off). */
    suspend fun options(): AuthOptions =
        call(Request.Builder().url(url("/api/auth/options")).get().build(), plain, AuthOptions.serializer())

    /** Signs up, for an account that has no books yet: the phone's become its books. With an invite code the person is signed
     * in straight away (or signs in next, when that failed); where sign-up is open a code is emailed, and [confirmSignUp] finishes with it. */
    suspend fun signUp(body: SignUpBody): SignUpOutcome {
        val answer = post("/api/auth/token/sign-up", body.copy(email = body.email.trim()), SignUpBody.serializer(), TokenSignUpResult.serializer(), plain)
        if (answer.checkEmail) return SignUpOutcome.CodeEmailed
        begin(answer.session ?: return SignUpOutcome.SignInNext, body.password)
        return SignUpOutcome.SignedIn
    }

    /** Finishes an open sign-up with the emailed code. The account keeps the password sent here. */
    suspend fun confirmSignUp(email: String, code: String, password: String) {
        val body = SignUpConfirmBody(email.trim(), code, password)
        begin(post("/api/auth/token/sign-up/confirm", body, SignUpConfirmBody.serializer(), TokenPair.serializer(), plain), password)
    }

    /** Emails a new sign-up code. */
    suspend fun sendSignUpCode(email: String) {
        post("/api/auth/token/sign-up/code", SignUpCodeBody(email.trim()), SignUpCodeBody.serializer(), JsonElement.serializer(), plain)
    }

    /** The account is gone: nothing of the person's stays on the phone (the books, what was not sent yet, saved screens). */
    fun signOut() {
        books?.forget()
        cache?.clear()
        signOutLocally()
    }

    suspend fun session(): SessionRead = sessionOrSaved().first

    /** The session, and whether it is the copy kept on the phone (so its day may be an old one). */
    suspend fun sessionOrSaved(): Pair<SessionRead, Boolean> =
        if (!signedIn.value) SessionRead(today = today()) to false else fetch("/api/auth/session", SessionRead.serializer())

    suspend fun profile(): ProfileRead = local(now = true) { it.profile } ?: get("/api/profile/", ProfileRead.serializer())

    /** Whether the books are only this phone's. A phone that is not signed in has the server's when its sign-in ran out. */
    suspend fun ownBooks(): Boolean = withContext(Dispatchers.IO) { books?.own == true }

    /** Whether anything was put in the books yet, or an account's are here. */
    suspend fun begun(): Boolean = withContext(Dispatchers.IO) { books?.let { !it.own || it.size != null } != false }

    /** Opens the books: the phone's, or new ones in [currency] when it has none and nobody is signed in. False when the
     * phone can't open what it has just now. */
    suspend fun open(currency: suspend () -> String): Boolean = withContext(Dispatchers.IO) {
        val copy = books ?: return@withContext true
        copy.pages() != null || signedIn.value || copy.begin(currency())
    }

    suspend fun home(): HomeView = local { it.envelopes.glance() } ?: get("/api/views/home", HomeView.serializer())

    /** A month's list: at least [shown] of its entries, read together, as an account's page is. */
    suspend fun transactions(month: String? = null, shown: Int = 0, filter: ListFilter = ListFilter()): TransactionsView {
        val atLeast = maxOf(ListPages.PAGE, shown)
        local { it.lists.transactions(month, filter, limit = atLeast) }?.let { return it }
        suspend fun read(offset: Int) = get(
            "/api/views/transactions",
            TransactionsView.serializer(),
            mapOf(
                "month" to month,
                "offset" to offset.toString(),
                "limit" to minOf(100, atLeast - offset).toString(),
                "tag" to filter.tag,
                "account" to filter.account,
                "category" to filter.category,
                "merchant" to filter.merchant,
            ),
        )
        var page = read(0)
        while (page.rows.size < minOf(atLeast, page.total)) {
            val next = read(page.rows.size)
            if (next.rows.isEmpty()) break
            page = page.copy(rows = page.rows + next.rows, days = page.days + next.days)
        }
        return page
    }

    suspend fun transactionFilters(): FilterOptions = local { it.lists.filters() } ?: get("/api/views/transaction-filters", FilterOptions.serializer())

    /** The Envelopes page and one envelope's page (classic envelopes, 2026-12-17). */
    suspend fun envelopes(): EnvelopesView = local { it.sorting.envelopes() } ?: get("/api/views/envelopes", EnvelopesView.serializer())

    suspend fun envelope(envelopeId: String, month: String? = null): EnvelopeView =
        local { it.envelopes.envelope(envelopeId, month) }
            ?: get("/api/views/envelope/$envelopeId", EnvelopeView.serializer(), mapOf("month" to month))

    /** Moves money into, between or out of envelopes; refused, in the server's words, when it would leave one short
     * unless [EnvelopeMoveBody.allowShort]. */
    suspend fun moveEnvelopeMoney(body: EnvelopeMoveBody) {
        if (make(moving(body.amount, body.fromEnvelopeId, body.toEnvelopeId, body.allowShort))) return
        post("/api/envelopes/moves", body, EnvelopeMoveBody.serializer(), JsonElement.serializer())
    }

    /** Money moved between envelopes today. */
    private fun moving(amount: String, from: String?, to: String?, allowShort: Boolean = false): Action {
        return MoveMoney(newId(), MoveForm(today(), from, to, amount, allowShort = allowShort))
    }

    private fun newId() = UUID.randomUUID().toString()

    /** The day it is now, as the pages count it. It moves on with the phone's own when the server can't be asked. */
    suspend fun day(): String = withContext(Dispatchers.IO) { today() }

    private fun today(): String = (books?.pages()?.today ?: LocalDate.now()).toString()

    /** What Opening Balances is called on this phone (see `AddAccount`). */
    private fun openingBalances(): String = books?.pages()?.openingBalances ?: newId()

    /** Fills several envelopes at once from Unallocated. */
    suspend fun fillEnvelopes(fills: Map<String, String>) {
        if (make(*fills.map { (envelope, amount) -> moving(amount, from = null, to = envelope) }.toTypedArray())) return
        post("/api/envelopes/fill", EnvelopeFillBody(fills), EnvelopeFillBody.serializer(), JsonElement.serializer())
    }

    /** To sort (2026-12-20): entries not all in envelopes, or with a part on no category. */
    suspend fun toSort(): ToSortView = local { it.sorting.toSort() } ?: get("/api/views/to-sort", ToSortView.serializer())

    /** An entry's whole category split; what the parts leave waits on its root. */
    suspend fun setEntryCategories(transactionId: String, parts: List<CategoryPartBody>, seen: String? = null) {
        if (make(SortCategories(transactionId, 0, parts), seen = seen)) return
        put("/api/transactions/$transactionId/categories", CategorySplitBody(parts), CategorySplitBody.serializer(), JsonElement.serializer())
    }

    /** An entry's whole envelope split; what the parts leave is in no envelope. */
    suspend fun setEntryEnvelopes(transactionId: String, parts: List<EnvelopePartBody>, seen: String? = null) {
        if (make(SortEnvelopes(transactionId, 0, parts), seen = seen)) return
        put("/api/envelopes/entries/$transactionId", EnvelopeSplitBody(parts), EnvelopeSplitBody.serializer(), JsonElement.serializer())
    }

    /** The open categories of a kind (`expense` or `income`), for a split's choices. */
    suspend fun categoryChoices(kind: String): List<PickOption> = local { it.forms.categories(kind) }
        ?: get("/api/categories/", ListSerializer(CategoryRead.serializer()), mapOf("kind" to kind))
            .filter { it.systemKey == null && it.closedOn == null }
            .map { PickOption(it.id, it.name, icon = it.icon, tint = it.tint) }

    /** An envelope's own fields, and adding, changing or removing one (envelopes are apart from categories). */
    suspend fun envelopeInfo(id: String): EnvelopeInfo = local { it.books.envelope(id) } ?: get("/api/envelopes/$id", EnvelopeInfo.serializer())

    suspend fun newEnvelope(body: NewEnvelope) {
        if (make(AddEnvelope(newId(), body))) return
        post("/api/envelopes/", body, NewEnvelope.serializer(), JsonElement.serializer())
    }

    /** Only what the person changed: the last to change something of it is right. */
    suspend fun updateEnvelope(id: String, change: CategoryUpdate) {
        if (change == CategoryUpdate() || make(ChangeEnvelope(id, change))) return
        patch("/api/envelopes/$id", json.encodeToString(CategoryUpdate.serializer(), change))
    }

    /** What making an envelope part of another would do; nothing is changed. */
    suspend fun envelopeMerge(id: String, into: String): EnvelopeMerge = local { it.books.merge(id, into) } ?: merge(id, into, dryRun = true)

    /** Makes an envelope part of another. */
    suspend fun mergeEnvelope(id: String, into: String) {
        if (!make(MergeEnvelope(id, into))) merge(id, into, dryRun = false)
    }

    private suspend fun merge(id: String, into: String, dryRun: Boolean) = post(
        "/api/envelopes/$id/merge",
        EnvelopeMergeBody(into),
        EnvelopeMergeBody.serializer(),
        EnvelopeMerge.serializer(),
        query = mapOf("dry_run" to dryRun.toString()),
    )

    /** Removes an unused envelope for good, or closes one with history: the answer says which. */
    suspend fun deleteEnvelope(id: String): EnvelopeDeleted {
        val used = local(now = true) { it.books.envelopeUsed(id) }
        if (used != null && make(RemoveEnvelope(id, today(), newId()))) return EnvelopeDeleted(if (used) "closed" else "deleted")
        return call(Request.Builder().url(url("/api/envelopes/$id")).delete().build(), client, EnvelopeDeleted.serializer())
    }

    suspend fun accounts(): AccountsView = local { it.accounts.accounts() } ?: get("/api/views/accounts", AccountsView.serializer())

    /** The categories of one kind: `expense` (spending) or `income` (earning). */
    suspend fun categories(tab: String): CategoriesView =
        local { it.sorting.categories(tab) } ?: get("/api/views/categories", CategoriesView.serializer(), mapOf("tab" to tab))

    /** An account's page: `cycle` (a statement date) picks a card's billing cycle, `month` a Cash account's month. At
     * least [shown] of its entries, read together: a part kept from an earlier read goes stale when the books change. */
    suspend fun account(id: String, shown: Int = 0, cycle: String? = null, month: String? = null): AccountView {
        local { it.accounts.account(id, cycle = cycle, month = month, atLeast = shown) }?.let { return it }
        suspend fun read(offset: Int) = get(
            "/api/views/accounts/$id",
            AccountView.serializer(),
            mapOf("offset" to offset.takeIf { it > 0 }?.toString(), "cycle" to cycle, "month" to month),
        )
        var page = read(0)
        while (page.hasMore && page.nextOffset < shown) {
            val next = read(page.nextOffset)
            page = page.copy(entries = page.entries + next.entries, hasMore = next.hasMore, nextOffset = next.nextOffset)
        }
        return page
    }

    suspend fun category(id: String, month: String?): CategoryView =
        local { it.sorting.category(id, month) } ?: get("/api/views/categories/$id", CategoryView.serializer(), mapOf("month" to month))

    /** `show`: all, owed (they owe you), owe (you owe them) or archived. */
    suspend fun contacts(show: String = "all"): ContactsView =
        local { it.contacts.contacts(show) } ?: get("/api/views/contacts", ContactsView.serializer(), mapOf("show" to show))

    suspend fun contactEntry(contactId: String, transactionId: String): ContactEntryView =
        local { it.contacts.entry(contactId, transactionId) }
            ?: get("/api/views/contacts/$contactId/entries/$transactionId", ContactEntryView.serializer())

    suspend fun addContact(body: ContactWrite) {
        val id = newId()
        val opening = body.opening?.let { OpenBalance(newId(), id, openingBalances(), it) }
        if (make(AddContact(id, NewContact(body.name, body.email, body.phone, body.notes)), *listOfNotNull(opening).toTypedArray())) return
        post("/api/contacts/", body, ContactWrite.serializer(), JsonElement.serializer())
    }

    /** Only what the person changed: the last to change something of it is right. */
    suspend fun updateContact(id: String, change: ContactChange) {
        if (change == ContactChange() || make(ChangeContact(id, change))) return
        patch("/api/contacts/$id", json.encodeToString(ContactChange.serializer(), change))
    }

    /** `archive` or `restore`. */
    suspend fun contactAction(id: String, action: String) {
        if (make(if (action == "archive") ArchiveContact(id) else RestoreContact(id))) return
        post("/api/contacts/$id/$action", JsonObject(emptyMap()), JsonObject.serializer(), JsonElement.serializer())
    }

    /** Removes someone never dealt with; anyone else is archived. The answer says which: deleted or archived. */
    suspend fun removeContact(id: String): String {
        val known = local(now = true) { it.dealings.dealtWith(id) }
        if (known != null && make(RemoveContact(id))) return if (known) "archived" else "deleted"
        return call(Request.Builder().url(url("/api/contacts/$id")).delete().build(), client, ContactDeleted.serializer()).outcome
    }

    suspend fun openingForm(contactId: String, transactionId: String? = null): OpeningFormView =
        local { it.dealings.opening(contactId, transactionId) }
            ?: get("/api/views/opening-form", OpeningFormView.serializer(), mapOf("contact_id" to contactId, "transaction_id" to transactionId))

    suspend fun addOpening(contactId: String, body: OpeningBalance) {
        if (make(OpenBalance(newId(), contactId, openingBalances(), body))) return
        post("/api/contacts/$contactId/opening-balance", body, OpeningBalance.serializer(), JsonElement.serializer())
    }

    suspend fun updateOpening(transactionId: String, change: OpeningChange, seen: String? = null) {
        if (change == OpeningChange() || make(ChangeOpening(transactionId, 0, change), seen = seen)) return
        patch("/api/transfers/$transactionId", json.encodeToString(OpeningChange.serializer(), change))
    }

    suspend fun forgiveForm(contactId: String, outside: Boolean = false): ForgiveFormView = local { it.dealings.forgive(contactId, outside) }
        ?: get("/api/views/contacts/$contactId/forgive", ForgiveFormView.serializer(), mapOf("outside" to if (outside) "true" else null))

    suspend fun forgive(contactId: String, body: Forgive) {
        if (make(LetGo(newId(), contactId, body))) return
        post("/api/contacts/$contactId/forgive", body, Forgive.serializer(), JsonElement.serializer())
    }

    /** Undoes an entry with a contact: it goes, and what it moved goes back. */
    suspend fun reverseEntry(contactId: String, transactionId: String, seen: String? = null) {
        if (make(DeleteEntry(transactionId, 0), seen = seen)) return
        send(Request.Builder().url(url("/api/contacts/$contactId/entries/$transactionId/reverse")).post("{}".toRequestBody(jsonType)).build())
    }

    suspend fun contact(id: String): ContactView = local { it.contacts.contact(id) } ?: get("/api/views/contacts/$id", ContactView.serializer())

    suspend fun todo(): TodoView = local { it.entries.todo() } ?: get("/api/views/todo", TodoView.serializer())

    suspend fun comingUp(): ComingUpView = local { it.entries.comingUp() } ?: get("/api/views/coming-up", ComingUpView.serializer())

    suspend fun entry(id: String): TransactionDetails =
        local { it.entries.entry(id) } ?: get("/api/views/transactions/$id", TransactionDetails.serializer())

    /** An entry with what [seen] says of it, both of the same moment: what is done from its page is done to just that. */
    suspend fun entrySeen(id: String): Pair<String?, TransactionDetails> {
        val read = entry(id) // brings the books up to date first
        val (pages, seen) = withContext(Dispatchers.IO) { books?.look(id) } ?: return null to read
        return pages.entries.entry(id)?.let { seen to it } ?: (null to read)
    }

    /** Deletes an entry for good (finode keeps no history). */
    suspend fun deleteEntry(id: String, seen: String? = null) {
        if (!make(DeleteEntry(id, 0), seen = seen)) send(Request.Builder().url(url("/api/transactions/$id")).delete().build())
    }

    /** Where the Add screen starts: an entry to edit, or a new one started from somewhere (`ask`: pay, amount…). */
    suspend fun entryForm(transactionId: String? = null, ask: Map<String, String> = emptyMap()): EntryFormView =
        local { it.forms.entry(transactionId, ask) } ?: get("/api/views/entry-form", EntryFormView.serializer(), ask + mapOf("transaction_id" to transactionId))

    /** Changes an entry into what the form now says, all of it or nothing. */
    suspend fun updateEntry(id: String, form: EntryForm, seen: String? = null) {
        if (make(ChangeEntry(id, 0, form), seen = seen)) return
        val payload = json.encodeToString(EntryForm.serializer(), form).toRequestBody(jsonType)
        call(Request.Builder().url(url("/api/entries/$id")).put(payload).build(), client, JsonElement.serializer())
    }

    /** Records a new entry. */
    suspend fun saveEntry(form: EntryForm) {
        if (!make(Record(newId(), form))) post("/api/entries", form, EntryForm.serializer(), JsonElement.serializer())
    }

    /** What sharing a bill or an income with contacts would do, with nothing saved; refused with the reason while it can't
     * be saved. */
    suspend fun sharePreview(ask: SharePreviewAsk): SharePreview = try {
        local(now = true) { it.dealings.share(ask) }
    } catch (e: Refused) {
        throw ApiError(e.message ?: "Something went wrong.", 400)
    } ?: post("/api/views/entry-share-preview", ask, SharePreviewAsk.serializer(), SharePreview.serializer())

    // ---- the accounts and categories themselves

    suspend fun accountForm(accountId: String?): AccountFormView =
        local { it.books.account(accountId) } ?: get("/api/views/account-form", AccountFormView.serializer(), mapOf("account_id" to accountId))

    private suspend fun patch(path: String, payload: String) =
        call(Request.Builder().url(url(path)).patch(payload.toRequestBody(jsonType)).build(), client, JsonElement.serializer())

    /** Only what the person changed: the last to change something of it is right. */
    suspend fun updateAccount(id: String, change: AccountUpdate) {
        if (change == AccountUpdate() || make(ChangeAccount(id, today(), newId(), openingBalances(), change))) return
        patch("/api/accounts/$id", json.encodeToString(AccountUpdate.serializer(), change))
    }

    /** `close` or `reopen`. */
    suspend fun accountAction(id: String, action: String) {
        if (make(if (action == "close") CloseAccount(id, today()) else ReopenAccount(id))) return
        call(Request.Builder().url(url("/api/accounts/$id/$action")).post("{}".toRequestBody(jsonType)).build(), client, JsonElement.serializer())
    }

    suspend fun deleteAccount(id: String) {
        if (!make(DeleteAccount(id))) send(Request.Builder().url(url("/api/accounts/$id")).delete().build())
    }

    suspend fun categoryForm(categoryId: String?, root: String): CategoryFormView =
        local { it.books.category(categoryId, root) } ?: get("/api/views/category-form", CategoryFormView.serializer(), mapOf("category_id" to categoryId, "root" to root))

    /** Only what the person changed: the last to change something of it is right. */
    suspend fun updateCategory(id: String, change: CategoryUpdate) {
        if (change == CategoryUpdate() || make(ChangeCategory(id, change, ownTint = change.sendsTint && change.tint == null))) return
        // Nulls are left out of what is sent, but a colour going back to the icon's own is sent as null.
        val body = json.encodeToJsonElement(CategoryUpdate.serializer(), change).jsonObject.toMutableMap()
        if (change.sendsTint) body["tint"] = change.tint?.let { JsonPrimitive(it) } ?: JsonNull
        patch("/api/categories/$id", JsonObject(body).toString())
    }

    /** Removes an unused category for good, or closes one with history: the answer says which. */
    suspend fun deleteCategory(id: String): CategoryDeleted {
        val used = local(now = true) { it.books.categoryUsed(id) }
        if (used != null && make(RemoveCategory(id, today()))) return CategoryDeleted(if (used) "closed" else "deleted")
        return call(Request.Builder().url(url("/api/categories/$id/delete")).post("{}".toRequestBody(jsonType)).build(), client, CategoryDeleted.serializer())
    }

    suspend fun reopenCategory(id: String) {
        if (make(ReopenCategory(id))) return
        call(Request.Builder().url(url("/api/categories/$id/reopen")).post("{}".toRequestBody(jsonType)).build(), client, JsonElement.serializer())
    }

    suspend fun newAccount(body: NewAccount) {
        if (make(AddAccount(newId(), today(), newId(), openingBalances(), body))) return
        post("/api/accounts/", body, NewAccount.serializer(), JsonElement.serializer())
    }

    suspend fun newCategory(body: NewCategory) {
        if (make(AddCategory(newId(), body))) return
        post("/api/categories/", body, NewCategory.serializer(), JsonElement.serializer())
    }

    /** Settles up with a contact, oldest amounts first: they pay you back, or you pay them. */
    suspend fun settle(contactId: String, theyPay: Boolean, amount: String, accountId: String) {
        val body = Settlement(if (theyPay) "received" else "sent", amount, today(), accountId)
        if (make(Settle(newId(), contactId, body))) return
        post("/api/contacts/$contactId/settlements", body, Settlement.serializer(), JsonElement.serializer())
    }

    /** The chips under the payee: names that match what is typed, or after an "@" contacts (`only` contacts: just them). */
    suspend fun payeeSuggestions(payee: String, contactsOnly: Boolean): PayeeSuggestions = local(now = true) {
        it.forms.suggestions(payee, contactsOnly)
    } ?: get(
        "/api/transactions/payee-suggestions",
        PayeeSuggestions.serializer(),
        mapOf("payee" to payee, "only" to if (contactsOnly) "contacts" else null),
    )

    // ---- settings

    /** A page of finode on the web (the same address as the API), for what the app leaves to the web. */
    fun web(path: String, row: String? = null): String = base.newBuilder().encodedPath(path).fragment(row).build().toString()

    suspend fun updateProfile(change: ProfileUpdate): ProfileRead {
        if (make(ChangeSettings(change))) return profile()
        val payload = json.encodeToString(ProfileUpdate.serializer(), change).toRequestBody(jsonType)
        return call(Request.Builder().url(url("/api/profile/")).patch(payload).build(), client, ProfileRead.serializer())
    }

    /** The currencies to choose from, the same as the server's (shared/currencies.json). */
    suspend fun currencies(): List<CurrencyRead> =
        withContext(Dispatchers.IO) { json.decodeFromString(ListSerializer(CurrencyRead.serializer()), currencyFile()) }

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

    /** Opens a backup's books here, in place of ones with nothing in them yet; `dryRun` only says what is in it. Read on the
     * phone when the books are only here, and by the server when it has them too. */
    suspend fun restoreFile(name: String, bytes: ByteArray, dryRun: Boolean): RestoreSummary {
        if (signedIn.value) return upload("/api/restore", name, bytes, dryRun, RestoreSummary.serializer())
        return withContext(Dispatchers.IO) {
            try {
                val copy = books ?: throw ApiError("Something went wrong.")
                val text = bytes.decodeToString()
                val found = copy.inBackup(text)
                when {
                    copy.size != null || !copy.own -> found.copy(errors = listOf("There is something in your books already. A backup opens only in empty ones."))
                    !dryRun && !copy.restore(text) -> throw ApiError("Something went wrong.")
                    else -> found
                }
            } catch (e: Refused) {
                RestoreSummary(errors = listOf(e.message ?: "This is not a finode backup file."))
            }
        }
    }

    // ---- tags

    suspend fun tags(): List<TagRead> = local { it.entries.tags() } ?: get("/api/tags/", ListSerializer(TagRead.serializer()))

    /** The tags the Add page's row offers: the payee's usual ones first, then the most recent. */
    suspend fun tagSuggestions(payee: String): List<String> = local(now = true) { it.books.tags(payee) } ?: get("/api/tags/suggestions", ListSerializer(String.serializer()), mapOf("payee" to payee))

    /** Renames a tag; naming another of your tags merges the two. Answers the tag as finode spells it. */
    suspend fun renameTag(name: String, to: String): String {
        if (make(RenameTag(name, to))) return TagRules.clean(to)
        val payload = json.encodeToString(TagRename.serializer(), TagRename(to)).toRequestBody(jsonType)
        return call(Request.Builder().url(url("/api/tags/$name")).patch(payload).build(), client, TagRead.serializer()).tag
    }

    suspend fun deleteTag(name: String) {
        if (!make(DeleteTag(name))) send(Request.Builder().url(url("/api/tags/$name")).delete().build())
    }
}
