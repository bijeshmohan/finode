package app.finode.data.api

import app.finode.data.books.BooksSize
import app.finode.data.books.Change
import app.finode.data.books.Copy
import app.finode.data.books.MemoryShelf
import app.finode.data.books.Server
import app.finode.data.books.Shelf
import app.finode.data.books.Stored
import app.finode.data.books.SyncPage
import app.finode.data.books.SyncSend
import app.finode.data.books.SyncSent
import app.finode.data.books.Waiting
import java.io.File
import java.io.IOException
import java.util.Base64
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.Semaphore
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

/** Turning sync on: the phone's books and the account's become the same ones, and nothing is lost on the way. */
class JoinTest {
    private val json = Json { ignoreUnknownKeys = true; explicitNulls = false; encodeDefaults = true }

    private class Kept : SignInStore {
        var pair: TokenPair? = null
        override fun load() = pair
        override fun save(tokens: TokenPair) { pair = tokens }
        override fun clear() { pair = null }
    }

    /** finode's server, as far as signing in and syncing go: [books] are the account's. */
    private inner class Site(var books: Server) : Interceptor {
        val restored = mutableListOf<Map<String, String>>()
        val asked = mutableListOf<String>()
        /** The sign-ins the phone ended, by their refresh token (nobody waits for the answer, so a test does). */
        val ended = LinkedBlockingQueue<String>()
        var failRead = false
        /** No network: what was asked is counted, and fails. */
        var gone = false
        val tried = Semaphore(0)
        /** The person has two-step sign-in. */
        var twoStep = false
        var tooOld = false
        val codes = mutableListOf<SignInCodeBody>()
        /** What the account holds once a file was restored. */
        var after: Server = books

        override fun intercept(chain: Interceptor.Chain): Response = with(chain.request()) {
            val path = url.encodedPath
            if (gone) {
                tried.release()
                throw IOException("no network")
            }
            asked += path
            val (status, body) = runBlocking {
                when {
                    path == "/api/auth/token" && twoStep ->
                        403 to """{"detail": {"message": "Enter the code.", "code": "code-needed", "pending": "half"}}"""
                    path == "/api/auth/token/code" -> {
                        codes += json.decodeFromString(SignInCodeBody.serializer(), Buffer().also(body!!::writeTo).readUtf8())
                        if (codes.last().code == "123456") 200 to json.encodeToString(TokenPair.serializer(), pair("asha"))
                        else 400 to """{"detail": {"message": "That code is wrong.", "code": "code-wrong"}}"""
                    }
                    path == "/api/auth/two-step/on" ->
                        200 to """{"on": true, "session": {"access_token": "new", "refresh_token": "new", "expires_in": 3600}}"""
                    path == "/api/sync" && tooOld ->
                        426 to """{"detail": {"message": "Update finode to go on syncing.", "code": "app-too-old", "update_url": "https://example.com/finode"}}"""
                    path == "/api/auth/token" -> 200 to json.encodeToString(TokenPair.serializer(), pair("asha"))
                    path == "/api/auth/token/sign-out" -> {
                        ended += json.decodeFromString(RefreshBody.serializer(), Buffer().also(body!!::writeTo).readUtf8()).refreshToken
                        204 to ""
                    }
                    path == "/api/restore" -> {
                        restored += (body as MultipartBody).parts.associate { part ->
                            Regex("name=\"(\\w+)\"").find(part.headers.toString())!!.groupValues[1] to Buffer().also(part.body::writeTo).readUtf8()
                        }
                        books = after
                        200 to "{}"
                    }
                    path == "/api/sync" && failRead -> 503 to "{}"
                    path == "/api/sync" && method == "GET" ->
                        200 to json.encodeToString(SyncPage.serializer(), books.read(url.queryParameter("epoch"), url.queryParameter("after")?.toLong() ?: 0))
                    path == "/api/sync" ->
                        200 to json.encodeToString(SyncSent.serializer(), books.send(json.decodeFromString(SyncSend.serializer(), Buffer().also(body!!::writeTo).readUtf8())))
                    else -> 404 to "{}"
                }
            }
            Response.Builder().request(this).protocol(Protocol.HTTP_1_1).code(status).message("").body(body.toResponseBody("application/json".toMediaType())).build()
        }
    }

    private fun pair(who: String): TokenPair {
        val claims = Base64.getUrlEncoder().withoutPadding().encodeToString("""{"sub": "$who"}""".encodeToByteArray())
        return json.decodeFromString(TokenPair.serializer(), """{"access_token": "a.$claims.c", "refresh_token": "r", "expires_in": 3600}""")
    }

    private fun example(name: String) = Json.parseToJsonElement(File(System.getProperty("finode.worked")!!, "$name.json").readText()).jsonObject

