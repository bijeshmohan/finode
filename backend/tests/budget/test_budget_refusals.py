"""What the budget and the categories refuse, and what they do when something is out of the ordinary."""

from datetime import date, timedelta
from decimal import Decimal
from typing import cast
from uuid import UUID, uuid4

import pytest

from finode.clock import local_today
from finode.config import settings
from finode.schemas.category import CategoryUpdate
from finode.schemas.envelope import EnvelopeCreate, EnvelopePart
from finode.schemas.transaction import TransactionCreate
from finode.services.budget.coming_up import ComingUpService
from finode.services.ledger.categorise import CategoriseService
from finode.services.ledger.category import CategoryInUseError
from finode.services.ledger.envelope_split import EnvelopeError
from tests.books import category, new_envelope
from tests.svc import uncategorised


@pytest.fixture
def books(client):
    def account(name, key, **extra):
        return client.post("/api/accounts/", json={"name": name, "type": key, **extra}).json()["id"]

    return {
        "bank": account("HDFC", "assets.cash", balance="5000"),
        "fund": account("Fund", "assets.investment"),
        "loan": account("Car", "liabilities.loan"),
        "food": category(client, "Food")["id"],
        "salary": category(client, "Salary", "income")["id"],
        "treats": new_envelope(client, "Treats")["id"],
    }


def write(client, *lines, day=None, **extra):
    """An entry of (place, side, amount) lines, a place being an account or a category."""
    categories = {c["id"] for c in client.get("/api/categories/", params={"include_closed": True}).json()}
    postings = [
        {("category_id" if place in categories else "account_id"): place, "side": side, "amount": amount}
        for place, side, amount in lines
    ]
    made = client.post("/api/transactions/", json={"date": str(day or local_today()), "postings": postings, **extra})
    assert made.status_code == 201, made.text
    return made.json()["id"]


def test_envelopes_refuse_what_is_not_an_amount_or_a_place(client, svc, books, monkeypatch):
    treats = UUID(books["treats"])
    for amount, why in ((Decimal("-1"), "must be positive"), (Decimal("1.234"), "at most 2 decimal places")):
        with pytest.raises(EnvelopeError, match=why):
            svc.envelopes.fill_many({treats: amount})
    with pytest.raises(EnvelopeError, match="at least one envelope"):
        svc.envelopes.fill_many({treats: Decimal(0)})
    monkeypatch.setattr(settings, "max_categories", 1)
    with pytest.raises(EnvelopeError, match="envelopes"):
        svc.envelopes.create(EnvelopeCreate(name="Rent"))
    for day in (None, date(2999, 1, 1)):  # closed once, it stays as it was
        assert svc.envelopes.close(treats, day).closed
        assert svc.envelopes.er.envelope(treats).closed_on == local_today()
    with pytest.raises(EnvelopeError, match="'Treats' is closed"):
        svc.envelopes.fill_many({treats: Decimal(5)})


def test_a_merge_that_fails_leaves_both_envelopes(client, svc, books, monkeypatch):
    rent = UUID(new_envelope(client, "Rent")["id"])

    def broken(source, target):
        raise RuntimeError("the database went away")

    monkeypatch.setattr(svc.envelopes.er, "merge", broken)
    with pytest.raises(RuntimeError):
        svc.envelopes.merge(UUID(books["treats"]), rent)
    assert {e.name for e in svc.envelopes.er.envelopes()} == {"Treats", "Rent"}


@pytest.mark.parametrize(("amount", "why"), [("-1", "more than zero"), ("1.234", "at most 2 decimal places")])
def test_an_entrys_envelopes_take_only_real_amounts(client, svc, books, amount, why):
    entry = write(client, (books["food"], "debit", "10"), (books["bank"], "credit", "10"))
    part = EnvelopePart.model_construct(envelope_id=UUID(books["treats"]), amount=Decimal(amount))
    with pytest.raises(EnvelopeError, match=why):
        svc.envelopes.set_split(UUID(entry), [part])


