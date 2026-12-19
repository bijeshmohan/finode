"""Random sequences of ledger operations, checked after every step against an independent recount.

The services may refuse an operation (a closed account, a locked period, a group that cannot be posted to): that is
fine. What may never happen is an error other than a refusal, an unbalanced book, or a balance that differs from the
one worked out here straight from the stored postings.
"""

import itertools
import json
import random
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from sqlmodel import select

from finode.auth.identity import CurrentUser, require_authenticated_user
from finode.clock import local_today
from finode.main import app
from finode.models.account import Account
from finode.models.transaction import Posting, PostingSide, Transaction
from finode.schemas import AccountCreate, AccountUpdate
from finode.schemas.category import CategoryCreate
from finode.schemas.envelope import EnvelopeCreate, EnvelopeMoveCreate, EnvelopePart
from finode.schemas.transaction import PostingCreate, TransactionCreate, TransactionUpdate
from tests.conftest import TEST_USER_ID
from tests.svc import balanced, services

NORMAL_DEBIT = {"Assets", "Expenses"}
OTHER = UUID("00000000-0000-4000-8000-0000000000cc")


def money(rng: random.Random) -> Decimal:
    return Decimal(rng.randint(1, 500000)) / 100


def split(rng: random.Random, total: Decimal, parts: int) -> list[Decimal]:
    cuts = (
        sorted(rng.sample(range(1, int(total * 100)), parts - 1))
        if parts > 1 and total > Decimal("0.02") * parts
        else []
    )
    edges = [0, *cuts, int(total * 100)]
    return [Decimal(b - a) / 100 for a, b in itertools.pairwise(edges)]


def recount(session) -> dict[UUID, Decimal]:
    """Every account's balance up to today, from the stored postings only."""
    accounts = {a.id: a for a in session.exec(select(Account).where(Account.user_id == TEST_USER_ID)).all()}
    dates = {t.id: t.date for t in session.exec(select(Transaction).where(Transaction.user_id == TEST_USER_ID)).all()}

    def root(account: Account) -> str:
        while account.parent_id is not None:
            account = accounts[account.parent_id]
        return account.name

    own: dict[UUID, Decimal] = {account_id: Decimal(0) for account_id in accounts}
    for p in session.exec(select(Posting).where(Posting.user_id == TEST_USER_ID)).all():
        if dates[p.transaction_id] > local_today():
            continue
        debit_side = root(accounts[p.account_id]) in NORMAL_DEBIT
        own[p.account_id] += p.amount if (p.side == PostingSide.DEBIT) == debit_side else -p.amount
    total = dict(own)
    for account_id, account in accounts.items():
        parent = account.parent_id
        while parent is not None:
            total[parent] += own[account_id]
            parent = accounts[parent].parent_id
    return total


def check(session, s, step: str) -> None:
    trial = s.reports.trial_balance()
    assert trial.balanced and not trial.problems, (step, trial.problems)
    expected = recount(session)
    for account in s.accounts.list():
        assert account.balance == expected[account.id], (step, account.name, account.balance, expected[account.id])
    raw = session.exec(select(Posting).where(Posting.user_id == TEST_USER_ID)).all()
    assert sum(p.amount for p in raw if p.side == PostingSide.DEBIT) == sum(
        p.amount for p in raw if p.side == PostingSide.CREDIT
    )
    assert all(p.amount > 0 for p in raw)


