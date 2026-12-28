"""Income shared with contacts: your part, what you hold for others, who received it for you."""

import pytest

from tests.books import category, post_account
from tests.contacts.sharing import sharing
from tests.svc import balanced, report

MISSING = "00000000-0000-4000-8000-0000000000aa"


@pytest.fixture
def bank(client, root_accounts):
    return post_account(client, {"name": "HDFC", "parent_id": root_accounts["Assets"], "balance": "0"}).json()


@pytest.fixture
def rent(client):
    return category(client, "Rent", kind="income")


@pytest.fixture
def contacts(client):
    return {name: client.post("/api/contacts/", json={"name": name}).json() for name in ("Alice", "Bob")}


def balance(client, account_id):
    return float(client.get(f"/api/accounts/{account_id}").json()["balance"])


def collected(bank, rent, contacts, **extra):
    body = {
        "description": "Rent, Flat 4B",
        "total_amount": "10000",
        "category_id": rent["id"],
        "theirs": [{"contact_id": contacts["Alice"]["id"], "amount": "4000"}],
        "deposits": [{"account_id": bank["id"], "amount": "10000"}],
    }
    body.update(extra)
    return body


def earned(client, name="Rent"):
    lines = report(client, "breakdown", {"kind": "income"})["lines"]
    return next((float(l["amount"]) for l in lines if l["account"] == name), 0.0)


def test_part_of_it_is_theirs(client, bank, rent, contacts):
    made = sharing(client).record_income(collected(bank, rent, contacts))
    assert made.status_code == 201, made.text
    body = made.json()
    assert float(body["your_income"]) == 6000
    assert balance(client, bank["id"]) == 10000
    assert balance(client, contacts["Alice"]["payable_account_id"]) == 4000
    assert earned(client) == 6000, "only your part is income"
    assert balanced(client)
    owed = client.get(f"/api/contacts/{contacts['Alice']['id']}/obligations").json()
    assert [(o["source_type"], o["direction"], float(o["outstanding_amount"])) for o in owed] == [
        ("shared_income", "payable", 4000)
    ]
    again = sharing(client).income(body["transaction_id"]).json()
    assert again == body


def test_someone_received_it_for_you(client, bank, rent, contacts):
    body = collected(
        bank,
        rent,
        contacts,
        theirs=[],
        received_by=[{"contact_id": contacts["Alice"]["id"], "amount": "3000"}],
        deposits=[{"account_id": bank["id"], "amount": "7000"}],
    )
    made = sharing(client).record_income(body)
    assert made.status_code == 201, made.text
    assert float(made.json()["your_income"]) == 10000
    assert balance(client, contacts["Alice"]["receivable_account_id"]) == 3000
    assert earned(client) == 10000
    owed = client.get(f"/api/contacts/{contacts['Alice']['id']}/obligations").json()
    assert [(o["direction"], float(o["outstanding_amount"])) for o in owed] == [("receivable", 3000)]
    assert balanced(client)


def test_both_at_once(client, bank, rent, contacts):
    body = collected(
        bank,
        rent,
        contacts,
        received_by=[{"contact_id": contacts["Bob"]["id"], "amount": "2000"}],
        deposits=[{"account_id": bank["id"], "amount": "8000"}],
    )
    assert sharing(client).record_income(body).status_code == 201
    assert balance(client, contacts["Alice"]["payable_account_id"]) == 4000
    assert balance(client, contacts["Bob"]["receivable_account_id"]) == 2000


@pytest.mark.parametrize(
    ("change", "words"),
    [
        ({"theirs": []}, "name a contact"),
        ({"theirs": [{"contact_id": MISSING, "amount": "1"}]}, "contact not found"),
        ({"deposits": [{"account_id": "x", "amount": "1"}]}, ""),
    ],
)
def test_refusals_that_need_no_money(client, bank, rent, contacts, change, words):
    response = sharing(client).record_income(collected(bank, rent, contacts, **change))
    assert response.status_code in (400, 404, 422)
    assert words in response.text


def test_the_deposits_must_add_up(client, bank, rent, contacts):
    short = collected(bank, rent, contacts, deposits=[{"account_id": bank["id"], "amount": "9000"}])
    response = sharing(client).record_income(short)
    assert response.status_code == 400 and "not the total" in response.text


def test_their_parts_cannot_exceed_the_total(client, bank, rent, contacts):
    body = collected(bank, rent, contacts, theirs=[{"contact_id": contacts["Alice"]["id"], "amount": "11000"}])
    response = sharing(client).record_income(body)
    assert response.status_code == 400 and "more than the total" in response.text


def test_a_contact_is_on_one_side_only(client, bank, rent, contacts):
    body = collected(
        bank,
        rent,
        contacts,
        received_by=[{"contact_id": contacts["Alice"]["id"], "amount": "1000"}],
        deposits=[{"account_id": bank["id"], "amount": "9000"}],
    )
    response = sharing(client).record_income(body)
    assert response.status_code == 400 and "both" in response.text


