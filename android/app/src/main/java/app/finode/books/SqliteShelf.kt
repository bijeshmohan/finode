package app.finode.books

import android.database.sqlite.SQLiteDatabase
import java.io.File

/** The phone's copy of the books in a SQLite file: the rows as the server sent them, by table and key, and how far the
 * copy has come. One sync is one transaction, so a phone that stops half way still has the books as they were. The file
 * is in the app's own storage that is not backed up; a file that cannot be read is dropped and the books downloaded
 * again. */
class SqliteShelf(private val file: File) : Shelf {
    private var open: SQLiteDatabase? = null

    private fun db(): SQLiteDatabase = open ?: run {
        file.parentFile?.mkdirs()
        val db = SQLiteDatabase.openOrCreateDatabase(file, null)
        db.enableWriteAheadLogging()
        db.execSQL("CREATE TABLE IF NOT EXISTS stored (place TEXT NOT NULL, id TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY (place, id)) WITHOUT ROWID")
        db.execSQL("CREATE TABLE IF NOT EXISTS mark (one INTEGER PRIMARY KEY CHECK (one = 1), epoch TEXT NOT NULL, revision INTEGER NOT NULL, today TEXT NOT NULL, phone_day TEXT NOT NULL)")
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
    override fun write(change: Change) {
        val db = db()
        db.beginTransaction()
        try {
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
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    /** Closes the file and deletes it, with what SQLite keeps beside it. */
    @Synchronized
    override fun clear() {
        open?.close()
        open = null
        SQLiteDatabase.deleteDatabase(file)
    }
}
