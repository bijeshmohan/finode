"""Every account a person adds is of a type (Cash, Credit), carried as a column, and sits under that type's own parent
account (Assets › Cash › HDFC). finode makes the parents; nobody renames, moves, closes, deletes, merges, pins or posts to
them, and finode never picks a type for anyone."""

from decimal import Decimal

import pytest
from sqlmodel import select

from finode.models import Account, Posting
from finode.schemas.account import AccountCreate, AccountUpdate
from finode.schemas.contact import ContactCreate
from finode.schemas.transaction import PostingCreate, TransactionCreate
from finode.services.account_types import TYPE_KEYS, in_budget, type_key
from finode.services.contact import ContactService
from tests.svc import services


@pytest.fixture
def s(session):
    s = services(session)
    s.accounts.ensure_roots()
    return s


def _make(s, name, key, **extra):
    return s.accounts.create(AccountCreate(name=name, type=key, **extra))


def _roots(s):
    return s.accounts.ar.root_ids()


def _parents(s):
    return {a.system_key: a for a in s.accounts.ar.list() if a.system_key}


def test_a_new_account_sits_under_its_types_parent(s):
    hdfc = _make(s, "HDFC", "assets.cash")
    amex = _make(s, "Amex", "liabilities.cards")
    parents = _parents(s)
    assert hdfc.parent_id == parents["assets.cash"].id and hdfc.type == "assets.cash"
    assert amex.parent_id == parents["liabilities.cards"].id and amex.type == "liabilities.cards"
    by_id = {a.id: a for a in s.accounts.ar.list()}
    assert by_id[hdfc.id].type == "assets.cash", "the type is the account's own column"


def test_each_type_has_one_parent_under_its_root(s):
    roots = _roots(s)
    parents = _parents(s)
    assert {k: (p.name, p.parent_id, p.type) for k, p in parents.items()} == {
        "assets.cash": ("Cash", roots["Assets"], None),
        "liabilities.cards": ("Credit", roots["Liabilities"], None),
        "assets.investment": ("Reserve", roots["Assets"], None),
        "liabilities.loan": ("Loan", roots["Liabilities"], None),
        "assets.contacts": ("Contacts", roots["Assets"], None),
        "liabilities.contacts": ("Contacts", roots["Liabilities"], None),
    }
    s.accounts.ensure_roots()
    assert len(_parents(s)) == 6, "made once"


def test_a_parents_balance_is_the_sum_of_its_accounts(s):
    _make(s, "HDFC", "assets.cash", balance=Decimal("100"))
    _make(s, "Purse", "assets.cash", balance=Decimal("20"))
    cash = next(a for a in s.accounts.list() if a.system_key == "assets.cash")
    assert cash.balance == Decimal("120.00")


def test_a_parent_cannot_be_changed_or_posted_to(s):
    cash = _parents(s)["assets.cash"]
    hdfc = _make(s, "HDFC", "assets.cash", balance=Decimal("100"))
    with pytest.raises(ValueError):
        s.accounts.update(cash.id, AccountUpdate(name="Money"))
    with pytest.raises(ValueError):
        s.accounts.update(cash.id, AccountUpdate(pinned=True))
    with pytest.raises(ValueError):
        s.accounts.close(cash.id)
    with pytest.raises(ValueError):
        s.accounts.delete(cash.id)
    with pytest.raises(ValueError):
        s.accounts.merge(cash.id, hdfc.id, dry_run=True)
    with pytest.raises(ValueError, match="holds your Cash accounts"):
        s.transactions.create(
            TransactionCreate(
                postings=[
                    PostingCreate(account_id=cash.id, side="debit", amount=Decimal("5")),
                    PostingCreate(account_id=hdfc.id, side="credit", amount=Decimal("5")),
                ]
            )
        )
    assert not s.accounts.ar.db.exec(select(Posting).where(Posting.account_id == cash.id)).all()


def test_names_are_unique_per_root_whatever_the_type(s):
    _make(s, "Paytm", "assets.cash")
    with pytest.raises(ValueError, match="Assets already has an account called 'Paytm'!"):
        _make(s, "paytm", "assets.cash")
    _make(s, "Paytm", "liabilities.cards")  # another root: fine
    _make(s, "HDFC", "assets.cash")
    sbi = _make(s, "SBI", "assets.cash")
    with pytest.raises(ValueError, match="Assets already has an account called 'HDFC'!"):
        s.accounts.update(sbi.id, AccountUpdate(name="hdfc"))


def test_an_account_holds_no_accounts(s):
    hdfc = _make(s, "HDFC", "assets.cash")
    sbi = s.accounts.create(AccountCreate.model_validate({"name": "SBI", "type": "assets.cash", "parent_id": hdfc.id}))
    assert sbi.parent_id == _parents(s)["assets.cash"].id, "an old client's parent_id is not read"


def test_create_without_a_type_is_refused(client):
    assert client.post("/api/accounts/", json={"name": "Loose"}).status_code == 422


def test_type_and_budget_come_from_the_column(s):
    made = {key: _make(s, f"A {key}", key) for key in TYPE_KEYS}
    ContactService(s.accounts).create(ContactCreate(name="Asha"))
    by_id = {a.id: a for a in s.accounts.ar.list()}
    assert {key: type_key(by_id[a.id]) for key, a in made.items()} == {key: key for key in TYPE_KEYS}
    assert {key: in_budget(by_id[a.id]) for key, a in made.items()} == {
        "assets.cash": True,
        "liabilities.cards": True,
        "assets.investment": False,
        "liabilities.loan": False,
    }, "the type decides the budget: Reserve and Loan are outside it"
    people = [by_id[i] for i in s.accounts.ar.contact_account_ids()]
    owed = [a for a in people if a.name == "Inside"]
    assert len(owed) == 2 and all(in_budget(a) and not type_key(a) for a in owed), (
        "a person's Inside accounts are inside the budget, though not of a type a person picks"
    )
    outside = [a for a in people if a.name == "Outside"]
    assert len(outside) == 2 and not any(in_budget(a) or type_key(a) for a in outside), (
        "their Outside accounts are outside it"
    )
    parents = _parents(s)
    holders = [by_id[a.parent_id] for a in owed if a.parent_id]
    assert {h.name for h in holders} == {"Asha"}
    assert {h.parent_id for h in holders} == {parents["assets.contacts"].id, parents["liabilities.contacts"].id}


def test_accounts_of_different_types_do_not_merge(s):
    amex = _make(s, "Amex", "liabilities.cards")
    hdfc = _make(s, "HDFC", "assets.cash")
    with pytest.raises(ValueError):
        s.accounts.merge(amex.id, hdfc.id, dry_run=True)
    sbi = _make(s, "SBI", "assets.cash")
    assert s.accounts.merge(sbi.id, hdfc.id, dry_run=True) is not None


def test_untyped_lists_what_needs_a_type(s):
    ContactService(s.accounts).create(ContactCreate(name="Asha"))
    loose = Account(name="Loose", parent_id=_roots(s)["Assets"], user_id=s.accounts.ar.uid)
    s.accounts.ar.db.add(loose)
    s.accounts.ar.db.commit()
    assert [a.name for a in s.accounts.untyped(s.accounts.ar.list())] == ["Loose"]


def test_a_wallet_counts_as_cash_and_a_card_as_owed(s):
    _make(s, "Paytm", "assets.cash", balance=Decimal("500"))
    _make(s, "Amex", "liabilities.cards", balance=Decimal("200"))
    assert s.budget.view().cash == Decimal("300.00")
    assert s.reports.summary().cash_on_hand == Decimal("300.00")