def test_an_entry_twice_in_an_envelope_is_one_line_of_its_page(client, svc, books):
    parts = [{"envelope_id": books["treats"], "amount": "4"}, {"envelope_id": books["treats"], "amount": "3"}]
    write(client, (books["food"], "debit", "10"), (books["bank"], "credit", "10"), envelopes=parts)
    detail = svc.envelopes.detail(UUID(books["treats"]))
    assert [abs(line.amount) for line in detail.lines] == [Decimal(7)]


def test_what_is_ahead_outside_the_budget_does_not_come_up(client, svc, books):
    today = local_today()
    ahead = today + timedelta(days=1)
    write(client, (books["loan"], "credit", "10"), (books["fund"], "debit", "10"), day=ahead)
    seen = write(client, (books["food"], "debit", "10"), (books["bank"], "credit", "10"), day=ahead)
    view = ComingUpService(svc.accounts, svc.transactions).view(ahead)
    assert [str(i.transaction_id) for i in view.items] == [seen], view


def test_an_entry_that_mixes_in_and_out_is_split_on_edit(client, session, svc, books):
    entry = write(
        client,
        (books["food"], "debit", "10"),
        (books["bank"], "debit", "90"),
        (books["salary"], "credit", "100"),
    )
    service = CategoriseService(svc.categories)
    seen = service.split(UUID(entry))
    assert (seen.kind, seen.total, seen.editable) == ("expense", Decimal(10), False)
    with pytest.raises(ValueError, match="mixes money in and out"):
        service.set_split(UUID(entry), [])


def test_the_built_in_category_stays_as_it_is(client, session, svc, books):
    waiting = uncategorised(session, "expense")
    assert svc.categories.update(waiting.id, CategoryUpdate(name=waiting.name)).name == waiting.name
    for change in (CategoryUpdate(name="Other"), CategoryUpdate(tint="rose"), CategoryUpdate(icon="tag")):
        with pytest.raises(ValueError, match="the built-in Uncategorised"):
            svc.categories.update(waiting.id, change)
    with pytest.raises(CategoryInUseError):
        svc.categories.close(waiting.id)
    with pytest.raises(ValueError, match="merge a category into it instead"):
        svc.categories.merge(waiting.id, UUID(books["food"]))


def test_closing_a_category_twice_keeps_the_first_day(client, svc, books):
    food = UUID(books["food"])
    first = svc.categories.close(food, date(2026, 1, 1))
    assert svc.categories.close(food, date(2026, 5, 5)).closed_on == first.closed_on


def test_a_category_that_is_gone_after_a_change_is_never_passed_over(client, svc, books, monkeypatch):
    monkeypatch.setattr(svc.categories.cr, "read", lambda category_id: None)
    with pytest.raises(RuntimeError, match="should exist"):
        svc.categories._read(uuid4())


def test_a_categorys_page_names_each_other_account_once(client, svc, books):
    write(
        client,
        (books["food"], "debit", "10"),
        (books["bank"], "credit", "6"),
        (books["bank"], "credit", "4"),
    )
    assert [e.counter_accounts for e in svc.categories.register(UUID(books["food"]))] == [["HDFC"]]


def test_what_was_not_a_category_kind_or_a_period_is_refused(svc):
    with pytest.raises(ValueError, match="expense or income"):
        svc.reports.category_totals("transfer", date(2026, 1, 1), date(2026, 1, 31))
    with pytest.raises(ValueError, match="Income or Expenses"):
        svc.reports.breakdown("Assets")
    with pytest.raises(ValueError, match="must not be after"):
        svc.reports.breakdown("Expenses", date(2026, 2, 1), date(2026, 1, 1))


def test_a_batch_of_nothing_or_too_much_is_refused(svc):
    with pytest.raises(ValueError, match="at least one entry"):
        svc.transactions.record_batch([])
    with pytest.raises(ValueError, match="at most 50 entries"):
        svc.transactions.record_batch(cast(list[TransactionCreate], [None] * 51))
