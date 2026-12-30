"""What the repositories answer when what is asked for is not there (deleted meanwhile, or another person's), and the
few rules they keep themselves. The services check first; these are what holds when two requests meet."""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from finode import formatting, ratelimit, version
from finode.mcp_server import context
from finode.models.contact import Split
from finode.repositories import AccountRepository, ProfileRepository, TransactionRepository
from finode.repositories.cache import remember, remembered
from finode.repositories.category import CategoryRepository
from finode.repositories.envelope import EntryMove, EnvelopeRepository
from finode.repositories.obligation import ObligationRepository
from finode.repositories.profile import LoginGoneError
from finode.repositories.shared_expense import SharedExpenseRepository
from finode.repositories.sync import SyncRepository
from finode.schemas.account import AccountUpdate
from finode.schemas.contact import AllocationIn, ContactCreate
from finode.schemas.profile import ProfileUpdate
from finode.schemas.shared_income import IncomePartIn, SharedIncomeCreate
from finode.schemas.transaction import PostingCreate, TransactionUpdate
from tests.conftest import TEST_USER_ID

GONE = uuid4()


def test_an_account_that_is_gone(session):
    accounts = AccountRepository(session, TEST_USER_ID)
    assert accounts.update(GONE, AccountUpdate(name="x")) is None
    assert accounts.delete(GONE) is None
    assert accounts.place(GONE, uuid4(), "x", None) is None


def test_an_entry_that_is_gone(session, client, root_accounts):
    entries = TransactionRepository(session, TEST_USER_ID)
    entries.repost(GONE)
    assert entries.update(GONE, TransactionUpdate(payee="x")) is None
    assert entries.delete(GONE) is None
    with pytest.raises(LookupError):
        entries.replace_lines(GONE, [], None)
    with pytest.raises(LookupError):
        entries.rename_tag("none", "other")
    with pytest.raises(LookupError):
        entries.delete_tag("none")
    assert entries.postings_for_categories([]) == []


def test_a_line_whose_category_is_not_a_category(session, client, root_accounts):
    with pytest.raises(ValueError, match="no account"):
        TransactionRepository(session, TEST_USER_ID)._line_accounts(
            [[PostingCreate(category_id=GONE, side="debit", amount=1)]]
        )
    with pytest.raises(ValueError, match="no account yet"):
        _ = PostingCreate(category_id=GONE, side="debit", amount=1).target


def test_lines_from_a_day_on(session, client, account):
    entries = TransactionRepository(session, TEST_USER_ID)
    assert entries.postings_for_accounts([UUID(account["id"])], date_from=date(2026, 1, 1)) == []


def test_a_reference_of_another_source_is_not_the_one_asked_for(client, session, account, expense_account):
    lines = [
        {"category_id": expense_account["id"], "side": "debit", "amount": "5"},
        {"account_id": account["id"], "side": "credit", "amount": "5"},
    ]
    for source, reference in (("upi", "1"), ("gmail", "2"), ("upi", "2")):
        sent = {"postings": lines, "source": source, "external_id": reference}
        assert client.post("/api/transactions/", json=sent).status_code == 201
    found = TransactionRepository(session, TEST_USER_ID).find_by_references([("upi", "1"), ("gmail", "2")])
    assert set(found) == {("upi", "1"), ("gmail", "2")}, "('upi', '2') matches both columns, not the pair"


def test_a_category_that_is_gone(session, client, root_accounts):
    categories = CategoryRepository(session, TEST_USER_ID)
    with pytest.raises(ValueError, match="not found"):
        categories.account(GONE)
    with pytest.raises(ValueError, match="no root"):
        categories.add("x", "saving", "tag", None)


def test_the_budget_ledger_keeps_its_own_rules(session, client, root_accounts):
    envelopes = EnvelopeRepository(session, TEST_USER_ID)
    assert envelopes.spends_of([]) == {}
    nothing = EntryMove(uuid4(), date(2026, 1, 1), Decimal(0), Decimal(0), [(uuid4(), Decimal(0))])
    envelopes.post_entries([nothing])
    assert envelopes.fills() == []
    move = SimpleNamespace(id=uuid4())
    with pytest.raises(ValueError, match="add up to zero"):
        envelopes._add_legs(move, {uuid4(): Decimal(1)})


