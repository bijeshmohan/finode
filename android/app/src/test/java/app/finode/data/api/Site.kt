package app.finode.data.api

import app.finode.data.books.Copy
import app.finode.data.books.MemoryShelf
import app.finode.data.books.Server
import app.finode.data.books.SyncPage
import app.finode.data.books.SyncSend
import app.finode.data.books.SyncSent
import java.io.IOException
import java.util.Base64
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CopyOnWriteArrayList
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import mockwebserver3.Dispatcher
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest
import okhttp3.OkHttpClient
import org.junit.rules.ExternalResource

/** finode's server for a phone in a test, on an address of its own: it signs anyone in as asha, keeps their [books] and
 * answers the rest as a test says ([answers]: "GET /api/…" to a status and a body). What nobody gave an answer for is not
 * found there. */
internal class Site(var books: Server = empty()) : ExternalResource() {
    val answers = ConcurrentHashMap<String, Pair<Int, String>>()

    /** What was asked, in order ("POST /api/…?dry_run=true"), and what came with it. */
    val asked = CopyOnWriteArrayList<Pair<String, String>>()

    /** Whose sign-in each of [asked] came with; null for nobody's. */
    val signedBy = CopyOnWriteArrayList<String?>()

    /** Sign-ins that have run out, by how they begin. */
    @Volatile
    var refuse: String? = null

    /** No network. */
    @Volatile
    var gone = false

    private val server = MockWebServer().apply {
        dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse {
                val body = request.body?.utf8().orEmpty()
                val query = request.url.encodedQuery?.takeIf { request.url.encodedPath != "/api/sync" }?.let { "?$it" }.orEmpty()
                val what = "${request.method} ${request.url.encodedPath}"
                asked += what + query to body
                val token = request.headers["Authorization"]?.removePrefix("Bearer ")
                signedBy.add(token)
                val out = refuse?.let { token?.startsWith(it) } == true
                val (status, text) = if (out) 401 to "{}" else answers[what + query] ?: answers[what] ?: usual(what, request, body)
                return MockResponse(code = status, body = text)
            }
        }
    }

    val address: String get() = server.url("/").toString()

    val http: OkHttpClient = OkHttpClient.Builder().addInterceptor { if (gone) throw IOException("no network") else it.proceed(it.request()) }.build()

    override fun before() = server.start()

    override fun after() = server.close()

    /** What was last sent there. */
    fun sent(to: String): String = asked.last { it.first == to }.second

    private fun usual(what: String, request: RecordedRequest, body: String): Pair<Int, String> = when (what) {
        "POST /api/auth/token", "POST /api/auth/token/code", "POST /api/auth/token/sign-up/confirm", "POST /api/auth/token/refresh" -> 200 to pair()
        "GET /api/auth/session" -> 200 to """{"email": "asha@example.com", "today": "${books.today}"}"""
        "GET /api/sync" -> 200 to json.encodeToString(
            SyncPage.serializer(),
            runBlocking { books.read(request.url.queryParameter("epoch"), request.url.queryParameter("after")?.toLong() ?: 0) },
        )
        "POST /api/sync" -> 200 to json.encodeToString(SyncSent.serializer(), runBlocking { books.send(json.decodeFromString(SyncSend.serializer(), body)) })
        "POST /api/restore" -> {
            books = opened(body.substringAfter("filename=").substringAfter("\r\n\r\n").substringBefore("\r\n--"))
            200 to "{}"
        }
        "POST /api/auth/token/sign-out", "POST /api/auth/sign-out-others" -> 204 to ""
        else -> 404 to """{"detail": "Not found: $what"}"""
    }

    companion object {
        private val json = Json { ignoreUnknownKeys = true; explicitNulls = false; encodeDefaults = true }

        fun empty() = Server(JsonObject(mapOf("rows" to JsonObject(emptyMap()))))

        /** The books in a backup file. */
        fun opened(file: String): Server {
            val shelf = MemoryShelf()
            val copy = Copy(shelf, feed = empty())
            copy.pages()
            check(copy.restore(file)) { "the file was not opened" }
            val rows = shelf.stored!!.rows.groupBy { it.table }.mapValues { (_, rows) -> JsonArray(rows.map { Json.parseToJsonElement(it.body) }) }
            return Server(JsonObject(mapOf("rows" to JsonObject(rows))))
        }

        /** A backup file of what [books] holds. */
        fun file(books: Server): String = Copy(MemoryShelf(), feed = books).also { runBlocking { it.freshen() } }.backup()!!

        fun pair(who: String = "asha", access: String = "a"): String {
            val claims = Base64.getUrlEncoder().withoutPadding().encodeToString("""{"sub": "$who"}""".encodeToByteArray())
            return """{"access_token": "$access.$claims.c", "refresh_token": "r", "expires_in": 3600}"""
        }
    }
}
