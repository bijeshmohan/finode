from collections.abc import Generator
from decimal import Decimal
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlmodel import Session, SQLModel, create_engine, select
from sqlmodel.pool import StaticPool

from finode.auth.identity import CookieSession, CurrentUser, require_authenticated_user, require_cookie_session
from finode.dependencies import get_db_session
from finode.main import app
from finode.models import SYNCED, Book
from finode.models.transaction import PostingSide
from finode.repositories import TransactionRepository

from .books import category, post_account

TEST_USER_ID = UUID("00000000-0000-4000-8000-000000000001")


@pytest.fixture(autouse=True)
def deployment_settings_off(monkeypatch: pytest.MonkeyPatch):
    """Settings a real deployment switches on in .env must not change what the tests see."""
    from finode.config import settings

    for name, value in (
        ("test_notice", False),
        ("feedback_email", None),
        ("operator_name", None),
        ("support_email", None),
        ("password_reset", False),
        ("signup_code", None),
        ("signup_confirm_email", False),
        ("open_signup", False),
        ("supabase_service_role_key", None),
        ("max_users", 10),
        ("timezone", None),
    ):
        monkeypatch.setattr(settings, name, value)


@pytest.fixture(scope="session")
def _scratch_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with engine.connect() as connection:
        connection.exec_driver_sql("ATTACH DATABASE ':memory:' AS auth")
        connection.commit()
    SQLModel.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def never_the_real_database(monkeypatch: pytest.MonkeyPatch, _scratch_engine):
    """The app's own engine points at the database in .env (production, on the owner's machine). A test that reaches a door
    nobody overrode (the assistants' /mcp without a token, say) must find an empty scratch database, never the real one."""
    from finode import database
    from finode.mcp_server import context

    monkeypatch.setattr(database, "engine", _scratch_engine)
    monkeypatch.setattr(context, "session_factory", lambda: Session(_scratch_engine))


@pytest.fixture(autouse=True)
def fresh_attempt_limits():
    """The sign-in and sign-up counters live in memory: every test starts with a clean slate."""
    from finode.auth.locks import forget
    from finode.ratelimit import attempts

    forget()
    attempts.clear()
    yield
    attempts.clear()


@pytest.fixture
def session() -> Generator[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    # A single shared connection, so the in-memory databases live as long as the engine. The session
    # commits for real: a service that rolls back only undoes its own unfinished work.
    with engine.connect() as connection:
        connection.exec_driver_sql("ATTACH DATABASE ':memory:' AS auth")
        connection.commit()
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    budget_follows_the_books(engine)
    the_feed_lists_every_row(engine)


def budget_follows_the_books(engine: Engine) -> None:
    """After every test, whatever it did: each move's legs add up to zero, and each person's Unallocated and envelopes
    hold exactly what the budget's accounts do, entry by entry (the two ledgers never drift apart)."""
    with Session(engine) as session:
        for owner in session.exec(select(Book.user_id)).all():
            tr = TransactionRepository(session, owner)
            apart = tr.er.out_of_step(tr.entry_moves())
            assert not apart, f"the budget ledger does not follow {apart}"
            entries = {p.transaction_id for p in tr.all_postings()}
            totals: dict[UUID, Decimal] = {}
            for leg in tr.er.legs():
                totals[leg.move_id] = totals.get(leg.move_id, Decimal(0)) + leg.amount
                assert leg.transaction_id is None or leg.transaction_id in entries, "a move outlived its entry"
            assert not any(totals.values()), "a move's legs do not add up to zero"
            owed = -sum(
                (p.amount if p.side == PostingSide.DEBIT else -p.amount)
                for p in tr.all_postings()
                if p.account_id in tr.er.credit_accounts()
            )
            kept = tr.er.credit_owed()
            assert kept == owed, "Credit Dues does not hold what is owed on Credit accounts"


def the_feed_lists_every_row(engine: Engine) -> None:
    """After every test, however it wrote: the change feed (models/sync.py) lists every row a phone keeps, once, and
    says of every other row it knows that it was deleted. A phone that reads it has exactly what the server has."""
    with engine.connect() as connection:
        listed: dict[tuple[str, bool], set[str]] = {}
        for table, key, deleted in connection.exec_driver_sql("SELECT table_name, row_key, deleted FROM sync_changes"):
            listed.setdefault((table, bool(deleted)), set()).add(key)
        for table, parts in SYNCED.items():
            keys = connection.exec_driver_sql(f"SELECT {" || ':' || ".join(parts)} FROM {table}").scalars().all()
            assert set(keys) == listed.get((table, False), set()), f"the feed missed a change to {table}"
            assert not set(keys) & listed.get((table, True), set())


@pytest.fixture
def client(session: Session) -> Generator[TestClient]:
    def get_session_override():
        session.info.pop("read_memory", None)  # in production every request has its own session, hence its own memory
        return session

    def auth_override():
        return CurrentUser(id=TEST_USER_ID, email="test@example.com")

    app.dependency_overrides[get_db_session] = get_session_override
    app.dependency_overrides[require_authenticated_user] = auth_override
    app.dependency_overrides[require_cookie_session] = lambda: CookieSession(
        user=auth_override(), access_token="test-access-token"
    )
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def root_accounts(client: TestClient) -> dict[str, str]:
    response = client.get("/api/accounts/")
    assert response.status_code == 200
    accounts = response.json()
    return {a["name"]: a["id"] for a in accounts if a["parent_id"] is None}


@pytest.fixture
def account(client: TestClient, root_accounts: dict[str, str]) -> dict:
    response = post_account(
        client,
        {"name": "checking", "details": None, "type": "assets.cash"},
    )
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def other_account(client: TestClient, root_accounts: dict[str, str]) -> dict:
    response = post_account(
        client,
        {"name": "savings", "details": None, "type": "assets.cash"},
    )
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def expense_account(client: TestClient) -> dict:
    return category(client, "groceries")


@pytest.fixture
def income_account(client: TestClient) -> dict:
    return category(client, "salary", "income")


@pytest.fixture
def svc(session):
    """The services for the test user, for checking what the code does without a route (see tests/svc.py)."""
    from .svc import services

    return services(session)