    private val shelf = MemoryShelf()
    private val kept = Kept()
    private fun phone(site: Site, shelf: Shelf = this.shelf) =
        Api("http://finode.test", kept, shelf = shelf, http = OkHttpClient.Builder().addInterceptor(site).build()).also { runBlocking { assertTrue(it.open { "INR" }) } }

    /** The books the phone's own backup makes on the server. */
    private fun restored(api: Api): Server {
        val there = MemoryShelf()
        val copy = Copy(there, feed = Server(JsonObject(mapOf("rows" to JsonObject(emptyMap())))))
        copy.pages()
        assertTrue(copy.restore(runBlocking { api.backup() }.second.decodeToString()))
        return server(there.stored!!)
    }

    private fun server(stored: Stored) = Server(
        JsonObject(mapOf("rows" to JsonObject(stored.rows.groupBy { it.table }.mapValues { (_, rows) -> JsonArray(rows.map { Json.parseToJsonElement(it.body) }) }))),
    )

    private fun Api.names() = runBlocking { accounts() }.toString()

    private val household get() = Server(example("household"))
    private val empty get() = Server(example("new-contact"))

    @Test
    fun `an account with no books takes the phone's`() = runBlocking {
        val site = Site(empty)
        val api = phone(site)
        assertEquals("the server is not asked for anything", emptyList<String>(), site.asked)
        api.newAccount(NewAccount("Axis", "assets.cash", balance = "100"))
        assertEquals(emptyList<String>(), site.asked)
        site.after = restored(api)

        assertNull(api.signIn("asha@example.com", "secret"))
        assertNull("no password: nothing is written over", site.restored.single()["password"])
        assertTrue(api.signedIn.value)
        assertFalse(api.ownBooks())
        assertEquals("asha", shelf.owner)
        assertEquals(
            "the server's names are used from now on",
            site.books.rows().accounts.map { it.id }.toSet(),
            server(shelf.stored!!).rows().accounts.map { it.id }.toSet(),
        )
    }

    @Test
    fun `a phone with nothing in it takes the account's`() = runBlocking {
        val site = Site(household)
        val api = phone(site)
        assertNull(api.signIn("asha@example.com", "secret"))
        assertEquals(emptyList<Any>(), site.restored)
        assertTrue(api.names().contains("HDFC"))
    }

    @Test
    fun `with two-step sign-in the password alone keeps nothing, and the code goes on`() = runBlocking {
        val site = Site(household).apply { twoStep = true }
        val api = phone(site)
        assertEquals("code-needed", assertThrows(ApiError::class.java) { runBlocking { api.signIn("asha@example.com", "secret") } }.code)
        assertFalse(api.signedIn.value)
        assertEquals("That code is wrong.", assertThrows(ApiError::class.java) { runBlocking { api.giveCode("111111") } }.message)
        assertNull(kept.pair)
        assertNull(api.giveCode("123456"))
        assertEquals(listOf("half", "half"), site.codes.map { it.pending })
        assertTrue(api.signedIn.value)
        assertTrue(api.names().contains("HDFC"))
    }

    @Test
    fun `turning it on gives the phone a new sign-in in place of the old one`() = runBlocking {
        val api = phone(Site(household))
        api.signIn("asha@example.com", "secret")
        assertTrue(api.turnTwoStep("f-1", "123456"))
        assertEquals("new", kept.pair?.refreshToken)
        assertTrue(api.signedIn.value)
    }

    @Test
    fun `an app too old for the server says where the update is, until it syncs again`() = runBlocking {
        val site = Site(household)
        val api = phone(site)
        api.signIn("asha@example.com", "secret")
        assertNull(api.old.value)
        site.tooOld = true
        assertThrows(ApiError::class.java) { runBlocking { api.sendWaiting() } }
        assertEquals(OldVersion("https://example.com/finode"), api.old.value)
        assertTrue(api.names().contains("HDFC"))
        assertTrue(api.signedIn.value)
        site.tooOld = false
        api.sendWaiting()
        assertNull(api.old.value)
    }