def run(session, seed: int, steps: int) -> list[str]:
    rng = random.Random(seed)
    s = services(session)
    s.accounts.list()
    roots = {a.name: a.id for a in s.accounts.list() if a.parent_id is None}
    log: list[str] = []
    made = 0

    def accounts():
        return [a for a in s.accounts.list() if a.parent_id is not None]

    def pick_postings():
        pool = accounts()
        if len(pool) < 2:
            return None
        chosen = rng.sample(pool, rng.randint(2, min(4, len(pool))))
        debit_n = rng.randint(1, len(chosen) - 1)
        total = money(rng)
        debits, credits = split(rng, total, debit_n), split(rng, total, len(chosen) - debit_n)
        rows = [
            PostingCreate(account_id=a.id, side=PostingSide.DEBIT, amount=x)
            for a, x in zip(chosen[:debit_n], debits, strict=False)
        ]
        rows += [
            PostingCreate(account_id=a.id, side=PostingSide.CREDIT, amount=x)
            for a, x in zip(chosen[debit_n:], credits, strict=False)
        ]
        return rows

    def when():
        return local_today() + timedelta(days=rng.randint(-60, 25))

    for step in range(steps):
        op = rng.choice(
            ["account"] * 3
            + ["tx"] * 8
            + ["edit"] * 3
            + ["delete"] * 2
            + ["balance"] * 2
            + ["rename", "move", "close", "reopen", "drop"]
        )
        label = f"seed {seed} step {step} {op}"
        s = services(session)
        try:
            if op == "account":
                made += 1
                kind = rng.choice(["assets.cash", "assets.cash", "liabilities.cards", "assets.cash"])
                s.accounts.create(
                    AccountCreate(name=f"A{made}", type=kind, balance=rng.choice([Decimal(0), money(rng)]))
                )
            elif op == "tx":
                rows = pick_postings()
                if rows:
                    s.transactions.create(TransactionCreate(date=when(), payee=f"p{step}", postings=rows))
            elif op in ("edit", "delete"):
                found = s.transactions.list(limit=50)
                if found:
                    t = rng.choice(found)
                    if op == "delete":
                        s.transactions.delete(t.id)
                    else:
                        rows = pick_postings()
                        s.transactions.update(t.id, TransactionUpdate(date=when(), payee=f"e{step}", postings=rows))
            elif op == "balance":
                pool = [a for a in accounts() if a.parent_id in roots.values() or True]
                if pool:
                    s.accounts.update(rng.choice(pool).id, AccountUpdate(balance=money(rng) * rng.choice([1, -1])))
            elif op == "rename":
                pool = accounts()
                if pool:
                    s.accounts.update(rng.choice(pool).id, AccountUpdate(name=f"R{step}"))
            elif op == "move":  # an account keeps its type: merging is the one way two become one
                pool = accounts()
                if len(pool) > 1:
                    a, b = rng.sample(pool, 2)
                    s.accounts.merge(a.id, b.id)
            elif op in ("close", "reopen"):
                pool = accounts()
                if pool:
                    getattr(s.accounts, op)(rng.choice(pool).id)
            elif op == "drop":
                pool = accounts()
                if pool:
                    s.accounts.delete(rng.choice(pool).id)
            log.append(f"{label}: ok")
        except ValueError as refusal:
            session.rollback()
            log.append(f"{label}: refused ({str(refusal)[:50]})")
        check(session, services(session), label)
    return log


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5, 6])
def test_random_operations_keep_the_books_exact(session, seed):
    log = run(session, seed, steps=120)
    assert sum(1 for line in log if line.endswith("ok")) > 40, "the run should mostly do things, not be refused"


def test_a_random_ledger_survives_a_backup_and_restore(session, client):
    run(session, 11, steps=150)
    doc = client.get("/api/backup").json()

    def balances():
        return {
            a["name"] + "|" + str(a["parent_id"] is None): a["balance"] for a in client.get("/api/accounts/").json()
        }

    before = sorted(a["balance"] for a in client.get("/api/accounts/").json() if a["parent_id"] is None)
    app.dependency_overrides[require_authenticated_user] = lambda: CurrentUser(
        id=OTHER, email="o@example.com", claims={}
    )
    try:
        done = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        assert done.status_code == 200, done.text
        after = sorted(a["balance"] for a in client.get("/api/accounts/").json() if a["parent_id"] is None)
        assert balanced(client)
        assert before == after
    finally:
        app.dependency_overrides[require_authenticated_user] = lambda: CurrentUser(
            id=TEST_USER_ID, email="test@example.com", claims={}
        )


# ---- the budget -----------------------------------------------------------------------------------------------


def month_of(day):
    return day.replace(day=1)


def months_from_now(count: int) -> date:
    """The first of the month `count` months from this one. Counted in months: 31-day steps skip a month near a
    month's ends (31 days before 1 December is 31 October), so the run would differ from day to day."""
    today = local_today()
    year, index = divmod(today.month - 1 + count, 12)
    return date(today.year + year, index + 1, 1)


