"""Categories and envelopes chosen while recording (/api/entries, 2026-12-24): the entry, its categories and its envelope
split are saved in one go."""

from decimal import Decimal
from uuid import uuid4

from tests.books import category, new_envelope, post_account


def books(client, root_accounts):
    bank = post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"], "balance": "5000"}).json()["id"]
    found = {"bank": bank, "food": category(client, "Food")["id"], "home": category(client, "Household")["id"]}
    for name in ("Eating", "Rent"):
        found[name] = new_envelope(client, name)["id"]
        client.post("/api/envelopes/moves", json={"to_envelope_id": found[name], "amount": "1000"})
    return found


def expense(b, amount="300", envelopes=None, **extra):
    form = {
        "kind": "expense",
        "rows": [
            {"choice": b["bank"], "side": "credit", "amount": amount},
            {"choice": b["food"], "side": "debit", "amount": amount},
        ],
        **extra,
    }
    if envelopes is not None:
        form["envelopes"] = [{"envelope_id": b[name], "amount": part} for name, part in envelopes.items()]
    return form


def held(client, transaction_id):
    parts = client.get(f"/api/envelopes/entries/{transaction_id}").json()["parts"]
    return {p["name"]: Decimal(p["amount"]) for p in parts}


def save(client, form, transaction_id=None):
    path = "/api/entries" + (f"/{transaction_id}" if transaction_id else "")
    answer = client.put(path, json=form) if transaction_id else client.post(path, json=form)
    assert answer.status_code in (200, 201), answer.text
    return answer.json()["transaction_id"]


def test_a_new_entry_is_saved_with_its_categories_and_envelopes(client, root_accounts):
    b = books(client, root_accounts)
    form = expense(b, envelopes={"Eating": "200", "Rent": "50"})
    form["rows"][1]["amount"] = "250"
    form["rows"].append({"choice": None, "side": "debit", "amount": "50"})
    made = save(client, form)
    assert held(client, made) == {"Eating": 200, "Rent": 50}
    split = client.get(f"/api/transactions/{made}/categories").json()
    assert [(p["name"], Decimal(p["amount"])) for p in split["parts"]] == [("Food", 250)]
    assert Decimal(split["left"]) == 50


def test_too_much_in_envelopes_saves_nothing(client, root_accounts):
    b = books(client, root_accounts)
    before = client.get("/api/transactions/").json()
    answer = client.post("/api/entries", json=expense(b, envelopes={"Eating": "400"}))
    assert answer.status_code == 400 and "only 300 leaves" in answer.json()["detail"]
    assert client.get("/api/transactions/").json() == before


def test_an_edit_keeps_changes_or_empties_the_split(client, root_accounts):
    b = books(client, root_accounts)
    made = save(client, expense(b, envelopes={"Eating": "300"}))
    save(client, expense(b, payee="Cafe"), made)
    assert held(client, made) == {"Eating": 300}
    save(client, expense(b, "120", envelopes={"Rent": "120"}), made)
    assert held(client, made) == {"Rent": 120}
    save(client, expense(b, "120", envelopes={}), made)
    assert held(client, made) == {}


def test_an_envelope_closed_since_stays_on_the_entry_it_is_on(client, root_accounts):
    b = books(client, root_accounts)
    made = save(client, expense(b, "1000", envelopes={"Eating": "1000"}))
    assert client.post(f"/api/envelopes/{b['Eating']}/close").status_code == 200
    form = client.get("/api/views/entry-form", params={"transaction_id": made}).json()
    assert {e["label"] for e in form["envelopes"]} == {"Eating", "Rent"}
    save(client, expense(b, "1000", envelopes={"Eating": "1000"}, comment="same split"), made)
    assert client.post("/api/entries", json=expense(b, envelopes={"Eating": "300"})).status_code == 400
    again = client.get("/api/views/entry-form", params={"repeat": made}).json()
    assert [e["label"] for e in again["envelopes"]] == ["Rent"] and again["envelope_rows"] == []


def test_the_form_offers_what_each_envelope_holds_without_the_entry_being_edited(client, root_accounts):
    b = books(client, root_accounts)
    made = save(client, expense(b, envelopes={"Eating": "300"}))
    blank = client.get("/api/views/entry-form").json()
    assert {e["label"]: Decimal(e["balance"]) for e in blank["envelopes"]} == {"Eating": 700, "Rent": 1000}
    assert blank["envelope_rows"] == []
    edit = client.get("/api/views/entry-form", params={"transaction_id": made}).json()
    assert {e["label"]: Decimal(e["balance"]) for e in edit["envelopes"]} == {"Eating": 1000, "Rent": 1000}
    assert [(r["envelope_id"], Decimal(r["amount"])) for r in edit["envelope_rows"]] == [(b["Eating"], 300)]
    repeat = client.get("/api/views/entry-form", params={"repeat": made}).json()
    assert repeat["envelope_rows"] == edit["envelope_rows"]
    assert {e["label"]: Decimal(e["balance"]) for e in repeat["envelopes"]} == {"Eating": 700, "Rent": 1000}


def test_a_shared_bill_takes_envelopes_for_the_owners_share(client, root_accounts):
    b = books(client, root_accounts)
    ada = client.post("/api/contacts/", json={"name": "Ada"}).json()["id"]
    share = {"kind": "expense", "method": "equal", "contacts": [{"contact_id": ada}]}
    form = expense(b, "300", envelopes={"Eating": "150"}, total="300", share=share)
    form["rows"][1]["amount"] = "150"
    made = save(client, form)
    assert held(client, made) == {"Eating": 150}
    over = {**form, "envelopes": [{"envelope_id": b["Eating"], "amount": "300"}]}
    assert client.post("/api/entries", json=over).status_code == 400
    save(client, {**form, "envelopes": [{"envelope_id": b["Rent"], "amount": "100"}]}, made)
    assert held(client, made) == {"Rent": 100}
    # An ordinary entry becomes a shared bill, with the envelopes the form says.
    plain = save(client, expense(b, envelopes={"Eating": "300"}))
    save(client, {**form, "envelopes": [{"envelope_id": b["Rent"], "amount": "150"}]}, plain)
    assert held(client, plain) == {"Rent": 150}


def test_money_to_a_contact_takes_no_envelopes_here(client, root_accounts):
    b = books(client, root_accounts)
    ada = client.post("/api/contacts/", json={"name": "Ada"}).json()["id"]
    form = expense(b, envelopes={"Eating": "300"})
    form["kind"], form["rows"][1]["choice"] = "transfer", ada
    answer = client.post("/api/entries", json=form)
    assert answer.status_code == 400 and "entry's page" in answer.json()["detail"]


def test_a_phones_entry_carries_its_envelopes_and_follows_a_merge(client, root_accounts):
    b = books(client, root_accounts)
    gone = b["Rent"]
    assert client.post(f"/api/envelopes/{gone}/merge", json={"into": b["Eating"]}).status_code == 200
    made = str(uuid4())
    form = expense(b, envelopes={"Eating": "100", "Rent": "200"}, date="2026-11-01")
    epoch = client.get("/api/sync").json()["epoch"]
    sent = client.post(
        "/api/sync", json={"epoch": epoch, "key": str(uuid4()), "action": {"do": "record", "id": made, "form": form}}
    )
    assert sent.json()["status"] == "done", sent.text
    assert held(client, made) == {"Eating": 300}
