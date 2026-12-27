package app.finode.data.api

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope

/** Brings the books on the phone up to date in the background, and the copy of what the server answers for the start of the
 * app (who is signed in), so everything opens at once. Failures are left alone: it is only
 * a head start. */
object Prefetch {
    suspend fun run(api: Api): Unit = coroutineScope {
        val books = async { quietly { api.refreshBooks() } }
        val session = async { quietly { api.session() } }
        listOf(books, session).forEach { it.await() }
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
