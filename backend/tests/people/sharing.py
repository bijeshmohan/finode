"""Shared bills and shared income, saved straight through their services (services/expense_sharing.py,
services/income_sharing.py) for the user a test client is signed in as. The app saves them through `/api/entries`
(services/entry.py); these tests check the sharing rules themselves, so they call what the entry service calls. A
refusal comes back with the status a route gives it (routers/contact_utils.refused)."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from finode.routers.contact_utils import refused
from finode.schemas.shared_expense import SharedExpenseCreate
from finode.schemas.shared_income import SharedIncomeCreate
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


class Bills:
    """A person's shared bills and shared income."""

    def __init__(self, client):
        session, user = signed_in(client)
        saving = entries(session, user, origin="api")
        self.expenses, self.incomes = saving.expenses, saving.incomes

    # ---- bills ----

    def record(self, body: dict, key: str | None = None) -> Answer:
        return _run(201, lambda: self.expenses.create(SharedExpenseCreate.model_validate(body), key))

    def preview(self, body: dict) -> Answer:
        return _run(200, lambda: self.expenses.preview(SharedExpenseCreate.model_validate(body)))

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
