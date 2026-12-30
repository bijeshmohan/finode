package app.finode

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Test

/** The development app (src/debug) beside the one from Google Play. */
class DevAppTest {
    /** A shortcut names the app it opens, and no build setting reaches that file, so the development app has its own. */
    @Test
    fun `the shortcuts are the same but for the app they open`() {
        val real = File("src/main/res/xml/shortcuts.xml").readText()
        val dev = File("src/debug/res/xml/shortcuts.xml").readText()
        assertEquals(real.replace("targetPackage=\"app.finode\"", "targetPackage=\"app.finode.dev\""), dev)
        assertEquals("app.finode.dev", BuildConfig.APPLICATION_ID)
    }
}