    @Test
    fun `books in both places wait for the contact's choice`() = runBlocking {
        val site = Site(household)
        val api = phone(site)
        api.newAccount(NewAccount("Axis", "assets.cash", balance = "100"))
        val both = api.signIn("asha@example.com", "secret")!!
        assertEquals(BooksSize(1, 1), both.phone)
        assertTrue(both.account.entries > 10)
        assertFalse("not signed in until one is chosen", api.signedIn.value)
        assertTrue(api.leftBehind(phones = false).second.decodeToString().contains("Axis"))
        assertTrue(api.leftBehind(phones = true).second.decodeToString().contains("HDFC"))
        api.keepNeither()
        assertEquals("the sign-in that was not used is ended", "r", site.ended.poll(5, TimeUnit.SECONDS))
        assertTrue(api.ownBooks())
        assertThrows(ApiError::class.java) { runBlocking { api.keep(phones = true) } }

        api.signIn("asha@example.com", "secret")
        site.after = restored(api)
        api.keep(phones = true)
        assertEquals("secret", site.restored.single()["password"])
        assertTrue(api.names().contains("Axis"))
        assertFalse(api.names().contains("HDFC"))

        // Off again: the books stay, and signing in later finds the same ones and asks nothing.
        api.stopSync()
        assertEquals("its sign-in is ended at the server too", "r", site.ended.poll(5, TimeUnit.SECONDS))
        assertTrue(api.ownBooks())
        assertNull(kept.pair)
        assertTrue(api.names().contains("Axis"))
        assertNull(api.signIn("asha@example.com", "secret"))
        assertEquals(1, site.restored.size)
    }

    @Test
    fun `the account's books take the place of the phone's`() = runBlocking {
        val api = phone(Site(household))
        api.newAccount(NewAccount("Axis", "assets.cash", balance = "100"))
        api.signIn("asha@example.com", "secret")
        api.keep(phones = false)
        assertFalse(api.names().contains("Axis"))
        assertTrue(api.names().contains("HDFC"))
    }

    @Test
    fun `a server that fails half way leaves the phone as it was`() = runBlocking {
        val site = Site(household)
        val api = phone(site)
        api.newAccount(NewAccount("Axis", "assets.cash", balance = "100"))
        site.failRead = true
        assertThrows(ApiError::class.java) { runBlocking { api.signIn("asha@example.com", "secret") } }
        assertFalse(api.signedIn.value)
        assertTrue(api.ownBooks())
        assertTrue(api.names().contains("Axis"))
    }

    /** The sign-in ran out: the books stay in use, and what was done meanwhile is sent once the person signs in again. */
    @Test
    fun `sync is turned off with no network, and the sign-in is gone from the phone all the same`() = runBlocking {
        val site = Site(household)
        val api = phone(site)
        api.signIn("asha@example.com", "secret")
        api.newAccount(NewAccount("Axis", "assets.cash", balance = "100"))
        site.gone = true
        api.stopSync()
        assertTrue(site.tried.tryAcquire(2, 5, TimeUnit.SECONDS)) // the books, and ending the sign-in, which nobody waits for
        assertTrue(api.ownBooks())
        assertNull(kept.pair)
        assertTrue(api.names().contains("Axis"))
        assertFalse(site.books.rows().accounts.any { it.name == "Axis" })
    }

    @Test
    fun `what the phone has no room for goes to the server`() = runBlocking {
        val site = Site(household)
        var full = false
        val shelf = object : Shelf by this@JoinTest.shelf {
            override fun write(change: Change?, waiting: List<Waiting>) = if (full) error("no room left") else this@JoinTest.shelf.write(change, waiting)
        }
        val api = phone(site, shelf)
        api.signIn("asha@example.com", "secret")
        full = true
        val said = assertThrows(ApiError::class.java) { runBlocking { api.newAccount(NewAccount("Axis", "assets.cash")) } }
        assertEquals("what this server answers there", 404, said.status)
        assertEquals("/api/accounts/", site.asked.last())
    }

    @Test
    fun `with nobody signed in, what the phone has no room for is said`() = runBlocking {
        val site = Site(household)
        var full = false
        val shelf = object : Shelf by this@JoinTest.shelf {
            override fun write(change: Change?, waiting: List<Waiting>) = if (full) error("no room left") else this@JoinTest.shelf.write(change, waiting)
        }
        val api = phone(site, shelf)
        full = true
        val said = assertThrows(ApiError::class.java) { runBlocking { api.newAccount(NewAccount("Axis", "assets.cash")) } }
        assertEquals("finode couldn’t save that on this phone. Free some space, then try again.", said.message)
        assertEquals(emptyList<Any>(), site.asked)
        assertFalse(api.names().contains("Axis"))
    }

    @Test
    fun `signing in again sends what was done meanwhile`() = runBlocking {
        val site = Site(household)
        var api = phone(site)
        api.signIn("asha@example.com", "secret")
        kept.pair = null
        api = phone(site)
        val asked = site.asked.size
        api.newAccount(NewAccount("Axis", "assets.cash", balance = "100"))
        assertTrue(api.sendWaiting())
        assertEquals(asked, site.asked.size)
        assertFalse(api.ownBooks())
        assertNull(api.signIn("asha@example.com", "secret"))
        assertTrue(api.sendWaiting())
        assertTrue(site.books.rows().accounts.any { it.name == "Axis" })
        assertEquals(emptyList<Any>(), site.restored)
    }
}
