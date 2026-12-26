package app.finode.crash

import android.content.Context
import android.os.Build
import app.finode.BuildConfig
import app.finode.data.api.ApiError
import app.finode.data.api.CrashReport
import java.io.File
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.serialization.json.Json

/**
 * Crash reports, without a library: when finode crashes it writes down which part of the code failed, and sends it to its
 * own server the next time it opens, if the person allows it. Off by default; after the first crash finode asks once, and
 * the answer sets the switch in Settings. An error's message is never taken, since it can repeat what was entered.
 */
object CrashReports {
    private const val PREFS = "finode"
    private const val KEY = "crashReports"
    private const val ASKED = "crashReportsAsked"
    private const val MOST_PLACES = 60

    /** What the person allows, and the crash that waits to be sent or asked about. */
    data class State(val on: Boolean = false, val asked: Boolean = false, val waiting: CrashReport? = null) {
        val asks: Boolean get() = waiting != null && !on && !asked
    }

    private val stateFlow = MutableStateFlow(State())
    val state: StateFlow<State> = stateFlow

    private fun prefs(context: Context) = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    private fun file(context: Context) = File(context.noBackupFilesDir, "crash.json")

    /** From the app's start: reads what the last run left, and listens for a crash of this one. */
    fun watch(context: Context) {
        load(context)
        val android = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { thread, error ->
            // finode is going down: whatever goes wrong in here, Android's own handling still follows.
            try {
                keep(context, error)
            } catch (_: Throwable) {
            } finally {
                android?.uncaughtException(thread, error)
            }
        }
    }

    internal fun load(context: Context) {
        val report = runCatching { Json.decodeFromString(CrashReport.serializer(), file(context).readText()) }.getOrNull()
        stateFlow.value = State(prefs(context).getBoolean(KEY, false), prefs(context).getBoolean(ASKED, false), report)
    }

    internal fun keep(context: Context, error: Throwable) {
        val now = stateFlow.value
        if (now.on || !now.asked) file(context).writeText(Json.encodeToString(CrashReport.serializer(), describe(error)))
    }

    /** The person's answer, to the question or with the switch: they are not asked again. */
    fun choose(context: Context, yes: Boolean) {
        prefs(context).edit().putBoolean(KEY, yes).putBoolean(ASKED, true).apply()
        if (!yes) file(context).delete()
        stateFlow.value = State(yes, asked = true, waiting = stateFlow.value.waiting.takeIf { yes })
    }

    /** Sends what waits, if the person allows it. Without a network it goes on waiting; what the server refuses is dropped. */
    suspend fun send(context: Context, deliver: suspend (CrashReport) -> Unit) {
        val report = stateFlow.value.takeIf { it.on }?.waiting ?: return
        try {
            deliver(report)
        } catch (e: ApiError) {
            if (e.offline || e.status == 401 || e.status !in 400..499) return
        }
        file(context).delete()
        stateFlow.value = stateFlow.value.copy(waiting = null)
    }

    /** What is told of an error: the first cause of it all, its type and its places in the code. */
    internal fun describe(error: Throwable): CrashReport {
        val cause = generateSequence(error) { it.cause }.take(10).last()
        val places = cause.stackTrace.take(MOST_PLACES).map {
            code("${it.className}.${it.methodName}(${it.fileName ?: "-"}:${it.lineNumber})").take(200)
        }
        return CrashReport(
            version = label("${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})"),
            system = label("Android ${Build.VERSION.RELEASE}"),
            device = label("${Build.MANUFACTURER} ${Build.MODEL}"),
            error = code(cause.javaClass.name).take(200),
            places = places.ifEmpty { listOf("-") },
        )
    }

    private fun code(text: String) = text.replace(Regex("[^A-Za-z0-9_$.<>:/@+()~-]"), "_")

    private fun label(text: String) = text.replace(Regex("[^A-Za-z0-9_ .,()+/-]"), "_").take(60).trim()
}
