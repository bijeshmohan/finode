"""The change feed: what a phone needs to bring its own copy of the books up to date (docs/developer/reference/sync.md)."""

from typing import Any

from ...clock import local_today
from ...models.sync_triggers import SYNCED
from ...models.utils import normalize_amount
from ...repositories.profile import ProfileRepository
from ...repositories.sync import SyncRepository
from ...schemas.sync import SyncPage, SyncTotals
from ..ledger.account import AccountService

PAGE = 2000

# Columns that are gone but that an installed app cannot read a row without: the iPhone app from before 2026-12-27
# refuses an account with no `pinned`, and with it the whole download. Take one out once no such app is in use.
STILL_SENT: dict[str, dict[str, Any]] = {"accounts": {"pinned": False}}


class SyncService:
    def __init__(self, sr: SyncRepository, accounts: AccountService, pr: ProfileRepository):
        self.sr = sr
        self.accounts = accounts
        self.pr = pr

    def changes(self, epoch: str | None, after: int, limit: int = PAGE) -> SyncPage:
        """A page of what changed after revision `after` of `epoch` (everything, for a phone with nothing yet)."""
        # A new person's roots and profile are made on their first read, as every other screen makes them.
        self.accounts.ensure_roots()
        self.pr.get_or_create()
        self.pr.db.commit()
        self.sr.freeze()
        state = self.sr.state()
        if state is None:
            raise RuntimeError("the books have no revision: are the sync triggers installed?")
        current, head = state
        reset = epoch != current or after > head
        if reset:
            after = 0
        found, more = self.sr.changes(after, limit)
        keys: dict[str, dict[str, int]] = {}
        deleted: dict[str, list[str]] = {}
        for table, key, revision, gone in found:
            if gone:
                deleted.setdefault(table, []).append(key)
            else:
                keys.setdefault(table, {})[key] = revision
        rows: dict[str, list[dict[str, Any]]] = {}
        for table in SYNCED:
            if wanted := keys.get(table):
                values = self.sr.rows(table, list(wanted))
                rows[table] = [
                    {**values[key], **STILL_SENT.get(table, {}), "revision": revision}
                    for key, revision in wanted.items()
                ]
        return SyncPage(
            epoch=current,
            revision=found[-1].revision if more else head,
            reset=reset,
            more=more,
            today=local_today(),
            rows=rows,
            deleted=deleted,
            totals=None if more else self._totals(),
        )

    def _totals(self) -> SyncTotals:
        return SyncTotals(
            accounts={k: normalize_amount(v) for k, v in self.sr.account_totals().items()},
            envelopes={k: normalize_amount(v) for k, v in self.sr.envelope_totals().items()},
        )
