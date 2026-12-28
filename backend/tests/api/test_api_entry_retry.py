"""/api/entries with an Idempotency-Key: what the phone apps send for each entry saved while offline. Sending it again
(the answer was lost, the phone retried) answers with the entry already recorded and never records a second one."""

from tests.api.test_api_entries import entry, made
from tests.api.test_api_entry_share import owed, shared_bill
from tests.guards.test_isolation import B_USER, signed_in_as
from tests.svc import services


def send(client, body, key):
    response = client.post("/api/entries", json=body, headers={"Idempotency-Key": key})
    assert response.status_code == 201, response.text
    return response.json()


def count(client):
    return len(client.get("/api/transactions/").json())


def test_the_same_key_twice_records_one_entry(client, session, root_accounts):
    bank, food, _ = made(client, root_accounts)
    before = count(client)
    first = send(client, entry(bank, food, payee="Swiggy"), "phone-1")
    again = send(client, entry(bank, food, payee="Swiggy"), "phone-1")
    assert again == first and first["recorded"] == "transaction"
    assert count(client) == before + 1
    other = send(client, entry(bank, food, payee="Swiggy"), "phone-2")
    assert other["transaction_id"] != first["transaction_id"]
    assert services(session).reports.trial_balance().balanced


def test_a_loan_a_shared_bill_and_a_gift_are_kept_once(client, session, root_accounts):
    bank, food, ada = made(client, root_accounts)
    loan = {**entry(bank, ada, "200"), "kind": "transfer"}
    assert send(client, loan, "loan") == send(client, loan, "loan")
    assert client.get(f"/api/contacts/{ada['id']}").json()["receivable"] == "200.00"
    bill = shared_bill(bank, food, ada)
    first = send(client, bill, "bill")
    assert send(client, bill, "bill") == first and first["recorded"] == "expense-shared"
    assert owed(client, ada) == ("650.00", "0.00")
    gift = entry(bank, food, payee_contact=ada["id"])
    first = send(client, gift, "gift")
    assert send(client, gift, "gift") == first and first["recorded"] == "transaction"
    assert services(session).reports.trial_balance().balanced


def test_a_refused_entry_keeps_no_key(client, root_accounts):
    bank, food, _ = made(client, root_accounts)
    body = entry(bank, food)
    body["rows"][1]["amount"] = "20"
    refused = client.post("/api/entries", json=body, headers={"Idempotency-Key": "fix-me"})
    assert refused.status_code == 400
    assert send(client, entry(bank, food), "fix-me")["recorded"] == "transaction"


def test_a_deleted_entry_lets_go_of_its_key(client, root_accounts):
    bank, food, _ = made(client, root_accounts)
    first = send(client, entry(bank, food), "gone")
    assert client.delete(f"/api/transactions/{first['transaction_id']}").status_code == 204
    assert send(client, entry(bank, food), "gone")["transaction_id"] != first["transaction_id"]


def test_keys_are_each_contacts_own(client, root_accounts):
    bank, food, _ = made(client, root_accounts)
    send(client, entry(bank, food), "same-key")
    with signed_in_as(B_USER):
        assert client.post(
            "/api/entries", json=entry(bank, food), headers={"Idempotency-Key": "same-key"}
        ).status_code in (
            400,
            404,
        ), "B's key is B's own: it neither answers with A's entry nor can post on A's accounts"
