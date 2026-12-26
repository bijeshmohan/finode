package app.finode.data.api

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope

/** Brings the books on the phone up to date in the background, and the copies of what the server still answers for the
 * start of the app and the widgets (the profile, Home), so everything opens at once. Failures are left alone: it is only
 * a head start. */
object Prefetch {
    suspend fun run(api: Api): Unit = coroutineScope {
        val books = async { quietly { api.refreshBooks() } }
        val home = async { quietly { api.home() } }
        val profile = async { quietly { api.profile() } }
        listOf(books, home, profile).forEach { it.await() }
    }
}

/** A read whose failure is left alone (but not its cancellation). */
private suspend fun <T> quietly(read: suspend () -> T): T? =
    try {
        read()
    } catch (e: CancellationException) {
        throw e
    } catch (_: Exception) {
        null
    }
