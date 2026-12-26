package app.finode

import android.app.Application
import app.finode.crash.CrashReports
import app.finode.data.api.Api
import app.finode.data.api.Outbox
import app.finode.data.api.ViewCache
import app.finode.data.auth.TokenStore
import app.finode.data.books.SqliteShelf
import app.finode.data.sync.OutboxWorker
import app.finode.remind.BillReminders
import java.io.File

/** One API client for the whole app, so a renewed sign-in is shared by every screen. */
class FinodeApplication : Application() {
    // The books, what the other screens last read, and the entries saved offline, stay in storage that is not backed up.
    val api: Api by lazy {
        Api(
            BuildConfig.API_URL,
            TokenStore(this),
            ViewCache(File(noBackupFilesDir, "views")),
            Outbox(File(noBackupFilesDir, "outbox.json")),
            SqliteShelf(File(noBackupFilesDir, "books/books.db")),
            toSend = { OutboxWorker.schedule(this) },
        )
    }

    override fun onCreate() {
        super.onCreate()
        CrashReports.watch(this)
        BillReminders.sync(this)
        if (api.outbox?.items?.value?.isNotEmpty() == true) OutboxWorker.schedule(this)
    }
}
