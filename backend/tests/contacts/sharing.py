"""Shared bills and shared income, saved straight through their services (services/contacts/expense_sharing.py,
services/contacts/income_sharing.py) for the user a test client is signed in as. The app saves them through `/api/entries`
(services/entries/entry.py); these tests check the sharing rules themselves, so they call what the entry service calls. A
refusal comes back with the status a route gives it (routers/contact_utils.refused)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from finode.models.contact import Share, Split
from finode.models.transaction import PostingSide
from finode.routers.contact_utils import refused
from finode.schemas.shared_expense import SharedExpenseCreate
from finode.schemas.shared_income import SharedIncomeCreate
from finode.schemas.transaction import PostingCreate, TransactionCreate
from finode.services.contacts.contact import PAYABLE, RECEIVABLE
from tests.svc import entries, plain, signed_in


@dataclass
class Answer:
    """What a call gave back: the JSON and 200 (201 for something new, 204 for nothing), or a refusal's status and
    reason (422 for a request that does not parse, as the API would say)."""

    status_code: int
    body: Any = None

    def json(self) -> Any:
        return self.body

    @property
    def text(self) -> str:
        return str(self.body)

    @property
    def content(self) -> bytes:
        return b"" if self.body is None else self.text.encode()


def _run(ok: int, action, *args) -> Answer:
    try:
        made = action(*args)
    except ValidationError as e:
        return Answer(422, {"detail": e.errors(include_url=False, include_context=False)})
    except ValueError as e:
        refusal = refused(e)
        return Answer(refusal.status_code, {"detail": refusal.detail})
    return Answer(ok, plain(made) if made is not None else None)


def bill(body: dict) -> SharedExpenseCreate:
    """A bill as the tests write it: `category_id` puts the whole of the owner's share on one category."""
    body = dict(body)
    category = body.pop("category_id", None)
    if category:
        body["spent"] = [{"category_id": category, "amount": "1"}]
    return SharedExpenseCreate.model_validate(body)


class Bills:
    """A contact's shared bills and shared income."""

    def __init__(self, client):
        session, user = signed_in(client)
        saving = entries(session, user, origin="api")
        self.expenses, self.incomes = saving.expenses, saving.incomes

    # ---- bills ----

    def record(self, body: dict, key: str | None = None) -> Answer:
        return _run(201, lambda: self.expenses.create(bill(body), key))

    def preview(self, body: dict) -> Answer:
        return _run(200, lambda: self.expenses.preview(bill(body)))

    def old_bill(
        self, *, contact_id: str, total: str, paid: str, category_id: str, account_id: str | None = None
    ) -> dict:
        """A bill halved with a contact who paid `paid` of it (the owner the rest, from `account_id`), as finode recorded
        one before 2026-12-22. Nothing makes these now; books still have them."""
        contacts, db, uid = self.expenses.contacts, self.expenses.db, self.expenses.er.uid
        contact, half = UUID(contact_id), Decimal(total) / 2
        owed = Decimal(paid) - half  # above zero: the owner owes them
        mine = Decimal(total) - Decimal(paid)
        accounts, root = contacts.account_ids(contact), contacts.accounts.ar.root_ids()["Expenses"]
        debit, credit = PostingSide.DEBIT, PostingSide.CREDIT
        lines = [PostingCreate(account_id=root, category_id=UUID(category_id), side=debit, amount=half)]
        if mine and account_id:
            lines.append(PostingCreate(account_id=UUID(account_id), side=credit, amount=mine))
        if owed:
            place, side = (accounts[PAYABLE], credit) if owed > 0 else (accounts[RECEIVABLE], debit)
            lines.append(PostingCreate(account_id=place, side=side, amount=abs(owed)))
        entry = self.expenses.transactions.create(
            TransactionCreate(date=date(2026, 10, 5), payee="Dinner", postings=lines), commit=False
        )
        split = Split(
            user_id=uid,
            transaction_id=entry.id,
            description="Dinner",
            date=entry.date,
            total_amount=Decimal(total),
            split_method="equal",
            status="confirmed",
        )
        db.add(split)
        db.flush()
        for who in (None, contact):
            db.add(Share(user_id=uid, split_id=split.id, contact_id=who, is_self=who is None, share_amount=half))
        self.expenses.ob.add_party(contact, entry.id, "expense", "received" if owed > 0 else "sent")
        if owed:
            direction = "payable" if owed > 0 else "receivable"
            self.expenses.ob.add_obligation(contact, entry.id, "shared_expense", direction, abs(owed))
        self.expenses.netting.even_out([contact])
        db.commit()
        return self.of_entry(entry.id) or {}

    def of_entry(self, transaction_id: str | UUID) -> dict | None:
        found = self.expenses.of_entry(UUID(str(transaction_id)))
        return plain(found) if found is not None else None

    def cancel(self, expense_id: str | UUID) -> Answer:
        return _run(204, self.expenses.cancel, UUID(str(expense_id)))

    def all(self) -> list[dict]:
        """Every bill, newest first."""
        return [plain(self.expenses.of_entry(e.transaction_id)) for e in self.expenses.er.list() if e.transaction_id]

    # ---- shared income ----

    def record_income(self, body: dict, key: str | None = None) -> Answer:
        return _run(201, lambda: self.incomes.create(SharedIncomeCreate.model_validate(body), key))

    def preview_income(self, body: dict) -> Answer:
        return _run(200, lambda: self.incomes.preview(SharedIncomeCreate.model_validate(body)))

    def income(self, transaction_id: str | UUID) -> Answer:
        return _run(200, self.incomes.read, UUID(str(transaction_id)))

    def replace_income(self, transaction_id: str | UUID, body: dict) -> Answer:
        return _run(
            200,
            lambda: self.incomes.convert(
                UUID(str(transaction_id)), SharedIncomeCreate.model_validate(body), None, [], None
            ),
        )

    def cancel_income(self, transaction_id: str | UUID) -> Answer:
        return _run(204, self.incomes.cancel, UUID(str(transaction_id)))


def sharing(client) -> Bills:
    return Bills(client)
