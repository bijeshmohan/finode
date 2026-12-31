"""What the contacts services refuse, and that a save that fails half way leaves nothing behind."""

from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from finode.models.transaction import PostingSide
from finode.schemas.contact import (
    ContactNew,
    ForgiveCreate,
    OpeningBalanceCreate,
    OpeningBalanceUpdate,
    SettlementCreate,
    TransferCreate,
)
from finode.schemas.shared_expense import SharedExpenseCreate, SpentIn
from finode.schemas.shared_income import SharedIncomeCreate
from finode.services.contacts.contact_errors import (
    DuplicateRequestError,
    InvalidExpenseContributionError,
    InvalidSettlementAllocationError,
    InvalidSharedIncomeError,
    InvalidTransferPurposeError,
    ObligationNotFoundError,
    SharedExpenseNotFoundError,
    SharedIncomeNotFoundError,
)
from finode.services.contacts.contact_summary import ContactSummaryService
from finode.services.ledger.account import AccountInUseError
from finode.services.pages.contacts_view import reverse
from tests.books import category, post_account
from tests.svc import entries

DAY = date(2026, 10, 1)
GONE = UUID("00000000-0000-4000-8000-0000000000aa")


@pytest.fixture
def places(client, root_accounts) -> dict[str, UUID]:
    bank = post_account(client, {"name": "HDFC", "parent_id": root_accounts["Assets"], "balance": "10000"}).json()
    return {
        "bank": UUID(bank["id"]),
        "asha": UUID(client.post("/api/contacts/", json={"name": "Asha"}).json()["id"]),
        "ravi": UUID(client.post("/api/contacts/", json={"name": "Ravi"}).json()["id"]),
        "food": UUID(category(client, "Food")["id"]),
        "rent": UUID(category(client, "Rent", "income")["id"]),
    }


@pytest.fixture
def saving(session):
    return entries(session)


def money(places, amount="100", direction="sent", purpose="loan", **extra) -> TransferCreate:
    fields = {"direction": direction, "purpose": purpose, "amount": amount, "account_id": places["bank"], "date": DAY}
    return TransferCreate.model_validate(fields | extra)


def settle(places, amount="10", direction="received", **extra) -> SettlementCreate:
    fields = {"direction": direction, "amount": amount, "account_id": places["bank"], "date": DAY}
    return SettlementCreate.model_validate(fields | extra)


def shared_income(places, total="100", **extra) -> SharedIncomeCreate:
    fields = {
        "description": "Rent",
        "date": DAY,
        "total_amount": total,
        "category_id": places["rent"],
        "theirs": [{"contact_id": places["asha"], "amount": "40"}],
        "deposits": [{"account_id": places["bank"], "amount": total}],
    }
    return SharedIncomeCreate.model_validate(fields | extra)


def shared_bill(places, total="100", self_value=None, theirs=None, **extra) -> SharedExpenseCreate:
    fields = {
        "description": "Dinner",
        "date": DAY,
        "total_amount": total,
        "split_method": "exact" if self_value else "equal",
        "participants": [
            {"is_self": True, "value": self_value},
            {"contact_id": places["asha"], "value": theirs},
        ],
        "payments": [{"account_id": places["bank"], "amount": total}],
    }
    return SharedExpenseCreate.model_validate(fields | extra)


# ---- settling up -------------------------------------------------------------------------------------------------


def test_a_settlement_clears_only_what_it_can(saving, places):
    settlements = saving.transfers.settlements
    lent = saving.transfers.record(places["asha"], money(places))
    outside = saving.transfers.record(places["asha"], money(places, outside=True))
    theirs = saving.transfers.record(places["ravi"], money(places))
    for made, why in ((outside, "owed outside the budget"), (theirs, "another contact's")):
        asked = settle(
            places, allocation_method="manual", allocations=[{"obligation_id": made.obligation_id, "amount": "10"}]
        )
        with pytest.raises(InvalidSettlementAllocationError, match=why):
            settlements.preview(places["asha"], asked)
    inside = settle(
        places,
        outside=True,
        allocation_method="manual",
        allocations=[{"obligation_id": lent.obligation_id, "amount": "10"}],
    )
    with pytest.raises(InvalidSettlementAllocationError, match="owed inside the budget"):
        settlements.preview(places["asha"], inside)
    with pytest.raises(ObligationNotFoundError):
        settlements.preview(
            places["asha"],
            settle(places, allocation_method="manual", allocations=[{"obligation_id": GONE, "amount": "10"}]),
        )
    with pytest.raises(InvalidSettlementAllocationError, match="only a gift has a category"):
        settlements.record(
            places["asha"], settle(places, "150", excess_as="borrowing", excess_category_id=places["rent"])
        )
    shown = settlements.preview(places["asha"], settle(places, "150", excess_as="borrowing"))
    assert shown.excess == Decimal(50)
    with pytest.raises(InvalidSettlementAllocationError, match="can be a"):
        settlements.preview(places["asha"], settle(places, "150", excess_as="loan"))


