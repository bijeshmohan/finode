"""The services for the test user, for tests that check what the code does without going through a route."""

import json
from types import SimpleNamespace

from finode.repositories import AccountRepository, ProfileRepository, TransactionRepository
from finode.repositories.category import CategoryRepository
from finode.repositories.envelope import EnvelopeRepository
from finode.repositories.recurring import RecurringRepository
from finode.services.account import AccountService
from finode.services.budget import BudgetService
from finode.services.category import CategoryService
from finode.services.envelope import EnvelopeService
from finode.services.recurring import RecurringService
from finode.services.report import ReportService
from finode.services.transaction import TransactionService

from .conftest import TEST_USER_ID


def services(session, user=TEST_USER_ID, origin="api"):
    ar, tr, pr = (
        AccountRepository(session, user),
        TransactionRepository(session, user),
        ProfileRepository(session, user),
    )
    accounts = AccountService(ar, tr, pr)
    return SimpleNamespace(
        accounts=accounts,
        transactions=TransactionService(tr, ar, pr, origin=origin),
        reports=ReportService(accounts, tr),
        categories=CategoryService(accounts),
        budget=BudgetService(accounts, tr, EnvelopeRepository(session, user)),
        envelopes=EnvelopeService(accounts, tr, EnvelopeRepository(session, user)),
        recurring=RecurringService(
            RecurringRepository(session, user), accounts, TransactionService(tr, ar, pr, origin="recurring")
        ),
    )


def uncategorised(session, kind, user=TEST_USER_ID):
    """The Expenses or Income root of a kind ("expense", "income"; older names read too), which finode reads as its
    Uncategorised: a line on the root waits to be categorised."""
    kind = {"expense": "expense", "income": "income"}.get(kind, kind)

    AccountService(
        AccountRepository(session, user), TransactionRepository(session, user), ProfileRepository(session, user)
    ).ensure_roots()
    session.commit()
    return CategoryRepository(session, user).uncategorised(kind)


def signed_in(client):
    """The session and the user a test client's requests run as (conftest's overrides, or a test's `as_user`)."""
    from finode.auth.identity import require_authenticated_user
    from finode.dependencies import get_db_session

    overrides = client.app.dependency_overrides
    return overrides[get_db_session](), overrides[require_authenticated_user]().id


def report(client, name, params=None):
    """A report (services/report.py) as JSON, for whoever the client is signed in as: `trial-balance`, `net-worth`,
    `summary` or `breakdown`, with the parameters the assistants' tools take (dates as text). The reports have no route
    of their own since 2026-12-19: the assistants and Home read them."""
    from datetime import date

    session, user = signed_in(client)
    reports = services(session, user).reports
    p = {
        k: date.fromisoformat(v) if k in ("as_of", "date_from", "date_to") and v else v
        for k, v in (params or {}).items()
    }
    if name == "trial-balance":
        return plain(reports.trial_balance(p.get("as_of")))
    if name == "net-worth":
        return plain(reports.net_worth(p.get("as_of")))
    if name == "summary":
        return plain(reports.summary(p.get("date_from"), p.get("date_to")))
    if name == "breakdown":
        root = "Income" if p.get("kind") == "income" else "Expenses"
        return plain(reports.breakdown(root, p.get("date_from"), p.get("date_to")))
    raise ValueError(f"no report called {name}")


def month(client, when=None):
    """A month read through the envelopes (services/budget.py) as JSON, for whoever the client is signed in as: what
    Home and a category's page read. `when` is any day of the month (text or a date); this month by default."""
    from datetime import date

    session, user = signed_in(client)
    day = date.fromisoformat(when) if isinstance(when, str) else when
    return plain(services(session, user).budget.view(day))


def envelopes(client, as_of=None):
    """Every envelope and Unallocated (services/envelope.py) as JSON, counted to today or to `as_of` (text or a date),
    for whoever the client is signed in as. The screens read the same through /api/views/envelopes."""
    from datetime import date

    session, user = signed_in(client)
    day = date.fromisoformat(as_of) if isinstance(as_of, str) else as_of
    return plain(services(session, user).envelopes.view(day))


def unallocated(client):
    """What is in the budget's accounts and in no envelope, as text ("1000.00")."""
    return envelopes(client)["unallocated"]


def balanced(client):
    """Whether the books of whoever the client is signed in as balance."""
    return report(client, "trial-balance")["balanced"]


def plain(model):
    """A response model as the JSON a client would have read (Decimals as strings, dates as text)."""
    if isinstance(model, list):
        return [plain(m) for m in model]
    return json.loads(model.model_dump_json())


def entries(session, user=TEST_USER_ID, origin="web"):
    """The service that saves an entry from a form (services/entry.py), wired as finode/dependencies.py wires it."""
    from finode.repositories.obligation import ObligationRepository
    from finode.repositories.shared_expense import SharedExpenseRepository
    from finode.services.contact import ContactService
    from finode.services.entry import EntryService
    from finode.services.expense_sharing import ExpenseSharingService
    from finode.services.income_sharing import IncomeSharingService
    from finode.services.obligation import ObligationService
    from finode.services.settlement import SettlementService
    from finode.services.transfer import TransferService

    ar, tr, pr = (
        AccountRepository(session, user),
        TransactionRepository(session, user),
        ProfileRepository(session, user),
    )
    accounts = AccountService(ar, tr, pr)
    contacts = ContactService(accounts)
    with_people = TransactionService(tr, ar, pr, origin=origin, contacts=True)
    ob = ObligationRepository(session, user)
    settlements = SettlementService(
        contacts, with_people, ob, ObligationService(tr, ob), SharedExpenseRepository(session, user)
    )
    return EntryService(
        transactions=TransactionService(tr, ar, pr, origin=origin),
        accounts=accounts,
        categories=CategoryService(accounts),
        contacts=contacts,
        transfers=TransferService(contacts, with_people, ob, settlements),
        expenses=ExpenseSharingService(contacts, with_people, ob, SharedExpenseRepository(session, user)),
        incomes=IncomeSharingService(contacts, with_people, ob),
    )
