package app.finode

import android.app.Application
import app.finode.api.Api
import app.finode.api.Outbox
import app.finode.api.ViewCache
import app.finode.auth.TokenStore
import app.finode.books.SqliteShelf
import app.finode.remind.BillReminders
import app.finode.sync.OutboxWorker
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
        BillReminders.sync(this)
        if (api.outbox?.items?.value?.isNotEmpty() == true) OutboxWorker.schedule(this)
    }
}
