package app.finode.crash

import android.app.Application
import android.content.Context
import app.finode.data.api.ApiError
import app.finode.data.api.CrashReport
import app.finode.data.api.appVersion
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config

/** What finode tells of a crash, and that it tells nothing until the person says so. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class)
class CrashReportsTest {
    private val context: Context get() = RuntimeEnvironment.getApplication()
    private val crash = RuntimeException("paid Rao 4512", IllegalStateException("no payee called Rao"))
    private val state get() = CrashReports.state.value

    @Before
    fun start() = CrashReports.load(context)

    /** finode crashes, and is opened again. */
    private fun crashed() {
        CrashReports.keep(context, crash)
        CrashReports.load(context)
    }

    @Test
    fun `a report has the first cause's type and places, never a message`() {
        val report = CrashReports.describe(crash)
        assertEquals("java.lang.IllegalStateException", report.error)
        assertTrue(report.places.first().startsWith("app.finode.crash.CrashReportsTest."))
        assertFalse(report.toString().contains("Rao"))
        // The server takes only this shape (backend/finode/schemas/crash.py).
        assertTrue(report.places.all { Regex("[\\w$.<>:/@+()~-]{1,200}").matches(it) })
        assertTrue(report.places.size <= 60)
    }

    @Test
    fun `the version is one the server's log takes`() {
        // backend/finode/observability/requests.py, X-Finode-Client.
        assertTrue(appVersion, Regex("[\\w.()+-][\\w .()+-]{0,59}").matches(appVersion))
    }

    @Test
    fun `asks once after the first crash`() {
        assertFalse(state.asks)
        crashed()
        assertTrue(state.asks)
        CrashReports.choose(context, false)
        assertFalse(state.asks)
        crashed()
        assertFalse(state.asks)
        assertNull("nothing is kept once the answer is no", state.waiting)
    }

    @Test
    fun `sends only once allowed`() = runBlocking {
        val sent = mutableListOf<CrashReport>()
        crashed()
        CrashReports.send(context) { sent += it }
        assertTrue(sent.isEmpty())
        CrashReports.choose(context, true)
        CrashReports.send(context) { sent += it }
        assertEquals(1, sent.size)
        CrashReports.load(context)
        assertNull(state.waiting)
    }

    @Test
    fun `waits for a network and drops what is refused`() = runBlocking {
        CrashReports.choose(context, true)
        crashed()
        CrashReports.send(context) { throw ApiError("", offline = true) }
        assertNotNull(state.waiting)
        CrashReports.send(context) { throw ApiError("", 503) }
        assertNotNull(state.waiting)
        CrashReports.send(context) { throw ApiError("", 429) }
        assertNull(state.waiting)
    }
}
