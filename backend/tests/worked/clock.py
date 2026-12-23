"""Makes a ledger come out the same on every run: the day, the moments and the ids are all decided here."""

import os
import random
from datetime import UTC, date, datetime, timedelta, tzinfo

import pytest

from finode import clock
from finode.models import utils


class Frozen:
    """`today` is the day finode believes it is; every new row is a second younger than the one before it."""

    def __init__(self, today: date):
        self.today = today
        self.moment = datetime(2026, 1, 1, tzinfo=UTC)

    def tick(self) -> datetime:
        self.moment += timedelta(seconds=1)
        return self.moment


def freeze(monkeypatch: pytest.MonkeyPatch, today: date) -> Frozen:
    frozen = Frozen(today)

    class Day(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            return datetime(frozen.today.year, frozen.today.month, frozen.today.day, 12, tzinfo=tz)

    class Moment(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            return frozen.tick()

    monkeypatch.setattr(clock, "datetime", Day)
    monkeypatch.setattr(utils, "datetime", Moment)
    # uuid4 reads its bytes from here.
    monkeypatch.setattr(os, "urandom", random.Random(20261223).randbytes)
    return frozen
