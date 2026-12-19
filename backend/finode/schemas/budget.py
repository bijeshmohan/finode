"""A month read through the envelopes (services/budget.py), for Home."""

from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

# Figures the budget computes. No digit limits: a sum of valid amounts may be longer than one amount can be, and a
# limit here would turn a long total into an error on every page.
Money = Field()


class BudgetLine(BaseModel):
    envelope_id: UUID
    name: str
    # The envelope's icon (finode/category_icons.py), and the colour picked for it (null: the icon's own).
    icon: str
    tint: str | None = None
    # What was assigned in the month, what was spent (refunds subtract) and what is left,
    # counting everything assigned and spent in earlier months too.
    assigned: Decimal = Money
    activity: Decimal = Money
    available: Decimal = Money


class BudgetRead(BaseModel):
    """The month's envelopes all together (Home's Left to spend) and one line per envelope."""

    assigned: Decimal = Money
    # Spent from envelopes, and what left the budget in no envelope yet (`unfiled`, in no line).
    activity: Decimal = Money
    available: Decimal = Money
    unfiled: Decimal = Money
    lines: list[BudgetLine]
