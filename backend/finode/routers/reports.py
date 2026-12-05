"""JSON API for the reports (`/api/reports`): the trial balance, net worth, the summary and the breakdown."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from ..auth.identity import require_authenticated_user
from ..dependencies import Reports
from ..schemas.report import BreakdownRead, NetWorthRead, SummaryRead, TrialBalanceRead

router = APIRouter(
    prefix="/reports",
    tags=["reports"],
    dependencies=[Depends(require_authenticated_user)],
)


@router.get("/trial-balance", response_model=TrialBalanceRead, status_code=200)
def get_trial_balance(reports: Reports, as_of: date | None = None):
    """Every account's debits and credits, plus a check that the books are sound."""
    return reports.trial_balance(as_of)


@router.get("/net-worth", response_model=NetWorthRead)
def get_net_worth(reports: Reports, as_of: date | None = None):
    """Net worth on a day (today by default): everything owned less everything owed, inside the budget or not, at what
    was paid (no market value). `lines` is the sum behind it: Cash, Investment and what people owe you, then Credit,
    Loan and what you owe people (`owed`, taken off)."""
    return reports.net_worth(as_of)


@router.get("/summary", response_model=SummaryRead)
def get_summary(reports: Reports, date_from: date | None = None, date_to: date | None = None):
    """Cash on hand now, plus income and expenses for a period (the current month so far by default)."""
    try:
        return reports.summary(date_from, date_to)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None


@router.get("/breakdown", response_model=BreakdownRead)
def get_breakdown(
    reports: Reports,
    kind: Literal["expenses", "income"] = "expenses",
    date_from: date | None = None,
    date_to: date | None = None,
):
    """Where the money went (or came from) in a period by category: what it was for, as the Budget counts it (paying
    into a loan is spending in its category)."""
    try:
        return reports.breakdown("Expenses" if kind == "expenses" else "Income", date_from, date_to)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
