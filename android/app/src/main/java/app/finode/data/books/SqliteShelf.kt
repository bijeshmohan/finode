package app.finode.data.books

import android.database.sqlite.SQLiteDatabase
import java.io.File
import kotlinx.serialization.json.Json

/** The phone's copy of the books in a SQLite file: the rows as the server sent them, by table and key, and how far the
 * copy has come. One sync is one transaction, so a phone that stops half way still has the books as they were. The file
 * is in the app's own storage that is not backed up; a file that cannot be read is dropped and the books downloaded
 * again. What was done on this phone waits in the same file, so a sync drops a change in the very transaction that brings
 * its rows. */
class SqliteShelf(private val file: File) : Shelf {
    private var open: SQLiteDatabase? = null

    private fun db(): SQLiteDatabase = open ?: run {
        file.parentFile?.mkdirs()
        val db = SQLiteDatabase.openOrCreateDatabase(file, null)
        db.enableWriteAheadLogging()
        db.execSQL("CREATE TABLE IF NOT EXISTS stored (place TEXT NOT NULL, id TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY (place, id)) WITHOUT ROWID")
        db.execSQL("CREATE TABLE IF NOT EXISTS mark (one INTEGER PRIMARY KEY CHECK (one = 1), epoch TEXT NOT NULL, revision INTEGER NOT NULL, today TEXT NOT NULL, phone_day TEXT NOT NULL)")
        db.execSQL("CREATE TABLE IF NOT EXISTS waiting (place INTEGER PRIMARY KEY, body TEXT NOT NULL)")
        db.execSQL("CREATE TABLE IF NOT EXISTS owner (one INTEGER PRIMARY KEY CHECK (one = 1), who TEXT NOT NULL)")
        open = db
        db
    }

    @Synchronized
    override fun read(): Stored? {
        val mark = db().rawQuery("SELECT epoch, revision, today, phone_day FROM mark", null).use {
            if (it.moveToFirst()) Mark(it.getString(0), it.getLong(1), it.getString(2), it.getString(3)) else null
        } ?: return null
        val rows = db().rawQuery("SELECT place, id, body FROM stored", null).use {
            buildList { while (it.moveToNext()) add(StoredRow(it.getString(0), it.getString(1), it.getString(2))) }
        }
        return Stored(mark, rows)
    }

    @Synchronized
    override fun waiting(): List<Waiting> = db().rawQuery("SELECT body FROM waiting ORDER BY place", null).use {
        // One this version cannot read must not keep the person from their books.
        buildList { while (it.moveToNext()) runCatching { json.decodeFromString(Waiting.serializer(), it.getString(0)) }.onSuccess(::add) }
    }

    override var owner: String?
        @Synchronized get() = db().rawQuery("SELECT who FROM owner", null).use { if (it.moveToFirst()) it.getString(0) else null }

        @Synchronized set(who) {
            if (who == null) db().execSQL("DELETE FROM owner")
            else db().execSQL("INSERT OR REPLACE INTO owner (one, who) VALUES (1, ?)", arrayOf<Any>(who))
        }

    @Synchronized
    override fun write(change: Change?, waiting: List<Waiting>) = together { db ->
        if (change != null) copy(db, change)
        db.execSQL("DELETE FROM waiting")
        db.compileStatement("INSERT INTO waiting (place, body) VALUES (?, ?)").use { put ->
            waiting.forEachIndexed { place, one ->
                put.bindLong(1, place.toLong())
                put.bindString(2, json.encodeToString(Waiting.serializer(), one))
                put.executeInsert()
            }
        }
    }

    @Synchronized
    override fun drop() = together { db ->
        db.execSQL("DELETE FROM stored")
        db.execSQL("DELETE FROM mark")
    }

    /** All of it or nothing. */
    private fun together(work: (SQLiteDatabase) -> Unit) {
        val db = db()
        db.beginTransaction()
        try {
            work(db)
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    private fun copy(db: SQLiteDatabase, change: Change) {
        if (change.startOver) db.execSQL("DELETE FROM stored")
        db.compileStatement("INSERT OR REPLACE INTO stored (place, id, body) VALUES (?, ?, ?)").use { put ->
            for (row in change.rows) {
                put.bindString(1, row.table)
                put.bindString(2, row.key)
                put.bindString(3, row.body)
                put.executeInsert()
            }
        }
        db.compileStatement("DELETE FROM stored WHERE place = ? AND id = ?").use { drop ->
            for ((table, key) in change.deleted) {
                drop.bindString(1, table)
                drop.bindString(2, key)
                drop.executeUpdateDelete()
            }
        }
        val mark = change.mark
        db.execSQL(
            "INSERT OR REPLACE INTO mark (one, epoch, revision, today, phone_day) VALUES (1, ?, ?, ?, ?)",
            arrayOf<Any>(mark.epoch, mark.revision, mark.today, mark.phoneDay),
        )
    }

    /** Closes the file and deletes it, with what SQLite keeps beside it. */
    @Synchronized
    override fun clear() {
        open?.close()
        open = null
        SQLiteDatabase.deleteDatabase(file)
    }

    private companion object {
        val json = Json { ignoreUnknownKeys = true; encodeDefaults = true }
    }
}
