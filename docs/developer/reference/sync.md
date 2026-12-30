# Sync: the phones' own copy of the books

The iOS and Android apps keep the person's books in a database on the phone and work from it (the owner's direction, 2026-12-23). **Sync is a choice**: without it the books are only on the phone ("Books that only the phone has" below). This page is the server's half, the change feed, and the rules a phone follows to read it. The phones work out every page that shows the books from their copy (`android/README.md` and `ios/README.md`, "Offline and opening instantly"), the settings and the widgets' figures included. What the person does to an entry, an account, a category, an envelope, a tag, the settings or with a contact is done to the phone's copy first and sent from there ("Sending changes" below).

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
| `deleted` | The keys of the rows that are gone, by table: the row's id **without hyphens** (a tag on an entry: the entry's id, `:`, the tag's). The ids in `rows` have theirs, so a phone keeps each row under its id without them |
| `totals` | On the last page: debits less credits per account and what each envelope holds, every date included |

A row is its table's columns without `user_id`, `book_id` and `updated`. Amounts are strings; moments (`created`) are UTC to the microsecond, so they sort as text. A page is read as the books stood at one moment (`REPEATABLE READ`).

**What a phone must do:**

1. Ask with the epoch and revision it has, and go on with the answer's while there is `more`.
2. **Apply all the pages together, in one database transaction, and only when the last has arrived.** Between pages an entry may be there without all its lines. If the download is cut off, throw the pages away or carry on from the last one; never show half.
3. Store the last page's `epoch` and `revision` in that same transaction.
4. Check its own sums against `totals`. A difference means its copy is wrong: ask again with no epoch, which downloads everything. The sums say nothing of a row that holds no money (an unused envelope, a tag): only its key in `deleted` does.

A row can come twice (it changed again between two pages): the later one wins, and a delete of a row the phone never had is nothing to do. `backend/tests/api/test_sync.py` has a small phone that follows exactly these rules through random histories and compares it with a fresh download.

## Sending changes: `POST /api/sync`

One change a request, oldest first: `{epoch, key, action, made}`, `made` being when the person did it. An action is **what the person did, not the rows it made**, so it goes through the same services as everywhere else (`services/sync/phone.py`).