def test_forgiving_twice_with_one_key_is_done_once(client, saving, places):
    saving.transfers.record(places["asha"], money(places))
    what = ForgiveCreate(direction="receivable", amount=Decimal(30), date=DAY)
    settlements = saving.transfers.settlements
    first = settlements.forgive(places["asha"], what, "a-key")
    assert settlements.forgive(places["asha"], what, "a-key") == first
    assert client.get(f"/api/contacts/{places['asha']}").json()["receivable"] == "70.00"


# ---- lending and borrowing ---------------------------------------------------------------------------------------


def test_only_loans_and_borrowings_are_moved_or_made_from_an_entry(saving, places):
    gift = money(places, purpose="gift")
    with pytest.raises(InvalidTransferPurposeError, match="is a loan or a borrowing here"):
        saving.transfers.move(places["asha"], gift)
    with pytest.raises(InvalidTransferPurposeError, match="can be made from an entry"):
        saving.transfers.convert(GONE, places["asha"], gift, [], None)
    given = saving.transfers.record(places["asha"], gift)
    with pytest.raises(InvalidTransferPurposeError, match="on the contact's page"):
        saving.transfers.detach(given.id)
    opened = saving.transfers.opening_balance(
        places["asha"], OpeningBalanceCreate(direction="receivable", amount=Decimal(10), date=DAY)
    )
    with pytest.raises(InvalidTransferPurposeError, match="on the contact's page"):
        saving.transfers.convert(opened.id, places["asha"], money(places), [], None)


def test_an_ordinary_entry_is_not_a_loan(client, saving, places):
    lines = [
        {"category_id": str(places["food"]), "side": "debit", "amount": "5"},
        {"account_id": str(places["bank"]), "side": "credit", "amount": "5"},
    ]
    entry = UUID(client.post("/api/transactions/", json={"postings": lines}).json()["id"])
    assert saving.transfers.detach(entry) is False
    assert saving.incomes.detach(entry) is False
    assert saving.expenses.detach(entry) is False


def test_naming_a_gift_leaves_the_rest_of_the_dealings(session, saving, places):
    lent = saving.transfers.record(places["asha"], money(places))
    saving.transfers.name_gift(lent.id, places["ravi"], "sent")
    assert saving.transfers.gift_of(lent.id) == places["ravi"]
    saving.transfers.name_gift(lent.id, None, "sent")
    assert saving.transfers.gift_of(lent.id) is None
    assert [r.purpose for r in saving.contacts.made_of(lent.id)] == ["loan"]
    session.commit()


# ---- bills and income shared -------------------------------------------------------------------------------------


def test_a_shared_bill_is_paid_in_real_amounts(saving, places):
    odd = shared_bill(places, "10.001")
    with pytest.raises(ValueError, match="decimal places"):
        saving.expenses.create(odd)
    with pytest.raises(InvalidExpenseContributionError, match="at most 2 decimal places"):
        saving.expenses._paid_lines(odd)
    saving.expenses._check_spent([SpentIn(category_id=None, amount=Decimal(1))])


def test_a_share_of_nothing_leaves_nothing_owed(client, saving, places):
    saving.expenses.create(shared_bill(places, self_value="100", theirs="0"))
    assert client.get(f"/api/contacts/{places['asha']}").json()["receivable"] == "0.00"


def test_one_key_is_for_one_request(saving, places):
    saving.expenses.create(shared_bill(places), "bill-key")
    with pytest.raises(DuplicateRequestError):
        saving.expenses.create(shared_bill(places, "200"), "bill-key")
    saving.incomes.create(shared_income(places), "income-key")
    with pytest.raises(DuplicateRequestError):
        saving.incomes.create(shared_income(places, "200"), "income-key")
    with pytest.raises(DuplicateRequestError):
        saving.expenses.create(shared_bill(places), "income-key")


