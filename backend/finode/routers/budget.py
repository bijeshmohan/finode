"""JSON API for the budget (`/api/budget`): a month seen through the envelopes (read only) and what is coming up.
Assigning, moving and copying a month's plan went with classic envelopes (2026-12-19): money is put into envelopes at
`/api/envelopes`."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException

from ..auth.identity import require_authenticated_user
from ..dependencies import Budget, ComingUp
from ..schemas.budget import BudgetRead
from ..schemas.coming_up import ComingUpRead
from ..services.budget import BudgetError

router = APIRouter(
    prefix="/budget",
    tags=["budget"],
    dependencies=[Depends(require_authenticated_user)],
)


@router.get("/", response_model=BudgetRead, status_code=200)
def get_budget(budget: Budget, month: date | None = None):
    """A month (this month by default) seen through the envelopes: what was put into each that month, spent from it
    and is in it at the month's end, and what is in no envelope (Ready to assign). Nothing resets on the 1st."""
    try:
        return budget.view(month)
    except BudgetError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None


@router.get("/coming-up", response_model=ComingUpRead, status_code=200)
def coming_up(service: ComingUp, through: date | None = None):
    """What is coming up after today, to the end of this month (or to `through`, at most a year ahead): entries dated
    ahead and what recurring rules will record, those that touch an account of the budget, soonest first."""
    try:
        return service.view(through)
    except BudgetError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