| `do` | |
|---|---|
| `record` | A new entry: `id` (the phone's choice) and the `form` of `/api/entries` |
| `change`, `delete` | An entry: `id`, `based_on`, and for a change the whole `form` |
| `categories`, `envelopes` | An entry's whole split: `id`, `based_on`, `parts` |
| `move` | Filling an envelope or moving money between two: `id` (the phone's choice) and the `move` of `/api/envelopes/moves` |
| `add_account` | A new account: `id`, the `account` of `/api/accounts/`, the `date` it holds that balance on, and `entry_id` and `opening_id`: what the phone calls the opening entry and Opening Balances |
| `change_account` | What the person changed of one (`change`); a balance is what is in it on `date`, recorded as the entry `entry_id` |
| `close_account`, `reopen_account`, `delete_account` | An account: `id`, and for closing the `date` |
| `add_category`, `change_category` | `id`, and the `category` or what changed of it (`change`; `own_tint` for a colour that goes back to its icon's own) |
| `remove_category`, `reopen_category` | `id`; removing takes a `date`: an unused one is deleted, one with history is closed that day |
| `add_envelope`, `change_envelope` | `id`, and the `envelope` or its `change` |
| `remove_envelope` | `id`, `date` and `move_id`: what the phone calls the move that takes what it holds back to Unallocated |
| `merge_envelope` | `id`, and the envelope it goes `into` |
| `add_contact`, `change_contact` | `id`, and the `contact` (name, email, phone, notes) or what changed of them (`change`; an empty detail clears it) |
| `archive_contact`, `restore_contact`, `remove_contact` | `id`; removing deletes someone nothing was ever done with and archives anyone else |
| `open_balance` | What was owed before finode, as the entry `id`: the `contact_id`, the `opening` and the `opening_id` (as for `add_account`) |
| `change_opening` | What the person changed of one: `id`, `based_on`, `change` |
| `settle`, `forgive` | What is owed is paid back or let go, as the entry `id`: the `contact_id` and the `settlement` or `forgive`, never more than is owed |
| `rename_tag`, `delete_tag` | The `tag` by its name, and its new `name` |
| `settings` | What the person changed of their name, currency or the order of the account types (`change`, as `PATCH /api/profile/` takes it) |

The answer is 200 with a `status`:

| `status` | What the phone does |
|---|---|
| `done` | Drops it from its queue. `revision` is what its next change to the same entry is `based_on`; `before` is where the books stood just before this change (left out when it was made earlier and only answered again) |
| `done` without a `revision` | Drops it from its queue: something later stands in its place, and the next download says what |
| `refused` | Money finode can't place: shows `reason`, and the person tries again or discards it. It is not remembered, so the same change may be sent again once what was wrong is put right |
| `clash`, `gone` | Only for an app from before 2026-12-28, which leaves `made` out: the entry was changed, or what it changes was deleted, somewhere else, and that app asks the person |
| `reset` | The books were erased: downloads them again |

- **`based_on` is the revision the phone's copy stood at when the person made the change**, or the `revision` answered to its own last change to that entry, whichever is later. Never move it forward because of a download: that is how someone else's change would be lost.
- **Syncing is not something the person notices** (the owner's rule, 2026-12-28). Nothing asks them what to do when two devices did different things while apart, unless money they recorded would be lost:
  - **Of two changes to an entry the later stands**, by when each was made and not by when it arrived. When an entry was last changed or deleted by the person is kept in `edits` (`EditRepository`, written by `TransactionRepository` and `EnvelopeService.set_split`; what finode does to an entry by itself, a merge or a renamed tag, is no edit). One made knowing the last change (`based_on`) is the later one whatever the phone's clock says, and a clock that is ahead counts as now. An entry deleted earlier than it was changed is recorded again; a split of one that is gone is let go.
  - **What was removed elsewhere is left out** (`PhoneService._eased`, tried once a change is refused as it is): a category or an envelope closed or deleted since, so that the money waits to be sorted, and a related entry that is gone. An account closed since is opened again, since money moved in it.
  - **What still can't be, and holds no money, is let go**: a name taken since, closing an account that has money in it by now, a split that no longer fits.
  - What is left is asked about: money on an account that was deleted, more paid back than is owed.
- **Made once.** The change and its row in `receipts` are saved in one commit, so a change whose answer was lost is answered `done` again and not made twice, also when the entry was deleted since. `tests/api/test_phone_changes.py` holds every action to a single commit: a service that commits twice would leave a change without its receipt.
- **One writer at a time.** The request locks the person's `sync_states` row before it reads anything, so what it checks is what it changes, and two phones cannot deadlock.
- An entry counts as changed when the entry, a line, a tag, its gift or its envelopes changed. Changes to different entries never meet, nor do moves between envelopes.
- **Of an account, a category, an envelope or a tag** the phone sends only what the person changed, and what arrives last is right: a name changed on one phone and a note on another are both kept. Taking away what is already gone is `done`.
- **One change can touch many entries** (merging an envelope, renaming a tag). Between `before` and `revision` lies this change and nothing else, so a waiting change to an entry `based_on` a revision in between is moved on to `revision`: the person's own merge does not count against what they did next.
- **The same thing added twice** (a category "Gym", or someone called Asha, on two phones that were offline): the second is read as the first, and what was done with it follows, as after a merge. An account is taken for the other only when it was added with nothing in it; otherwise it is refused, since two balances would be one too many. Opening Balances is made under the phone's `opening_id` when the books have none, or read as the one there is.
- **What names something that could not be added waits with it.** When adding an account is refused, spending from it is neither shown nor sent until the person has decided; trying again brings it all along. Discarding the account sends the rest, and the server says of each why it cannot be.
- **A date is required**: "today" may be over when the change arrives.
- **The day moves on while the app is open** (2026-12-28): the phones work out today again when finode comes back in front, and at midnight while it is there (`moveDay` in `OpenBooks.swift`, `App.kt`), and the pages then read the books again.
- **Contacts are entries too**: money lent, borrowed or given and a bill or an income shared is a `record` or `change` like any other, its `form` as `/api/entries` takes it, and undoing any of it is a `delete`. What follows from it (paying back the oldest first, evening out who is owed both ways) is worked out by each side for itself, so the entry that evens out has an id of the phone's own until the server's comes. Someone's details are like an account's.
- **A merge is followed.** An account, a category or an envelope merged into another since the person made the change is read as the one it went into, however many merges later (`merges`, written by the merge itself; `PhoneService._followed`). Parts of a split that meet in one are added up. The phone needs to know nothing of it: it sends what waits before it downloads. What no longer makes sense (a transfer between the two that are now one) is refused with its reason.

## A phone app too old for the server

When a change to the server would make older apps sync wrongly, raise `FINODE_OLDEST_IOS_BUILD` or `FINODE_OLDEST_ANDROID_BUILD` (the build number, 0 for none) and set `FINODE_IOS_UPDATE_URL` or `FINODE_ANDROID_UPDATE_URL` to the store's page (`oldest_app.py`; 2026-12-30). Such an app is refused at `/api/sync` alone, with 426 and `code: app-too-old`. It treats that as having no network: the pages open and what is done waits, never stuck. Above the tab bar it says **Update finode to go on syncing**, and the Sync page says the same, both with **Update** when the address is known. The first answer from the feed after that takes the line away. Have the new build in the stores before raising the number.

## Books that only the phone has

The phone apps open without signing in (the owner's choice, 2026-12-27; mock-ups in project files `no-sign-in/`). Until the person turns sync on, their books are only on the phone, in the same database.

| The phone's books | `epoch` | What a change does |
|---|---|---|
| Its own, no account | `own` | Goes straight into the rows. Nothing waits and nothing is sent |
| The account's, signed in | The server's | Is done to the copy and sent, as above |
| The account's, but the sign-in ran out ("Paused") | The server's | Is done to the copy and waits. It goes once the same person signs in again |

- **Turning sync on** (Settings › Sync, "I already use finode" on the empty Envelopes page) is signing in or making an account. The phone downloads the account's books beside its own (`Joining`) and compares them:
  - the account has nothing: the phone's books go up as a backup file (`POST /api/restore`), and are then read back;
  - the phone has nothing, or both have the same: the account's are taken;
  - both have books of their own: the person picks which to keep. The others are first saved as a backup file on the phone. The phone's take the place of the account's only with the password (`POST /api/restore` with `password`), since a token alone never erases anything.
- If any of it fails, nothing has changed on the phone and it is not signed in.
- **Turning sync off** signs the phone out and keeps the books on both sides. From then on they are two.
- **The phones' own backups** (iCloud, Google) hold the books and what waits to be sent; the sign-in stays out of them. A phone set up from one opens on its books, Paused if they were an account's.
- **Back up, Restore and Export** are done on the phone (`Backup`, `Export`), in the format of the server's `/api/backup`. Import needs sync: the server reads the ledger file.

## Worked examples

A phone that works its pages out itself must come to the server's figures to the last paisa, in Swift and in Kotlin. `shared/examples/worked/*.json` holds the three to the same answers: sets of books as `/api/sync` gives them, and what every page says of them.

- Each file has `about`, `rows` (the books, by table, as a phone keeps them, without revisions), `totals`, and `days`: a day to take as today, and the `pages` read on it, each a `path` of the API and its `answer`. The later days read the same books when more of what is dated ahead has happened.
- `new-contact` is empty books, `cards` the billing cycles (a statement day some months lack, late posting, refunds, overpaying), `household` every feature, `many` half a year of entries with more than one page.
- The books are written through the API by `tests/worked/books.py`, with the day, the moments and the ids fixed (`clock.py`), and `pages.py` lists the pages. **The server's test also rebuilds the books from `rows` alone and reads the pages again**, so a page that needs something the feed does not carry fails there, before a phone finds out.
- A test fails when an answer changes. If the change is meant, `make worked-examples` writes the files again: read the difference, then commit it. The phones' own tests then fail until they agree.
- The phones' tests (`WorkedPagesTest.kt`, `WorkedPagesTests.swift`) read the same files and compare every page they work out themselves; pages still read from the server are skipped there.

- `changes.json` is the other direction: actions a phone can take, one after another on the `household` books, and what each did to the entry, move, account, category, envelope or tag it names, or why it was refused (`test_worked_changes.py`; the server makes them through `POST /api/sync`). A phone makes the same actions on its own rows and must come to the same, in the same words (`WorkedChangesTest.kt`, `WorkedChangesTests.swift`).

## Changing what is synced

- **A new table or column**: add the table to `SYNCED`, and write a migration that installs its triggers (each migration carries its own copy) and lists the rows already there. A new column on a synced table reaches a phone only when its row next changes: when phones need it for old rows, the migration gives each person a new epoch.
- **A column that goes**: an app already installed may not be able to read a row without it. Give its last value in `STILL_SENT` (`services/sync/sync.py`), so the feed goes on sending it until no such app is in use (`accounts.pinned`, 2026-12-27).
- **An action or a field that is renamed**: an app already installed goes on sending the old words, and a phone can hold them in what waits when it is updated. Both are read: `OLD_ACTIONS` in `schemas/sync.py` on the server, `asCalledNow` (`Waiting.kt`) and `Waiting.read` (`Waiting.swift`) on the phones, where a change that can't be read would be dropped without a word (a person became a contact, 2026-12-27). The server is updated before the apps: it answers 422 to an action it doesn't know yet.
- **SQLite drops a table's triggers when a migration rebuilds the table**; `migrations/env.py` puts them back. Postgres does not.
- **A database put back from a copy** (not finode's own restore, which writes through the triggers) goes back to older revisions that phones may be past. Give everyone a new epoch: `UPDATE sync_states SET epoch = replace(gen_random_uuid()::text, '-', '');`
- The feed holds nothing of its own, so it is not in a backup file.
