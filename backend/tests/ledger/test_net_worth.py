"""Net worth: everything owned less everything owed, inside the budget or not, at what was paid. Read from the
parents finode makes, so every account counts once: Cash and Reserve less Credit and Loan, each
with what contacts owe you or you owe them."""

from tests.books import category, leg
from tests.svc import report


def account(client, name, type_, balance="0"):
    made = client.post("/api/accounts/", json={"name": name, "type": type_, "balance": balance})
    assert made.status_code == 201, made.text
    return made.json()


def test_every_account_counts_at_what_was_paid(client):
    bank = account(client, "HDFC", "assets.cash", "10000")
    card = account(client, "Amex", "liabilities.cards")
    account(client, "Index fund", "assets.investment", "50000")
    account(client, "Home loan", "liabilities.loan", "30000")
    food = category(client, "Food")
    spent = client.post(
        "/api/transactions/", json={"postings": [leg(food, "debit", "400"), leg(card, "credit", "400")]}
    )
    assert spent.status_code == 201, spent.text
    alice = client.post("/api/contacts/", json={"name": "Alice"}).json()
    lent = client.post(
        f"/api/contacts/{alice['id']}/transfers",
        json={"direction": "sent", "purpose": "loan", "amount": "1500", "account_id": bank["id"]},
    )
    assert lent.status_code == 201, lent.text

    found = report(client, "net-worth")
    lines = {line["key"]: (line["name"], float(line["amount"]), line["owed"]) for line in found["lines"]}
    assert lines == {
        "assets.cash": ("Cash", 10000, False),
        "assets.investment": ("Reserve", 50000, False),
        "liabilities.cards": ("Credit", 400, True),
        "liabilities.loan": ("Loan", 30000, True),
    }
    assert float(found["assets"]) == 60000 and float(found["liabilities"]) == 30400
    assert float(found["net_worth"]) == 29600, "lending to Alice moved money, it did not lose any"
    roots = {a["name"]: float(a["balance"]) for a in client.get("/api/accounts/").json() if a["parent_id"] is None}
    assert float(found["net_worth"]) == roots["Assets"] - roots["Liabilities"], "every account counted once"

    view = client.get("/api/views/accounts").json()
    assert view["net_worth"] == found["net_worth"] and view["net_worth_lines"] == found["lines"]
    kinds = {k["type"]: k for k in view["kinds"]}
    cash = kinds["assets.cash"]
    assert (float(cash["total"]), float(cash["contacts"])) == (10000, 1500), "what Alice owes counts in the Cash total"
    assert [c["name"] for c in cash["cards"]] == ["HDFC"], "and is one figure, not an account in the list"
    assert float(view["in_accounts"]) == 10000 and float(view["in_budget"]) == 9600
    assert float(kinds["assets.investment"]["contacts"]) == 0


def test_on_a_day_and_when_empty(client):
    empty = report(client, "net-worth")
    assert float(empty["net_worth"]) == 0 and len(empty["lines"]) == 4 and empty["currency"]
    bank = account(client, "HDFC", "assets.cash")
    income = category(client, "Salary", kind="income")
    body = {"date": "2026-01-10", "postings": [leg(bank, "debit", "700"), leg(income, "credit", "700")]}
    assert client.post("/api/transactions/", json=body).status_code == 201
    before = report(client, "net-worth", {"as_of": "2026-01-09"})
    after = report(client, "net-worth", {"as_of": "2026-01-10"})
    assert (before["as_of"], float(before["net_worth"])) == ("2026-01-09", 0)
    assert float(after["net_worth"]) == 700
