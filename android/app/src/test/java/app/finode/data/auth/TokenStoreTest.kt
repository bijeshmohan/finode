package app.finode.data.auth

import android.app.Application
import android.content.Context
import app.finode.Keystore
import app.finode.data.api.TokenPair
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config

/** The sign-in, kept sealed with a key that never leaves the phone. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class)
class TokenStoreTest {
    @get:Rule
    internal val keystore = Keystore()

    private val context: Context get() = RuntimeEnvironment.getApplication()
    private val pair = TokenPair("access", "refresh", 3600)

    /** All that is written on the phone's disk by it. */
    private fun written() = context.dataDir.walk().filter { it.isFile }.joinToString { it.readText() }

    @Test
    fun `a sign-in is read back, and is nowhere on the phone in the open`() {
        val store = TokenStore(context)
        assertNull(store.load())
        store.save(pair)
        assertEquals(pair, TokenStore(context).load())
        store.save(pair.copy(accessToken = "newer"))
        assertEquals("newer", TokenStore(context).load()?.accessToken)
        assertEquals(false, "newer" in written() || "refresh" in written())
        store.clear()
        assertNull(TokenStore(context).load())
    }

    @Test
    fun `a sign-in the phone can no longer open is let go`() {
        TokenStore(context).save(pair)
        keystore.lose()
        assertNull(TokenStore(context).load())
        assertNull(TokenStore(context).load())
    }
}