def test_a_draft_is_removed_with_nothing_to_undo(session, saving, places):
    draft = saving.expenses._store(saving.expenses._plan(shared_bill(places)))
    session.commit()
    saving.expenses.cancel(draft.id)
    assert saving.expenses.er.list() == []


def test_shared_income_that_does_not_add_up_is_refused(client, saving, places):
    asha, bank = places["asha"], places["bank"]
    part = {"contact_id": asha, "amount": "20"}
    cases = {
        "at most 2 decimal places": {"total_amount": "100.001"},
        "a contact is listed twice": {"theirs": [part, part]},
        "an account is listed twice": {"deposits": [{"account_id": bank, "amount": "50"}] * 2},
    }
    for why, change in cases.items():
        with pytest.raises(InvalidSharedIncomeError, match=why):
            saving.incomes.create(shared_income(places, **change))
    assert client.post(f"/api/categories/{places['rent']}/close").status_code == 200
    with pytest.raises(InvalidSharedIncomeError, match="'Rent' is closed"):
        saving.incomes.create(shared_income(places))


def test_income_that_is_all_theirs_is_none_of_yours(client, saving, places):
    all_theirs = shared_income(places, theirs=[{"contact_id": places["asha"], "amount": "100"}])
    made = saving.incomes.create(all_theirs)
    lines = saving.transactions.read(made.transaction_id).postings
    assert len(lines) == 2 and all(p.category_id is None for p in lines)
    assert client.get(f"/api/contacts/{places['asha']}").json()["payable"] == "100.00"


# ---- what went away half way -------------------------------------------------------------------------------------


def test_an_entry_that_is_gone_is_said_to_be(monkeypatch, saving, places):
    transfers, settlements = saving.transfers, saving.transfers.settlements
    opened = transfers.opening_balance(
        places["asha"], OpeningBalanceCreate(direction="receivable", amount=Decimal(50), date=DAY)
    )
    paid = settlements.record(places["asha"], settle(places))
    summaries = ContactSummaryService(saving.contacts, transfers.transactions.tr, transfers.ob, saving.expenses.er)
    assert summaries.activity(places["asha"]).total == 2
    monkeypatch.setattr(transfers.transactions, "read", lambda transaction_id: None)
    monkeypatch.setattr(summaries.tr, "read_many", lambda ids: {})
    monkeypatch.setattr(transfers.transactions, "update", lambda *a, **k: None)
    assert summaries.activity(places["asha"]).items == []
    with pytest.raises(InvalidTransferPurposeError, match="transfer not found"):
        transfers.read(opened.id)
    with pytest.raises(ObligationNotFoundError):
        settlements.read(paid.id)
    with pytest.raises(InvalidTransferPurposeError, match="transfer not found"):
        transfers.update_opening(opened.id, OpeningBalanceUpdate(amount=Decimal(60)))
    with pytest.raises(SharedExpenseNotFoundError):
        saving.expenses.convert(opened.id, shared_bill(places), None, [], None)
    with pytest.raises(SharedIncomeNotFoundError):
        saving.incomes.convert(opened.id, shared_income(places), None, [], None)


def test_a_shared_bill_without_its_bill_is_not_undone(saving, places, monkeypatch):
    monkeypatch.setattr(saving.expenses, "of_entry", lambda transaction_id: None)
    with pytest.raises(ValueError, match="shared expense not found"):
        reverse("expense", GONE, saving.transfers.settlements, saving.incomes, saving.expenses, saving.transfers)


def test_a_contact_half_made_or_half_removed_is_put_back(session, saving, places, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("the database went away")

    with monkeypatch.context() as patch:
        patch.setattr(saving.contacts.accounts, "create_contact_accounts", broken)
        with pytest.raises(RuntimeError):
            saving.contacts.create(ContactNew(name="Meera"), uuid4())
    with monkeypatch.context() as patch:
        patch.setattr(saving.contacts.cr, "delete", broken)
        with pytest.raises(RuntimeError):
            saving.contacts.delete(places["ravi"])
    assert {c.name for c in saving.contacts.everyone()} == {"Asha", "Ravi"}


def test_a_contacts_own_accounts_are_looked_after(saving, places):
    accounts = saving.contacts.accounts
    with pytest.raises(ValueError, match="account not found"):
        accounts.rename_contact_account(GONE, "New")
    saving.transfers.record(places["asha"], money(places))
    held = saving.contacts.read(places["asha"]).receivable_account_id
    with pytest.raises(AccountInUseError):
        accounts.delete_contact_account(held)
    assert accounts.tr.postings_for_account(held)[0].side == PostingSide.DEBIT
