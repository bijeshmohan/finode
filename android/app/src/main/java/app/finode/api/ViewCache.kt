package app.finode.api

import java.io.File
import java.security.MessageDigest

/** The last answer of every screen the app read (`GET` under /api), kept on the phone so the screens still open while
 * there is no network. One file per address, in the app's own storage that is not backed up; cleared on signing out. */
class ViewCache(private val dir: File) {
    private fun file(key: String): File {
        val digest = MessageDigest.getInstance("SHA-256").digest(key.toByteArray())
        return File(dir, digest.joinToString("") { "%02x".format(it) })
    }

    @Synchronized
    fun read(key: String): String? = file(key).takeIf { it.exists() }?.readText()

    /** Written whole, then moved into place, so a read never sees half of it. */
    @Synchronized
    fun write(key: String, text: String) {
        dir.mkdirs()
        val target = file(key)
        val partial = File(dir, target.name + ".part")
        partial.writeText(text)
        if (!partial.renameTo(target)) partial.delete()
    }

    @Synchronized
    fun clear() {
        dir.listFiles()?.forEach { it.delete() }
    }
}