def budget_checks(session, s, label: str) -> None:
    from finode.services.budget import month_end

    for offset in (-2, -1, 0, 1, 2):
        month = months_from_now(offset)
        through = min(month_end(month), local_today()) if offset == 0 else month_end(month)
        both = s.envelopes.view(through)
        assert both.in_envelopes == sum((e.balance for e in both.envelopes), Decimal(0)), (label, month)
        assert both.unallocated == both.cash - both.in_envelopes, (
            label,
            month,
            "Unallocated must be what is in the accounts minus what is in the envelopes",
        )
        assert both.to_file_total >= 0, (label, month, "what waits to be filed is never below nothing")
        assert s.budget.view(month).available == both.in_envelopes, (
            label,
            month,
            "the month's figures are the envelopes'",
        )


def run_budget(session, seed: int, steps: int) -> int:
    rng = random.Random(seed)
    s = services(session)
    bank = s.accounts.create(AccountCreate(name="Bank", type="assets.cash", balance=Decimal(5000)))
    card = s.accounts.create(AccountCreate(name="Card", type="liabilities.cards"))
    salary = s.categories.create(CategoryCreate(name="Salary", kind="earning", icon="tag"))
    cats = [
        s.categories.create(CategoryCreate(name=n, kind="spending", icon="tag"))
        for n in ("Groceries", "Dining", "Power")
    ]
    envs = [s.envelopes.create(EnvelopeCreate(name=n, icon="tag")) for n in ("Rent", "Food", "Fun", "Bills")]
    done = 0
    for step in range(steps):
        s = services(session)
        month = months_from_now(rng.randint(-2, 2))
        op = rng.choice(["assign"] * 4 + ["move"] * 3 + ["spend"] * 4 + ["card"] * 2 + ["income"])
        label = f"budget seed {seed} step {step} {op}"
        try:
            if op == "assign":
                env = rng.choice(envs)
                amount = money(rng)
                if rng.random() < 0.75:
                    s.envelopes.move(EnvelopeMoveCreate(date=month, to_envelope_id=env.id, amount=amount))
                else:
                    held = {e.name: e.balance for e in s.envelopes.view(max(month, local_today())).envelopes}[env.name]
                    s.envelopes.move(EnvelopeMoveCreate(date=month, from_envelope_id=env.id, amount=amount))
                    assert held >= amount, (label, "taking money back never leaves an envelope short unless asked")
            elif op == "move":
                a, b = rng.sample(envs, 2)
                before = s.envelopes.view(max(month, local_today())).unallocated
                s.envelopes.move(
                    EnvelopeMoveCreate(
                        date=month, from_envelope_id=a.id, to_envelope_id=b.id, amount=money(rng) / 10, allow_short=True
                    )
                )
                assert s.envelopes.view(max(month, local_today())).unallocated == before, (
                    label,
                    "moving money never changes Unallocated",
                )
            elif op in ("spend", "card"):
                source = bank if op == "spend" else card
                day = month + timedelta(days=rng.randint(0, 27))
                amount = (money(rng) / 5).quantize(Decimal("0.01"))
                # Split by amount across up to two envelopes, the rest (sometimes all of it) waiting to be filed.
                first = (amount * Decimal(rng.randint(0, 10)) / 10).quantize(Decimal("0.01"))
                second = ((amount - first) * Decimal(rng.randint(0, 10)) / 10).quantize(Decimal("0.01"))
                a, b = rng.sample(envs, 2)
                parts = [EnvelopePart(envelope_id=e.id, amount=v) for e, v in ((a, first), (b, second)) if v > 0]
                s.transactions.create(
                    TransactionCreate(
                        date=day,
                        postings=[
                            PostingCreate(category_id=rng.choice(cats).id, side=PostingSide.DEBIT, amount=amount),
                            PostingCreate(account_id=source.id, side=PostingSide.CREDIT, amount=amount),
                        ],
                        envelopes=parts,
                    )
                )
            elif op == "income":
                amount = money(rng)
                s.transactions.create(
                    TransactionCreate(
                        date=month + timedelta(days=rng.randint(0, 27)),
                        postings=[
                            PostingCreate(account_id=bank.id, side=PostingSide.DEBIT, amount=amount),
                            PostingCreate(category_id=salary.id, side=PostingSide.CREDIT, amount=amount),
                        ],
                    )
                )
            done += 1
        except ValueError:
            session.rollback()
        budget_checks(session, services(session), label)
    return done


@pytest.mark.parametrize("seed", [21, 22, 23, 24])
def test_the_budget_adds_up_whatever_is_assigned_moved_or_spent(session, seed):
    assert run_budget(session, seed, steps=70) > 25