def test_obligations_asked_for_by_id(session):
    owed = ObligationRepository(session, TEST_USER_ID)
    assert owed.obligations(ids=[GONE]) == []
    assert owed.settled() == {}
    assert owed.settled_days([]) == {}
    assert SharedExpenseRepository(session, TEST_USER_ID).read(GONE) is None


def test_a_profile_two_requests_make_at_once(session, monkeypatch: pytest.MonkeyPatch):
    profiles = ProfileRepository(session, TEST_USER_ID)
    commit, read = session.commit, profiles.read

    def beaten() -> None:
        commit()
        raise IntegrityError("insert", {}, Exception("unique"))

    monkeypatch.setattr(session, "commit", beaten)
    assert profiles.get_or_create().user_id == TEST_USER_ID, "the other request's profile is read"
    monkeypatch.setattr(profiles, "read", lambda: None)
    with pytest.raises((LoginGoneError, IntegrityError)):
        profiles.get_or_create()
    monkeypatch.undo()
    assert read() is not None


def test_a_page_of_changes_is_read_at_one_moment(session, monkeypatch: pytest.MonkeyPatch):
    """Only Postgres has the isolation level; the tests run on SQLite."""
    asked: list[dict] = []
    monkeypatch.setattr(session, "get_bind", lambda: SimpleNamespace(dialect=SimpleNamespace(name="postgresql")))
    monkeypatch.setattr(session, "connection", lambda execution_options: asked.append(execution_options))
    SyncRepository(session, TEST_USER_ID).freeze()
    monkeypatch.undo()
    assert asked == [{"isolation_level": "REPEATABLE READ"}]


def test_a_change_that_is_refused_leaves_no_receipt(session):
    changes = SyncRepository(session, TEST_USER_ID)
    with pytest.raises(ZeroDivisionError), changes.receipted("k", lambda: None):
        raise ZeroDivisionError
    session.commit()
    assert changes.receipt("k") is None


def test_nothing_is_remembered_while_something_waits_to_be_written(session):
    remember(session, ("a",), 1)
    assert remembered(session, ("a",), lambda: 2) == 1
    session.info.pop("read_memory")
    waiting = Split(user_id=TEST_USER_ID, description="x", date=date(2026, 1, 1), total_amount=1, split_method="equal")

    def load() -> int:
        session.add(waiting)
        return 3

    assert remembered(session, ("b",), load) == 3
    remember(session, ("b",), 4)
    assert ("b",) not in session.info.get("read_memory", {})
    session.expunge(waiting)


# Small rules with no screen of their own.


def test_no_amount_is_no_text():
    assert formatting.money(None, "indian") == ""


def test_attempts_of_long_ago_are_forgotten():
    limiter = ratelimit.attempts.__class__()
    for n in range(10_001):
        limiter.hit(f"old {n}", now=0)
    limiter.hit("new", now=4_000)
    assert list(limiter._hits) == ["new"]
    for n in range(10_001):
        limiter.hit(f"fresh {n}", now=4_000)
    assert len(limiter._hits) == 10_002, "those still counted are kept"


def test_the_version_of_a_copy_without_its_project_file(monkeypatch: pytest.MonkeyPatch):
    def missing(*_: object, **__: object) -> None:
        raise OSError

    monkeypatch.setattr(version.Path, "open", missing)
    assert version._read() == "unknown"


@pytest.mark.parametrize(
    "make",
    [
        lambda: ContactCreate(name="A\x07B"),
        lambda: AllocationIn(obligation_id=GONE, amount=0),
        lambda: IncomePartIn(contact_id=GONE, amount=0),
        lambda: SharedIncomeCreate(description="  ", total_amount=1),
    ],
)
def test_what_a_form_may_not_say(make):
    with pytest.raises(ValidationError):
        make()


def test_a_name_can_be_cleared():
    assert ProfileUpdate(first_name=None).first_name is None


def test_a_change_nobody_signs_leaves_who_made_the_last_one(client, session, account, expense_account):
    lines = [
        {"category_id": expense_account["id"], "side": "debit", "amount": "5"},
        {"account_id": account["id"], "side": "credit", "amount": "5"},
    ]
    made = client.post("/api/transactions/", json={"postings": lines}).json()
    changed = TransactionRepository(session, TEST_USER_ID).update(UUID(made["id"]), TransactionUpdate(payee="x"))
    assert changed is not None and changed.updated_via == made["updated_via"]
    session.commit()


def test_an_assistant_reads_the_apps_own_database(session):
    with context._default_session() as db:
        assert db.get_bind() is not session.get_bind()
