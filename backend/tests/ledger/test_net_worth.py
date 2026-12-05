"""Net worth: everything owned less everything owed, inside the budget or not, at what was paid. Read from the
parents finode makes, so every account counts once: Cash, Investment and what people owe you, less Credit, Loan and
what you owe people."""

from tests.books import category, leg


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

    found = client.get("/api/reports/net-worth").json()
    lines = {line["key"]: (line["name"], float(line["amount"]), line["owed"]) for line in found["lines"]}
    assert lines == {
        "assets.cash": ("Cash", 8500, False),
        "assets.investment": ("Investment", 50000, False),
        "assets.contacts": ("People owe you", 1500, False),
        "liabilities.cards": ("Credit", 400, True),
        "liabilities.loan": ("Loan", 30000, True),
        "liabilities.contacts": ("You owe people", 0, True),
    }
    assert float(found["assets"]) == 60000 and float(found["liabilities"]) == 30400
    assert float(found["net_worth"]) == 29600, "lending to Alice moved money, it did not lose any"
    roots = {a["name"]: float(a["balance"]) for a in client.get("/api/accounts/").json() if a["parent_id"] is None}
    assert float(found["net_worth"]) == roots["Assets"] - roots["Liabilities"], "every account counted once"

    view = client.get("/api/views/accounts").json()
    assert view["net_worth"] == found["net_worth"] and view["net_worth_lines"] == found["lines"]


def test_on_a_day_and_when_empty(client):
    empty = client.get("/api/reports/net-worth").json()
    assert float(empty["net_worth"]) == 0 and len(empty["lines"]) == 6 and empty["currency"]
    bank = account(client, "HDFC", "assets.cash")
    income = category(client, "Salary", kind="earning")
    body = {"date": "2026-01-10", "postings": [leg(bank, "debit", "700"), leg(income, "credit", "700")]}
    assert client.post("/api/transactions/", json=body).status_code == 201
    before = client.get("/api/reports/net-worth", params={"as_of": "2026-01-09"}).json()
    after = client.get("/api/reports/net-worth", params={"as_of": "2026-01-10"}).json()
    assert (before["as_of"], float(before["net_worth"])) == ("2026-01-09", 0)
    assert float(after["net_worth"]) == 700
    assert client.get("/api/reports/net-worth", params={"as_of": "nope"}).status_code == 422