def test_the_category_must_be_an_income_one(client, bank, contacts):
    spending = category(client, "Dining")
    response = sharing(client).record_income(collected(bank, spending, contacts))
    assert response.status_code == 400 and "income categories" in response.text


def test_nothing_is_saved_by_a_preview(client, bank, rent, contacts):
    before = balance(client, bank["id"])
    shown = sharing(client).preview_income(collected(bank, rent, contacts))
    assert shown.status_code == 200 and float(shown.json()["your_income"]) == 6000
    assert balance(client, bank["id"]) == before


def test_the_same_key_gives_the_same_entry(client, bank, rent, contacts):
    body = collected(bank, rent, contacts)
    first = sharing(client).record_income(body, key="k1").json()
    second = sharing(client).record_income(body, key="k1")
    assert second.status_code == 201 and second.json()["transaction_id"] == first["transaction_id"]
    assert balance(client, bank["id"]) == 10000
    other = sharing(client).record_income({**body, "total_amount": "5"}, key="k1")
    assert other.status_code == 409


def test_it_can_be_recorded_again_in_place(client, bank, rent, contacts):
    made = sharing(client).record_income(collected(bank, rent, contacts)).json()
    body = collected(bank, rent, contacts, theirs=[{"contact_id": contacts["Bob"]["id"], "amount": "1000"}])
    changed = sharing(client).replace_income(made["transaction_id"], body)
    assert changed.status_code == 200, changed.text
    assert changed.json()["transaction_id"] == made["transaction_id"]
    assert balance(client, contacts["Alice"]["payable_account_id"]) == 0
    assert balance(client, contacts["Bob"]["payable_account_id"]) == 1000
    assert earned(client) == 9000
    assert balanced(client)


def test_an_ordinary_income_entry_becomes_shared(client, bank, rent, contacts):
    plain = client.post(
        "/api/transactions/",
        json={
            "date": "2026-11-01",
            "payee": "Tenant",
            "postings": [
                {"account_id": bank["id"], "side": "debit", "amount": "10000"},
                {
                    "account_id": next(a["id"] for a in client.get("/api/accounts/").json() if a["name"] == "Income"),
                    "side": "credit",
                    "amount": "10000",
                    "category_id": rent["id"],
                },
            ],
        },
    ).json()
    changed = sharing(client).replace_income(plain["id"], collected(bank, rent, contacts))
    assert changed.status_code == 200, changed.text
    assert changed.json()["transaction_id"] == plain["id"]
    assert earned(client) == 6000


def test_paying_back_locks_it_and_cancel_goes_for_good(client, bank, rent, contacts):
    made = sharing(client).record_income(collected(bank, rent, contacts)).json()
    tid = made["transaction_id"]
    paid = client.post(
        f"/api/contacts/{contacts['Alice']['id']}/settlements",
        json={"direction": "sent", "amount": "1000", "account_id": bank["id"]},
    )
    assert paid.status_code == 201, paid.text
    assert sharing(client).replace_income(tid, collected(bank, rent, contacts)).status_code == 409
    assert sharing(client).cancel_income(tid).status_code == 409
    assert client.delete(f"/api/settlements/{paid.json()['id']}").status_code == 204
    assert sharing(client).cancel_income(tid).status_code == 204


def test_cancel_removes_the_entry_and_what_it_left_owed(client, bank, rent, contacts):
    made = sharing(client).record_income(collected(bank, rent, contacts)).json()
    assert sharing(client).cancel_income(made["transaction_id"]).status_code == 204
    assert balance(client, bank["id"]) == 0
    assert client.get(f"/api/contacts/{contacts['Alice']['id']}/obligations").json() == []
    assert sharing(client).income(made["transaction_id"]).status_code == 404


def test_an_ordinary_entry_is_not_shared_income(client, bank, root_accounts):
    cash = post_account(client, {"name": "Cash", "parent_id": root_accounts["Assets"]}).json()
    plain = client.post(
        "/api/transactions/",
        json={
            "date": "2026-11-01",
            "postings": [
                {"account_id": cash["id"], "side": "debit", "amount": "5"},
                {"account_id": bank["id"], "side": "credit", "amount": "5"},
            ],
        },
    )
    assert plain.status_code == 201, plain.text
    tid = plain.json()["id"]
    assert sharing(client).income(tid).status_code == 404
    assert sharing(client).cancel_income(tid).status_code == 404


def test_the_ordinary_routes_leave_it_alone(client, bank, rent, contacts):
    made = sharing(client).record_income(collected(bank, rent, contacts)).json()
    tid = made["transaction_id"]
    assert client.patch(f"/api/transactions/{tid}", json={"payee": "x"}).status_code in (400, 409)
    assert client.delete(f"/api/transactions/{tid}").status_code in (400, 409)
