package app.finode

import android.app.Application
import app.finode.crash.CrashReports
import app.finode.data.api.Api
import app.finode.data.api.ViewCache
import app.finode.data.auth.TokenStore
import app.finode.data.books.SqliteShelf
import app.finode.data.sync.SendWorker
import app.finode.remind.BillReminders
import java.io.File

/** One API client for the whole app, so a renewed sign-in is shared by every screen. */
open class FinodeApplication : Application() {
    // The books go into the phone's own backup (res/xml/backup_rules.xml): they may be nowhere else. What screens last
    // read stays out of it, and so does the sign-in.
    val api: Api by lazy {
        moveBooks()
        Api(
            BuildConfig.API_URL,
            TokenStore(this),
            ViewCache(File(noBackupFilesDir, "views")),
            SqliteShelf(File(filesDir, "books/books.db")),
            currencyFile = { assets.open("currencies.json").bufferedReader().use { it.readText() } },
            toSend = { SendWorker.schedule(this) },
        )
    }

    /** The books of an app from before they were backed up. */
    private fun moveBooks() {
        val old = File(noBackupFilesDir, "books")
        val new = File(filesDir, "books")
        if (old.exists() && !new.exists()) old.renameTo(new)
    }

    override fun onCreate() {
        super.onCreate()
        CrashReports.watch(this)
        BillReminders.sync(this)
    }
}
