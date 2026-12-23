# Sync: the phones' own copy of the books

The iOS and Android apps are to keep the person's books in a database on the phone and work from it (the owner's direction, 2026-12-23). This page is the server's half, the change feed, and the rules a phone follows to read it. The phones' half, and sending changes from a phone, are not built yet.

## What the server records

- **`sync_changes`** has one row for each row a phone keeps: its table, its key, the `revision` that last changed it and whether it was `deleted`. A row that changes ten times still has one, with the latest revision; a deleted row keeps its own for good, so a phone that was away for a year still hears of it.
- **`sync_states`** has one row per person: the `epoch`, which names their run of revisions. Erasing the books starts a new one.
- **Only database triggers write them** (`models/sync_triggers.py`), so a bulk update, a merge, a migration or a script is recorded like any other write, and no service has to remember to. `SYNCED` there lists the tables; `tests/guards/test_sync_coverage.py` fails on a new table that is neither in it nor left out with a reason.
- **Revisions are committed in order.** The trigger locks the person's `sync_states` row before it takes the next revision, and holds it until the transaction ends. So when a phone has read revision 7, nothing below 7 can appear later. It also means one person's writes go one after another; different people never wait for each other. Two requests that change the same rows of one person at the same moment can deadlock; Postgres then ends one of them, which saves nothing and can be sent again.
- Postgres runs a trigger once per statement, SQLite (development and tests) once per row. The feed reads the same.

## Reading it: `GET /api/sync`

`?epoch=&after=&limit=`: what changed after revision `after` of `epoch`. Without them, everything: the first download and catching up are the same request. The answer:

| Field | |
|---|---|
| `epoch`, `revision` | Where this page brings the phone: what it sends next time |
| `reset` | The phone's copy is of another epoch, or ahead of the server: empty it, this page starts a new one |
| `more` | Another page follows |
| `today` | The day by finode's clock |
| `rows` | The rows added or changed, by table, as they stand now, each with its `revision` |
| `deleted` | The keys of the rows that are gone, by table |
| `totals` | On the last page: debits less credits per account and what each envelope holds, every date included |

A row is its table's columns without `user_id`, `book_id` and `updated`. Amounts are strings; moments (`created`) are UTC to the microsecond, so they sort as text. A page is read as the books stood at one moment (`REPEATABLE READ`).

**What a phone must do:**

1. Ask with the epoch and revision it has, and go on with the answer's while there is `more`.
2. **Apply all the pages together, in one database transaction, and only when the last has arrived.** Between pages an entry may be there without all its lines. If the download is cut off, throw the pages away or carry on from the last one; never show half.
3. Store the last page's `epoch` and `revision` in that same transaction.
4. Check its own sums against `totals`. A difference means its copy is wrong: ask again with no epoch, which downloads everything.

A row can come twice (it changed again between two pages): the later one wins, and a delete of a row the phone never had is nothing to do. `backend/tests/api/test_sync.py` has a small phone that follows exactly these rules through random histories and compares it with a fresh download.

## Changing what is synced

- **A new table or column**: add the table to `SYNCED`, and write a migration that installs its triggers (each migration carries its own copy) and lists the rows already there. A new column on a synced table reaches a phone only when its row next changes: when phones need it for old rows, the migration gives each person a new epoch.
- **SQLite drops a table's triggers when a migration rebuilds the table**; `migrations/env.py` puts them back. Postgres does not.
- **A database put back from a copy** (not finode's own restore, which writes through the triggers) goes back to older revisions that phones may be past. Give everyone a new epoch: `UPDATE sync_states SET epoch = replace(gen_random_uuid()::text, '-', '');`
- The feed holds nothing of its own, so it is not in a backup file.
