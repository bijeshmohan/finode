"""The view endpoints (/api/views): what one screen of the React app shows, in one call, built from the server's
own rows (services/pages/transaction_rows.py)."""

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from finode.clock import local_today
from finode.schemas.account import CardBill
from finode.services.budget.coming_up import ComingUpService
from finode.services.pages.home import _soon, greeting
from finode.services.pages.month_bars import month_bars
from finode.services.pages.transaction_rows import AccountIndex, to_row
from tests.api.test_api_parity import books  # noqa: F401  (the fixture)
from tests.books import fill, leg, new_envelope, post_account, split
from tests.guards.test_isolation import B_USER, signed_in_as
from tests.svc import services

TODAY = local_today()
MONTH = TODAY.strftime("%Y-%m")


def spend(client, books, amount="10", on=TODAY, payee="Shop", to="food", **extra):
    response = client.post(
        "/api/transactions/",
        json={
            "date": on.isoformat(),
            "payee": payee,
            "postings": [leg(books[to], "debit", amount), leg(books["bank"], "credit", amount)],
            **extra,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def view(client, **params):
    response = client.get("/api/views/transactions", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_a_month_with_nothing_in_it_says_where_there_is_something(client, books):
    before = {"nearest": view(client, month="2020-05")["nearest"]}
    assert before == {"nearest": None} or before["nearest"] > "2020-05-31", "only what the books began with"
    spend(client, books, on=date(2020, 3, 9))
    spend(client, books, on=date(2020, 3, 21))
    spend(client, books, on=date(2020, 7, 2))
    assert view(client, month="2020-05")["nearest"] == "2020-03-21", "the latest before it"
    assert view(client, month="2020-01")["nearest"] == "2020-03-09", "else the first after it"
    assert view(client, month="2020-03")["nearest"] is None, "nothing to say for a month that has entries"
    assert view(client, month="2020-05", merchant="Shop")["nearest"] is None, "nor for a filter"
    assert view(client, month="2020-05", kind="income")["nearest"] is None
    with signed_in_as(B_USER):
        assert view(client, month="2020-05")["nearest"] is None


def test_a_tags_quiet_month_says_where_the_tag_was_last_used(client, books):
    spend(client, books, on=date(2020, 3, 9), tags=["goa-trip"])
    spend(client, books, on=date(2020, 4, 2))
    assert view(client, month="2020-05", tag="goa-trip")["nearest"] == "2020-03-09", "the tag's own, not any entry"
    assert view(client, month="2020-01", tag="#Goa-Trip")["nearest"] == "2020-03-09"
    assert view(client, month="2020-03", tag="goa-trip")["nearest"] is None, "it has one that month"
    assert view(client, month="2020-05", tag="never-used")["nearest"] is None
    assert view(client, month="2020-05", tag="goa-trip", merchant="Shop")["nearest"] is None, "nor with another filter"
    assert view(client, month="2020-05", tag="goa-trip", q="shop")["nearest"] is None


def test_a_month_whose_only_entries_are_dated_ahead_is_not_told_of_them(client, books):
    spend(client, books, on=TODAY + timedelta(days=40))
    nearest = view(client, month="2020-05")["nearest"]
    assert nearest is None or nearest <= TODAY.isoformat()


def payees_of(answer):
    return [r["title"] for r in answer["rows"]]


def a_day_across_the_page_end(client, books) -> set[str]:
    """January 2026, newest first: the 31st down to the 9th one entry each (23 rows), the 8th six entries (rows 24 to
    29, across a page of 25), the 7th down to the 1st one each. 36 entries."""
    from datetime import date

    made = set()
    days = (
        [date(2026, 1, d) for d in range(31, 8, -1)]
        + [date(2026, 1, 8)] * 6
        + [date(2026, 1, d) for d in range(7, 0, -1)]
    )
    for i, day in enumerate(days):
        made.add(spend(client, books, payee=f"P{i:02d}", on=day)["id"])
    return made


def test_a_page_of_the_month_and_the_next_one_meet_without_a_gap(client, books):
    made = a_day_across_the_page_end(client, books)
    first = view(client, month="2026-01")
    assert len(first["rows"]) == 29 and first["total"] == 36, "the 8th is finished on the first page"
    assert {r["date"] for r in first["rows"][23:]} == {"2026-01-08"}
    rest = view(client, month="2026-01", offset=len(first["rows"]))
    assert len(rest["rows"]) == 7 and rest["rows"][0]["date"] == "2026-01-07"
    ids = [r["id"] for r in first["rows"] + rest["rows"]]
    assert len(ids) == len(set(ids)), "no entry twice"
    assert set(ids) == made, "no entry dropped at the seam"


def test_rows_say_what_the_list_says(client, session, books):
    made = spend(client, books, amount="597", payee="Swiggy", comment="dinner")
    row = next(r for r in view(client, month=MONTH)["rows"] if r["id"] == made["id"])
    svc = services(session)
    index = AccountIndex.build(svc.accounts.list(), svc.categories.list(include_closed=True))
    expected = to_row(svc.transactions.read(UUID(made["id"])), index)
    assert (row["title"], [(p["joint"], p["text"], p["icon"]) for p in row["line"]], row["kind"], row["amount"]) == (
        expected.title,
        [(p.joint, p.text, p.icon) for p in expected.line],
        expected.kind,
        "597.00",
    )
    assert row["is_system"] is False


def test_upcoming_is_apart_from_the_list(client, books):
    if TODAY.day == 28 and (TODAY + timedelta(days=1)).month != TODAY.month:  # pragma: no cover
        return
    ahead = spend(client, books, payee="Rent soon", on=TODAY + timedelta(days=1))
    now = view(client, month=MONTH)
    if (TODAY + timedelta(days=1)).month == TODAY.month:
        assert [u["title"] for u in now["upcoming"]] == ["Rent soon"]
        assert now["upcoming_total"] == "10.00"
    assert ahead["id"] not in [r["id"] for r in now["rows"]]
    last_month = (TODAY.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    assert view(client, month=last_month)["upcoming"] == []


def test_the_month_never_runs_ahead(client, books):
    answer = view(client, month="2999-01")
    assert answer["month"] == MONTH and answer["is_current"] is True


def test_a_filter_sums_what_matches(client, books):
    spend(client, books, amount="30")
    spend(client, books, amount="20", payee="Other")
    spend(client, books, amount="900", to="rent")
    answer = view(client, month=MONTH, category=books["food"]["id"])
    assert answer["summary"] == {"count": 2, "total": "50.00", "word": "spent"}
    assert [(a["key"], a["name"]) for a in answer["applied"]] == [("category", "Food")]
    assert view(client, month=MONTH)["summary"] is None, "no filter, no summary"


def test_filters_that_are_not_yours_find_nothing(client, books):
    with signed_in_as(B_USER):
        roots = {a["name"]: a["id"] for a in client.get("/api/accounts/").json() if a["parent_id"] is None}
        theirs = post_account(client, {"name": "Hidden Vault", "parent_id": roots["Assets"]}).json()
    spend(client, books)
    answer = client.get("/api/views/transactions", params={"month": MONTH, "account": theirs["id"]})
    assert answer.status_code == 200, answer.text
    assert "Hidden Vault" not in answer.text and answer.json()["rows"] == []
    broken = view(client, month=MONTH, account="nope")
    assert broken["error"].startswith("Invalid filter") and broken["rows"] == []


def test_the_filter_choices(client, books):
    spend(client, books, payee="Swiggy")
    choices = client.get("/api/views/transaction-filters").json()
    names = [a["name"] for a in choices["accounts"]]
    assert "Bank" in names and "Expenses" not in names and "Income" not in names
    assert "Food" in [c["name"] for c in choices["categories"]]
    assert "Swiggy" in choices["merchants"]


def test_details_of_a_split_and_a_related_entry(client, books):
    split = client.post(
        "/api/transactions/",
        json={
            "payee": "DMart",
            "postings": [
                leg(books["food"], "debit", "70"),
                leg(books["rent"], "debit", "30"),
                leg(books["bank"], "credit", "100"),
            ],
        },
    ).json()
    refund = spend(client, books, amount="5", payee="DMart refund", related_id=split["id"])
    details = client.get(f"/api/views/transactions/{split['id']}").json()
    assert (details["from_label"], details["to_label"]) == ("Paid from", "Spent on")
    assert [(line["name"], line["amount"]) for line in details["to_lines"]] == [("Food", "70.00"), ("Rent", "30.00")]
    assert [r["id"] for r in details["related"]] == [refund["id"]]
    assert client.get(f"/api/views/transactions/{refund['id']}").json()["related_to"]["id"] == split["id"]


def test_details_of_someone_elses_entry_are_not_found(client, books):
    made = spend(client, books)
    assert client.get(f"/api/views/transactions/{made['id']}").status_code == 200
    with signed_in_as(B_USER):
        assert client.get(f"/api/views/transactions/{made['id']}").status_code == 404
    assert client.get("/api/views/transactions/00000000-0000-4000-8000-0000000000aa").status_code == 404


# ---- Home ----------------------------------------------------------------------------------------------------------


def home(client, **params):
    response = client.get("/api/views/home", params=params)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize(
    ("hour", "name", "said"),
    [
        (5, "Bijesh", "Good morning, Bijesh"),
        (11, None, "Good morning"),
        (12, "Bijesh", "Good afternoon, Bijesh"),
        (16, "  ", "Good afternoon"),
        (17, "Bijesh", "Good evening, Bijesh"),
        (2, "Bijesh", "Good evening, Bijesh"),
    ],
)
def test_the_greeting_follows_the_time_of_day_and_the_first_name(hour, name, said):
    assert greeting(hour, name) == said


def test_home_greets_by_the_first_name_from_settings(client, root_accounts):
    assert home(client)["greeting"].startswith("Good ")
    assert client.patch("/api/profile/", json={"first_name": "Bijesh"}).status_code == 200
    assert home(client)["greeting"].endswith(", Bijesh")


def test_home_with_nothing_recorded(client, root_accounts):
    seen = home(client)
    assert seen["has_recorded"] is False
    assert [(s["key"], s["done"]) for s in seen["steps"]] == [("account", False), ("spend", False), ("budget", False)]
    assert (
        seen["steps"][1]["title"] == "Record your first spend" and seen["steps"][1]["hint"] == "Takes about ten seconds"
    )
    assert (seen["steps_done"], seen["steps_total"]) == (0, 3)


def test_home_glance_when_overspent(client, books):
    food = new_envelope(client, "Food")
    fill(client, food["id"], "100", f"{MONTH}-01")
    spend(client, books, amount="150.5", envelopes=split((food, "150.5")))
    glance = home(client)["glance"]
    assert glance["has_budget"] is True
    # Left in envelopes counts only what is in them: Food is 50.50 short, so nothing is left (it shows under Watch).
    assert (glance["left"], glance["spent"], glance["assigned"], glance["percent"]) == (
        "0.00",
        "150.50",
        "100.00",
        100,
    )
    assert glance["pace"] is not None


def test_home_knows_when_something_was_recorded(client, books):
    spend(client, books, payee="Lunch")
    seen = home(client)
    assert seen["has_recorded"] is True and "rows" not in seen, "the entries are the list's"


def test_home_past_month_has_no_pace(client, books):
    last_month = (TODAY.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    seen = home(client, month=last_month)
    assert seen["month"] == last_month and seen["is_current"] is False and seen["glance"]["pace"] is None


def test_a_day_with_more_than_one_spend_says_what_it_came_to(client, books):
    spend(client, books, amount="30")
    spend(client, books, amount="20.5", payee="Other")
    yesterday = TODAY - timedelta(days=1)
    if yesterday.month == TODAY.month:
        spend(client, books, amount="99", on=yesterday)
    days = {d["date"]: d["spent"] for d in view(client, month=MONTH)["days"]}
    assert days.get(TODAY.isoformat()) == "50.50"
    assert yesterday.isoformat() not in days, "one entry would just repeat its row"


# ---- the Add screen's form ------------------------------------------------------------------------------------------


def form_view(client, **params):
    response = client.get("/api/views/entry-form", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_a_blank_form(client, books):
    seen = form_view(client)
    assert (seen["editing"], seen["kind"], seen["date"], seen["mode"]) == (
        False,
        "expense",
        TODAY.isoformat(),
        "simple",
    )
    assert [r["choice"] for r in seen["from_rows"]] == [None] and [r["choice"] for r in seen["to_rows"]] == [None]
    titles = [g["title"] for g in seen["groups"]]
    assert "Cash" in titles and "Expenses" in titles and "Income" in titles, "accounts by their type"
    bank = next(o for g in seen["groups"] for o in g["options"] if o["id"] == books["bank"]["id"])
    assert bank["balance"] == "5000.00" and bank["budget"] is True


def test_a_form_from_an_account_and_from_categories(client, books):
    assert form_view(client, account=books["bank"]["id"])["from_rows"][0]["choice"] == books["bank"]["id"]
    assert form_view(client, category=books["food"]["id"])["to_rows"][0]["choice"] == books["food"]["id"]
    earning = form_view(client, category=books["salary"]["id"])
    assert earning["kind"] == "income" and earning["from_rows"][0]["choice"] == books["salary"]["id"]


def test_a_form_from_a_closed_category_is_blank(client, books):
    for name in ("food", "salary"):
        assert client.post(f"/api/categories/{books[name]['id']}/close").status_code == 200
        blank = form_view(client, category=books[name]["id"])
        rows = blank["from_rows"] + blank["to_rows"]
        assert blank["kind"] == "expense" and [r["choice"] for r in rows] == [None, None]


@pytest.mark.parametrize(
    ("asked", "tags"), [("goa-trip", ["goa-trip"]), ("#Goa Trip", ["goa-trip"]), ("2-bad", []), ("", [])]
)
def test_a_form_from_a_tag(client, books, asked, tags):
    seen = form_view(client, tag=asked)
    assert seen["tags"] == tags and seen["kind"] == "expense", "what cannot be a tag is left out"


def test_repeat_and_related(client, books):
    made = spend(client, books, amount="597", payee="Swiggy", comment="dinner", tags=["food"])
    again = form_view(client, repeat=made["id"])
    assert (again["editing"], again["payee"], again["comment"], again["tags"], again["total"]) == (
        False,
        "Swiggy",
        "dinner",
        ["food"],
        "597.00",
    )
    assert again["to_rows"][0]["choice"] == books["food"]["id"] and again["date"] == TODAY.isoformat()
    linked = form_view(client, related=made["id"])
    assert linked["related"]["id"] == made["id"] and linked["payee"] == ""
    assert (
        client.get("/api/views/entry-form", params={"repeat": "00000000-0000-4000-8000-0000000000aa"}).status_code
        == 404
    )


def test_editing_an_entry_with_one_line_and_with_several(client, books):
    simple = form_view(client, transaction_id=spend(client, books, amount="30")["id"])
    assert simple["editing"] is True and simple["mode"] == "simple" and simple["total"] == "30.00"
    split = client.post(
        "/api/transactions/",
        json={
            "postings": [
                leg(books["food"], "debit", "20"),
                leg(books["rent"], "debit", "10"),
                leg(books["bank"], "credit", "30"),
            ]
        },
    ).json()
    several = form_view(client, transaction_id=split["id"])
    assert several["mode"] == "simple" and len(several["to_rows"]) == 2


def test_a_loan_opens_with_the_contact_on_its_row(client, books):
    ada = client.post("/api/contacts/", json={"name": "Ada"}).json()
    lent = client.post(
        "/api/entries",
        json={
            "kind": "transfer",
            "rows": [
                {"choice": books["bank"]["id"], "side": "credit", "amount": "200"},
                {"choice": ada["id"], "side": "debit", "amount": "200"},
            ],
        },
    ).json()
    seen = form_view(client, transaction_id=lent["transaction_id"])
    assert seen["to_rows"][0]["choice"] == ada["id"] and seen["contact_page"] is None
    assert "Contacts" in [g["title"] for g in seen["groups"]]


def test_pay_a_card(client, books, root_accounts):
    card = post_account(client, {"name": "Visa", "parent_id": root_accounts["Liabilities"]}).json()
    seen = form_view(client, pay=card["id"], amount="1,500")
    assert (seen["kind"], seen["total"], seen["to_rows"][0]["choice"]) == ("transfer", "1500", card["id"])


def test_related_entries(client, books):
    spend(client, books, payee="Swiggy")
    spend(client, books, payee="DMart")
    found = client.get("/api/views/related-entries", params={"q": "swig"}).json()
    assert [r["title"] for r in found] == ["Swiggy"]
    every = client.get("/api/views/related-entries").json()
    excluded = client.get("/api/views/related-entries", params={"exclude": every[0]["id"]}).json()
    assert every[0]["id"] not in [r["id"] for r in excluded]
    assert "Opening balance" not in [r["title"] for r in every]


# Ported from test_web_transaction_form.py (the old Add screen), step 10: what the form view offers and shows.


def test_the_form_offers_only_what_can_be_posted_to(client, root_accounts):
    food = post_account(client, {"name": "food", "parent_id": root_accounts["Expenses"]}).json()
    dining = post_account(client, {"name": "dining", "parent_id": food["id"]}).json()
    hdfc = post_account(client, {"name": "hdfc", "type": "assets.cash"}).json()
    options = {o["id"]: o["label"] for g in form_view(client)["groups"] for o in g["options"]}
    assert food["id"] in options and options[dining["id"]].endswith("dining"), "a category group and its subcategory"
    assert hdfc["id"] in options
    assert not set(root_accounts.values()) & set(options), "nor a root"


def test_the_kind_follows_what_the_entry_is(client, root_accounts, account, other_account, expense_account):
    salary = post_account(client, {"name": "Salary", "parent_id": root_accounts["Income"]}).json()
    card = post_account(client, {"name": "Visa", "parent_id": root_accounts["Liabilities"]}).json()
    tips = post_account(client, {"name": "Tips", "parent_id": root_accounts["Expenses"]}).json()

    def made(*lines):
        body = {"postings": [leg(a, side, amount) for a, side, amount in lines]}
        return client.post("/api/transactions/", json=body).json()["id"]

    expected = {
        made((expense_account, "debit", "5"), (account, "credit", "5")): "expense",
        made((expense_account, "debit", "5"), (card, "credit", "5")): "expense",
        made((account, "debit", "5"), (salary, "credit", "5")): "income",
        made((card, "debit", "5"), (account, "credit", "5")): "transfer",
        made((other_account, "debit", "5"), (account, "credit", "5")): "transfer",
        made((account, "debit", "5"), (expense_account, "credit", "5")): "other",  # a refund
        made((expense_account, "debit", "6"), (tips, "debit", "4"), (account, "credit", "10")): "expense",
    }
    for transaction_id, kind in expected.items():
        assert form_view(client, transaction_id=transaction_id)["kind"] == kind, kind


def test_opening_the_form_from_an_account_or_a_category_picks_the_kind(client, root_accounts, account, expense_account):
    salary = post_account(client, {"name": "Salary", "parent_id": root_accounts["Income"]}).json()
    assert form_view(client, category=salary["id"])["kind"] == "income"
    assert form_view(client, category=expense_account["id"])["kind"] == "expense"
    assert form_view(client, account=account["id"])["kind"] == "expense"


# Ported from test_web_dashboard.py (the old Home), step 10.


def test_home_glance_under_budget_and_the_sum_behind_it(client, root_accounts, expense_account):
    bank = post_account(client, {"name": "bank", "parent_id": root_accounts["Assets"], "balance": "1000.00"}).json()
    food = new_envelope(client, "Food")
    fill(client, food["id"], "400")
    client.post(
        "/api/transactions/",
        json={
            "payee": "Shop",
            "postings": [leg(expense_account, "debit", "100"), leg(bank, "credit", "100")],
            "envelopes": split((food, "100")),
        },
    )
    glance = home(client)["glance"]
    assert (glance["carried"], glance["assigned"], glance["spent"], glance["left"]) == (
        "0.00",
        "400.00",
        "100.00",
        "300.00",
    )
    assert (glance["of"], glance["percent"]) == ("400.00", 25)


def test_home_puts_the_smaller_envelopes_together_as_other(client, root_accounts, expense_account):
    bank = post_account(client, {"name": "bank", "parent_id": root_accounts["Assets"], "balance": "1000.00"}).json()
    spent = [(new_envelope(client, f"Envelope {n}"), str(n)) for n in range(1, 8)]
    for envelope, _ in spent:
        fill(client, envelope["id"], "50", TODAY.replace(day=1).isoformat())
    lines = [leg(expense_account, "debit", "28"), leg(bank, "credit", "28")]
    made = client.post("/api/transactions/", json={"postings": lines, "envelopes": split(*spent)})
    assert made.status_code == 201, made.text
    assert [(w["name"], w["amount"]) for w in home(client)["where"]][-1] == ("Other", "3.00")


def test_a_bill_due_after_the_next_week_is_not_soon(client, svc, monkeypatch):
    """Next 7 days: a card's bill is among them only when it is due in them."""
    card = CardBill.model_construct(account_id=uuid4(), due_date=TODAY + timedelta(days=8), bill=Decimal(5))
    near = card.model_copy(update={"due_date": TODAY + timedelta(days=7)})
    monkeypatch.setattr(svc.accounts, "bills_due", lambda today: [("Visa", card), ("Visa", near)])
    coming = ComingUpService(svc.accounts, svc.transactions)
    found = _soon(TODAY, coming, svc.accounts, svc.categories, svc.accounts.list())
    assert [r.date for r in found.rows] == [near.due_date]


def test_home_without_a_budget_says_what_was_spent(client, root_accounts, expense_account):
    bank = post_account(client, {"name": "bank", "parent_id": root_accounts["Assets"], "balance": "1000.00"}).json()
    client.post(
        "/api/transactions/",
        json={"payee": "Shop", "postings": [leg(expense_account, "debit", "120.50"), leg(bank, "credit", "120.50")]},
    )
    seen = home(client)
    assert seen["glance"]["has_budget"] is False and seen["spent"] == "120.50"


def test_the_steps_ignore_an_opening_balance_and_go_once_the_budget_is_used(client, root_accounts):
    bank = post_account(client, {"name": "bank", "parent_id": root_accounts["Assets"], "balance": "100"}).json()
    assert [(s["key"], s["done"]) for s in home(client)["steps"]] == [
        ("account", True),
        ("spend", False),
        ("budget", False),
    ]
    food = post_account(client, {"name": "food", "parent_id": root_accounts["Expenses"]}).json()
    client.post("/api/transactions/", json={"postings": [leg(food, "debit", "5"), leg(bank, "credit", "5")]})
    seen = home(client)
    assert (seen["steps_done"], seen["steps_total"]) == (2, 3) and seen["steps"][2]["hint"] == "Set aside rent and food"
    fill(client, new_envelope(client, "Food")["id"], "50", TODAY.replace(day=1).isoformat())
    assert home(client)["steps"] is None, "all three done: the card goes"


def test_home_shows_another_month_and_never_a_future_one(client, root_accounts, expense_account):
    bank = post_account(client, {"name": "bank", "parent_id": root_accounts["Assets"], "balance": "1000.00"}).json()
    last = (TODAY.replace(day=1) - timedelta(days=1)).replace(day=1)
    for when, amount in ((last, "300"), (TODAY, "100")):
        client.post(
            "/api/transactions/",
            json={
                "date": when.isoformat(),
                "payee": "x",
                "postings": [leg(expense_account, "debit", amount), leg(bank, "credit", amount)],
            },
        )
    assert home(client)["spent"] == "100.00"
    before = home(client, month=f"{last:%Y-%m}")
    assert before["spent"] == "300.00" and before["is_current"] is False
    assert home(client, month="2999-01")["month"] == MONTH, "a month that has not started opens this month"


# ---- Home's tiles (2026-12-13) ---------------------------------------------------------------------------------------


def test_home_spreads_what_is_left_over_the_days_and_charts_the_pace(client, books):
    import calendar

    food, rent = new_envelope(client, "Food"), new_envelope(client, "Rent")
    fill(client, food["id"], "100")
    fill(client, rent["id"], "100")
    spend(client, books, "95", to="food", envelopes=split((food, "95")))
    spend(client, books, "150", to="rent", payee="Landlord", envelopes=split((rent, "150")))
    found = home(client)
    days = calendar.monthrange(TODAY.year, TODAY.month)[1] - TODAY.day + 1
    assert found["days_left"] == days
    # Left in envelopes: Food's 5 (Rent is short, which is not counted), spread over the days left.
    from decimal import ROUND_DOWN, Decimal

    assert found["per_day"] == str((Decimal(5) / days).quantize(Decimal(1), rounding=ROUND_DOWN))
    pace = found["pace"]
    assert len(pace["this_month"]) == TODAY.day
    before = TODAY.replace(day=1) - timedelta(days=1)
    assert len(pace["last_month"]) == before.day and pace["last_month_name"] == calendar.month_name[before.month]
    assert pace["this_month"][-1] > 0 and pace["budget"] is not None and 0 < pace["budget"] <= 1000
    # Where it went: the biggest first, the parts adding up to the whole bar.
    assert [s["name"] for s in found["where"]] == ["Rent", "Food"]
    assert 999 <= sum(s["part"] for s in found["where"]) <= 1001
    # Worth a look: overspent first, then nearly out (5 of 100 left).
    assert [(w["name"], w["left"]) for w in found["watch"]] == [("Rent", "-50.00"), ("Food", "5.00")]
    assert found["worth"]["total"] == "4755.00"


def test_home_says_what_there_is_to_spend_each_day(client, books):
    fill(client, new_envelope(client, "Food")["id"], "1000")
    found = home(client)
    from decimal import ROUND_DOWN, Decimal

    assert found["per_day"] == str((Decimal(1000) / found["days_left"]).quantize(Decimal(1), rounding=ROUND_DOWN))
    assert found["watch"] == [] and found["where"] == []


def test_next_seven_days_lists_what_is_dated_ahead_and_what_the_bank_will_hold(client, books):
    ahead = spend(client, books, "300", on=TODAY + timedelta(days=2), payee="Gym")
    spend(client, books, "50", on=TODAY + timedelta(days=9), payee="Later")
    soon = home(client)["soon"]
    assert [r["title"] for r in soon["rows"]] == ["Gym"] and ahead["id"]
    assert soon["rows"][0]["kind"] == "expense" and soon["rows"][0]["bill"] is False
    assert soon["going_out"] == "300.00" and soon["cash_after"] == "4700.00"


def test_a_past_month_has_no_next_days_daily_figure_or_net_worth(client, books):
    last = (TODAY.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    found = home(client, month=last)
    assert found["soon"] is None and found["per_day"] is None and found["worth"] is None and found["days_left"] == 0


def test_the_insight_names_the_envelope_that_changed_most_since_last_month():
    from datetime import date
    from decimal import Decimal
    from uuid import uuid4

    from finode.schemas.budget import BudgetLine
    from finode.services.pages.home import _insight

    fuel, food, tea = uuid4(), uuid4(), uuid4()
    zero = {"assigned": 0, "activity": 0, "available": 0}
    lines = [
        BudgetLine(envelope_id=fuel, name="Fuel", **zero),
        BudgetLine(envelope_id=food, name="Food", **zero),
        BudgetLine(envelope_id=tea, name="Tea", **zero),
    ]
    daily = {
        fuel: {date(2026, 11, 5): Decimal(2000), date(2026, 12, 4): Decimal(1100)},  # 900 less
        food: {date(2026, 11, 20): Decimal(5000), date(2026, 12, 3): Decimal(400)},  # the 20th is after the 13th
        tea: {date(2026, 11, 2): Decimal(100), date(2026, 12, 2): Decimal(95)},  # too small a change
    }
    found = _insight(date(2026, 12, 1), date(2026, 12, 13), daily, lines, set())
    assert found is not None and found.name == "Fuel" and found.difference == 900 and found.less
    assert found.last_month_name == "November"
    # Food is up by 400 from nothing by the 13th; with Fuel already worth a look, Food is said.
    other = _insight(date(2026, 12, 1), date(2026, 12, 13), daily, lines, {fuel})
    assert other is not None and other.name == "Food" and not other.less


def test_where_it_went_shows_what_is_in_no_envelope_last(client, books):
    food = new_envelope(client, "Food")
    fill(client, food["id"], "100")
    spend(client, books, "60", envelopes=split((food, "40")))
    where = [(s["name"], s["amount"], s["envelope_id"], s["tint"]) for s in home(client)["where"]]
    # A piece's colour is its place in the bar: an envelope has none of its own (2026-12-23).
    assert where == [("Food", "40.00", food["id"], "blue"), ("In no envelope", "20.00", None, "slate")]


def test_an_accounts_and_a_categorys_empty_month_say_where_there_is_something(client, books):
    from datetime import date

    def nearest(page, month):
        answer = client.get(f"/api/views/{page}", params={"month": month})
        assert answer.status_code == 200, answer.text
        return answer.json()["nearest"]

    unused = client.post("/api/accounts/", json={"name": "Never used", "type": "assets.cash"}).json()["id"]
    assert nearest(f"accounts/{unused}", MONTH) is None, "it never had an entry"
    spend(client, books, on=date(2020, 3, 9))
    spend(client, books, on=date(2020, 3, 21))
    spend(client, books, on=date(2020, 7, 2))
    spend(client, books, on=TODAY + timedelta(days=40))
    for page in (f"accounts/{books['bank']['id']}", f"categories/{books['food']['id']}"):
        assert nearest(page, "2020-05") == "2020-03-21", "the latest before it"
        assert nearest(page, "2020-01") == "2020-03-09", "else the first after it"
        assert nearest(page, "2020-03") is None, "nothing to say for a month that has entries"


def test_an_envelopes_empty_month_says_where_there_is_something(client, books):
    envelope = new_envelope(client, "Trips")["id"]

    def nearest(month):
        return client.get(f"/api/views/envelope/{envelope}", params={"month": month}).json()["nearest"]

    assert nearest(MONTH) is None, "nothing ever went in or out"
    fill(client, envelope, "100", "2020-03-09")
    assert nearest("2020-05") == "2020-03-09"
    assert nearest("2020-01") == "2020-03-09"
    assert nearest("2020-03") is None


def test_a_cards_empty_cycle_goes_by_the_day_the_card_posts(client, books):
    from datetime import date

    card = client.post(
        "/api/accounts/", json={"name": "Visa", "type": "liabilities.cards", "statement_day": 15, "due_day": 5}
    ).json()

    def cycle(day):
        return client.get(f"/api/views/accounts/{card['id']}", params={"cycle": day}).json()

    assert cycle("")["nearest"] is None
    # Bought on the statement day, posted the day after: it is in the next cycle.
    lines = [leg(books["food"], "debit", "10"), leg(card, "credit", "10", posted_on="2020-03-16")]
    made = client.post("/api/transactions/", json={"date": date(2020, 3, 15).isoformat(), "postings": lines})
    assert made.status_code == 201, made.text
    empty = cycle("2020-06-01")
    assert empty["entries"] == []
    assert empty["nearest"] == "2020-03-16"
    assert cycle("2020-04-01")["nearest"] is None


# ---- every month as a bar ----------------------------------------------------------------------------------------------


def months_of(answer) -> dict[str, str]:
    """The bars that are not nothing."""
    return {b["month"]: b["amount"] for b in answer["months"] if Decimal(b["amount"])}


def test_a_list_says_what_each_month_spent(client, books):
    spend(client, books, on=date(2020, 11, 9), amount="100")
    spend(client, books, on=date(2020, 11, 21), amount="20.50", tags=["goa-trip"])
    spend(client, books, on=date(2021, 1, 2), amount="7", tags=["goa-trip"])
    spend(client, books, on=TODAY + timedelta(days=40), amount="999", tags=["goa-trip"])
    answer = view(client, month="2020-11")
    months = [b["month"] for b in answer["months"]]
    assert months[:3] == ["2020-11", "2020-12", "2021-01"], "a month with nothing in it has its bar too"
    assert months[-1] == MONTH and len(months) == len(set(months)), "up to this month, not to what is dated ahead"
    amounts = {b["month"]: b["amount"] for b in answer["months"]}
    assert (amounts["2020-11"], amounts["2020-12"], amounts["2021-01"]) == ("120.50", "0.00", "7.00")
    assert view(client, month=MONTH)["months"] == answer["months"], "the same whichever month is shown"
    assert months_of(view(client, tag="goa-trip")) == {"2020-11": "20.50", "2021-01": "7.00"}, "the tag's own"
    assert view(client, month="2020-11", offset=1)["months"] == [], "said once, with the first page"
    with signed_in_as(B_USER):
        assert view(client)["months"] == []


def test_there_are_at_least_six_months_once_there_is_an_entry():
    today = date(2027, 2, 13)
    bars = month_bars([(date(2027, 1, 5), Decimal(40)), (date(2027, 2, 20), Decimal(5))], today, running=True)
    assert [b.month for b in bars] == ["2026-09", "2026-10", "2026-11", "2026-12", "2027-01", "2027-02"]
    assert [b.amount for b in bars] == [0, 0, 0, 0, 40, 40]
    assert len(month_bars([(date(2026, 7, 5), Decimal(40))], today)) == 8
    assert month_bars([], today) == []


def test_income_and_transfers_are_not_spending_but_count_when_asked_for(client, books):
    lines = [leg(books["bank"], "debit", "500"), leg(books["salary"], "credit", "500")]
    made = client.post("/api/transactions/", json={"date": "2020-11-05", "payee": "Acme", "postings": lines})
    assert made.status_code == 201, made.text
    spend(client, books, on=date(2020, 12, 9), amount="100")
    by_month = {b["month"]: b["amount"] for b in view(client)["months"]}
    assert (by_month["2020-11"], by_month["2020-12"]) == ("0.00", "100.00"), "the first entry's month, nothing spent"
    earned = {b["month"]: b["amount"] for b in view(client, kind="income")["months"]}
    assert earned["2020-11"] == "500.00"


def test_a_filter_that_matches_only_this_month_says_so_from_another(client, books):
    spend(client, books, on=TODAY, amount="5", tags=["goa-trip"])
    spend(client, books, on=TODAY + timedelta(days=40), tags=["ahead"])
    months = view(client, tag="goa-trip", month="2020-11")["months"]
    assert len(months) == 6 and months[-1] == {"month": MONTH, "amount": "5.00"}
    assert view(client, tag="ahead")["months"] == [], "nothing up to today"


def test_an_account_a_category_and_an_envelope_say_every_month(client, books):
    envelope = new_envelope(client, "Trips")["id"]
    fill(client, envelope, "100", "2020-11-09")
    fill(client, envelope, "50", "2021-01-09")
    lines = [leg(books["food"], "debit", "30"), leg(books["bank"], "credit", "30")]
    for day in ("2020-12-01", "2021-01-31"):
        body = {"date": day, "postings": lines, "envelopes": [{"envelope_id": envelope, "amount": "30"}]}
        made = client.post("/api/transactions/", json=body)
        assert made.status_code == 201, made.text

    def amounts(page, count=3, **params):
        answer = client.get(f"/api/views/{page}", params=params)
        assert answer.status_code == 200, answer.text
        assert answer.json()["months"][-1]["month"] == MONTH
        return [(b["month"], b["amount"]) for b in answer.json()["months"][:count]]

    bank = amounts(f"accounts/{books['bank']['id']}", 3)
    assert bank == [("2020-12", "-30.00"), ("2021-01", "-60.00"), ("2021-02", "-60.00")], "each month's last balance"
    assert amounts(f"categories/{books['food']['id']}") == [
        ("2020-12", "30.00"),
        ("2021-01", "30.00"),
        ("2021-02", "0.00"),
    ]
    assert amounts(f"envelope/{envelope}") == [("2020-11", "0.00"), ("2020-12", "30.00"), ("2021-01", "30.00")]
    for page in (f"accounts/{books['bank']['id']}", f"categories/{books['food']['id']}"):
        closing = client.get(f"/api/views/{page}", params={"month": "2021-01"}).json()
        said = closing["month"]["closing"] if "accounts" in page else closing["total"]
        assert dict(amounts(page, 2))["2021-01"] == said, "a bar is what its month's page says"
