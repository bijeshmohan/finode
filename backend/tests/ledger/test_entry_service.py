"""Saving an entry from a form (services/entries/entry.py): what /api/entries records."""

from decimal import Decimal
from uuid import UUID

import pytest

from finode.models.transaction import PostingSide
from finode.schemas.entry import ContactShare, EntryForm, EntryRow, ExpenseShare, IncomePart, IncomeShare
from finode.services.entries.entry import check_blank, postings_of
from tests.books import category, post_account
from tests.svc import entries, services


@pytest.fixture
def places(client, root_accounts):
    def account(name, root, **extra):
        made = post_account(client, {"name": name, "parent_id": root_accounts[root], **extra})
        assert made.status_code == 201, made.text
        return UUID(made.json()["id"])

    return {
        "bank": account("Bank", "Assets", balance="1000"),
        "loan": account("Home Loan", "Liabilities", on_budget=False),
        "food": UUID(category(client, "Food")["id"]),
        "emi": UUID(category(client, "EMI")["id"]),
        "salary": UUID(category(client, "Salary", "income")["id"]),
        "ada": UUID(client.post("/api/contacts/", json={"name": "Ada"}).json()["id"]),
        "expenses": root_accounts["Expenses"],
        "liabilities": root_accounts["Liabilities"],
    }


def rows(*lines) -> list[EntryRow]:
    return [
        EntryRow(choice=c, side=PostingSide(s), amount=Decimal(a), **extra)
        for c, s, a, *more in lines
        for extra in (more[0] if more else {},)
    ]


def form(kind="expense", lines=(), **extra) -> EntryForm:
    return EntryForm(kind=kind, rows=rows(*lines), **extra)


def balanced(session) -> bool:
    return services(session).reports.trial_balance().balanced


def test_an_expense_on_a_category(session, places):
    saved = entries(session).create(
        form(lines=((places["bank"], "credit", "30"), (places["food"], "debit", "30")), payee="Swiggy")
    )
    assert saved.recorded == "transaction"
    entry = services(session).transactions.read(saved.transaction_id)
    line = next(p for p in entry.postings if p.side == PostingSide.DEBIT)
    assert str(line.account_id) == str(places["expenses"]) and line.category_id == places["food"]
    assert balanced(session)


def test_a_contact_on_a_transfer_is_a_loan(client, session, places):
    saved = entries(session).create(
        form("transfer", ((places["bank"], "credit", "200"), (places["ada"], "debit", "200")))
    )
    assert saved.recorded == "transfer"
    assert client.get(f"/api/contacts/{places['ada']}").json()["receivable"] == "200.00"
    assert balanced(session)


def test_naming_a_contact_after_at_is_a_gift(client, session, places):
    saved = entries(session).create(
        form(
            lines=((places["bank"], "credit", "50"), (places["food"], "debit", "50")),
            payee="Ada",
            payee_contact=places["ada"],
        )
    )
    activity = client.get(f"/api/contacts/{places['ada']}/activity").json()
    assert str(saved.transaction_id) in str(activity)
    assert client.get(f"/api/contacts/{places['ada']}").json()["receivable"] == "0.00", "a gift leaves nothing owed"


def test_editing_a_loan_into_an_ordinary_entry_releases_it(client, session, places):
    service = entries(session)
    saved = service.create(form("transfer", ((places["bank"], "credit", "200"), (places["ada"], "debit", "200"))))
    again = service.update(
        saved.transaction_id, form(lines=((places["bank"], "credit", "200"), (places["food"], "debit", "200")))
    )
    assert again.transaction_id == saved.transaction_id and again.recorded == "transaction"
    assert client.get(f"/api/contacts/{places['ada']}").json()["receivable"] == "0.00"
    assert services(session).transactions.read(saved.transaction_id) is not None
    assert balanced(session)


