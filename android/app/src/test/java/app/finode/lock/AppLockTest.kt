package app.finode.lock

import android.app.Application
import android.content.Context
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config

/** When finode asks for the fingerprint, face or screen lock. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class)
class AppLockTest {
    private val context: Context get() = RuntimeEnvironment.getApplication()

    @Before
    fun start() {
        AppLock.startAnew()
        AppLock.setEnabled(context, true)
    }

    @Test
    fun `opening finode locks it`() {
        AppLock.opened(context, again = false)
        assertTrue(AppLock.locked.value)
    }

    @Test
    fun `brought back after Android ended it, finode is locked`() {
        AppLock.opened(context, again = true)
        assertTrue(AppLock.locked.value)
    }

    @Test
    fun `turning the phone does not lock finode`() {
        AppLock.setEnabled(context, false)
        AppLock.opened(context, again = false)
        AppLock.setEnabled(context, true)
        AppLock.opened(context, again = true)
        assertFalse(AppLock.locked.value)
    }

    @Test
    fun `without the lock nothing is locked`() {
        AppLock.setEnabled(context, false)
        AppLock.opened(context, again = false)
        assertFalse(AppLock.locked.value)
    }
}