def test_a_failed_edit_leaves_the_loan_as_it_was(client, session, places):
    service = entries(session)
    saved = service.create(form("transfer", ((places["bank"], "credit", "200"), (places["ada"], "debit", "200"))))
    with pytest.raises(ValueError):
        service.update(
            saved.transaction_id, form(lines=((places["bank"], "credit", "200"), (places["food"], "debit", "150")))
        )
    assert client.get(f"/api/contacts/{places['ada']}").json()["receivable"] == "200.00"
    assert balanced(session)


def test_refusals_say_why(session, places):
    with pytest.raises(
        ValueError, match="a contact goes on one side, one of your accounts on the other, for one amount!"
    ):
        entries(session).create(form("transfer", ((places["ada"], "credit", "10"), (places["ada"], "debit", "10"))))


def test_an_unknown_entry(session, places):
    with pytest.raises(LookupError):
        entries(session).update(
            UUID("00000000-0000-4000-8000-0000000000aa"),
            form(lines=((places["bank"], "credit", "1"), (places["food"], "debit", "1"))),
        )


def test_what_a_form_cannot_say_is_refused(session, places):
    save = entries(session).create
    bank, ada, food = places["bank"], places["ada"], places["food"]
    lent = ((bank, "credit", "50"), (ada, "debit", "50"))
    for asked, why in (
        (form("transfer", (*lent[:1], (food, "debit", "10"), (ada, "debit", "40"))), "one of your accounts"),
        (form("transfer", ((None, "credit", "50"), lent[1])), "one of your accounts"),
        (form("transfer", ((bank, "credit", "40"), lent[1])), "must be the same"),
        (form("transfer", (lent[0], (ada, "debit", "50", {"category_id": food}))), "takes no category"),
    ):
        with pytest.raises(ValueError, match=why):
            save(asked)
    with pytest.raises(ValueError, match="every posting needs an account"):
        postings_of(rows((None, "debit", "5")), {})
    with pytest.raises(ValueError, match="say what it was for"):
        check_blank(rows((None, "debit", "5"), (ada, "credit", "5")), {ada})
    with pytest.raises(ValueError, match="amount is required"):
        save(EntryForm(kind="expense", share=ExpenseShare(contacts=[ContactShare(contact_id=ada)])))
    with pytest.raises(ValueError, match="has no entry"):
        entries(session)._shared_id(None)


def test_a_retry_answers_with_what_was_recorded(session, places):
    shared = IncomeShare(account_id=places["bank"], contacts=[IncomePart(contact_id=places["ada"], theirs=Decimal(4))])
    income = EntryForm(kind="income", payee="Client", total=Decimal(10), share=shared)
    first = entries(session).create(income, "income-key")
    assert first.recorded == "income-shared"
    assert entries(session).create(income, "income-key") == first


def test_sharing_an_entry_that_is_gone(session, places):
    shared = IncomeShare(account_id=places["bank"], contacts=[IncomePart(contact_id=places["ada"], theirs=Decimal(4))])
    with pytest.raises(LookupError):
        entries(session).update(places["bank"], EntryForm(kind="income", total=Decimal(10), share=shared))


def test_an_edit_that_breaks_half_way_changes_nothing(session, places, monkeypatch):
    lines = ((places["bank"], "credit", "30"), (places["food"], "debit", "30"))
    saved = entries(session).create(form(lines=lines, payee="Swiggy"))
    saving = entries(session)

    def broken(*args):
        raise RuntimeError("the database went away")

    monkeypatch.setattr(saving.transactions, "update", broken)
    with pytest.raises(RuntimeError):
        saving.update(saved.transaction_id, form(lines=lines, payee="Zomato"))
    assert services(session).transactions.read(saved.transaction_id).payee == "Swiggy"


def test_an_amount_in_an_address_that_is_not_one_is_left_out(client, places):
    card = post_account(client, {"name": "Visa", "parent_id": places["liabilities"]}).json()["id"]
    for typed, shown in (("1,200.50", "1200.50"), ("lots", None), ("", None)):
        seen = client.get("/api/views/entry-form", params={"pay": card, "amount": typed}).json()
        assert seen["total"] == shown, typed
