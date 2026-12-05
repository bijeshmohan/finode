"""Shared bills between linked people: Ann sends a bill she shared with Bea; Bea accepts it into her own books with her
own category (and account, when she paid some), or declines it quietly. Nobody writes into the other's books."""

import pytest
from sqlmodel import select

from finode.config import settings
from finode.models.contact_link import ContactProposal
from tests.books import category, post_account
from tests.people.test_links import BEA, CAL, signed_in_as


def made(response, status=201):
    assert response.status_code == status, response.text
    return response.json() if response.content else None


@pytest.fixture
def pair(client):
    """Ann (signed in) and Bea, linked: Ann's contact `bea`, Bea's contact `ann`, each with a bank and a category."""
    client.patch("/api/profile/", json={"first_name": "Ann"})
    bea = made(client.post("/api/contacts/", json={"name": "Bea"}))
    bank = made(post_account(client, {"name": "HDFC", "type": "assets.cash", "balance": "5000"}))
    dining = category(client, "Dining")
    token = made(client.post(f"/api/contacts/{bea['id']}/invite"))["token"]
    with signed_in_as(BEA):
        client.patch("/api/profile/", json={"first_name": "Bea"})
        ann = made(client.post("/api/contacts/", json={"name": "Ann"}))
        made(client.post("/api/invites/accept", json={"token": token, "contact_id": ann["id"]}), 200)
        their_bank = made(post_account(client, {"name": "SBI", "type": "assets.cash", "balance": "3000"}))
        food = category(client, "Food")
    return {"bea": bea, "bank": bank, "dining": dining, "ann": ann, "their_bank": their_bank, "food": food}


def bill(client, pair, total="1200.00", bea_paid=None, people=None):
    body = {
        "description": "Dinner",
        "total_amount": total,
        "category_id": pair["dining"]["id"],
        "split_method": "equal",
        "participants": people or [{"is_self": True}, {"contact_id": pair["bea"]["id"]}],
        "payments": [{"account_id": pair["bank"]["id"], "amount": str(float(total) - float(bea_paid or 0))}],
    }
    if bea_paid:
        body["contributions"] = [{"contact_id": pair["bea"]["id"], "amount": bea_paid}]
    return made(client.post("/api/shared-expenses/", params={"confirm": True}, json=body))


def send(client, pair, entry):
    return client.post(f"/api/contacts/{pair['bea']['id']}/proposals", json={"transaction_id": entry["transaction_id"]})


def sheet(client, contact, entry):
    return client.get(f"/api/views/people/{contact['id']}/entries/{entry['transaction_id']}").json()


def owed(client, contact):
    found = client.get(f"/api/contacts/{contact['id']}").json()
    return float(found["receivable"]), float(found["payable"])


def test_a_bill_sent_and_accepted_lands_in_the_receivers_own_books(client, pair):
    entry = bill(client, pair)
    assert sheet(client, pair["bea"], entry)["send"] == "can_send"
    assert made(send(client, pair, entry))["state"] == "sent"
    assert sheet(client, pair["bea"], entry)["send"] == "sent"
    assert send(client, pair, entry).status_code == 409, "once per bill"
    with signed_in_as(BEA):
        before = client.get("/api/reports/trial-balance").json()
        assert before["balanced"]
        assert client.get("/api/views/people").json()["waiting"] == 1
        page = client.get(f"/api/views/people/{pair['ann']['id']}").json()
        [waiting] = page["waiting"]
        assert (waiting["from_name"], waiting["description"], float(waiting["share"]), float(waiting["owed"])) == (
            "Ann",
            "Dinner",
            600,
            600,
        )
        form = client.get("/api/views/proposal-form", params={"proposal_id": waiting["id"]}).json()
        assert [g["title"] for g in form["categories"]] == ["Expenses"] and form["accounts"] == []
        done = made(
            client.post(
                "/api/proposals/accept", json={"proposal_id": waiting["id"], "category_id": pair["food"]["id"]}
            ),
            200,
        )
        assert done["transaction_id"]
        assert owed(client, pair["ann"]) == (0, 600), "Bea owes Ann her share"
        spent = client.get("/api/budget/").json()["lines"]
        assert next(float(l["activity"]) for l in spent if l["name"] == "Food") == 600
        assert float(client.get(f"/api/accounts/{pair['their_bank']['id']}").json()["balance"]) == 3000
        assert client.get("/api/reports/trial-balance").json()["balanced"]
        assert client.get("/api/proposals").json() == []
        again = client.post(
            "/api/proposals/accept", json={"proposal_id": waiting["id"], "category_id": pair["food"]["id"]}
        )
        assert again.status_code == 404
    assert sheet(client, pair["bea"], entry)["send"] == "sent", "the sender is not told what happened"


def test_what_the_receiver_paid_comes_from_their_account(client, pair):
    entry = bill(client, pair, total="1000.00", bea_paid="800.00")
    made(send(client, pair, entry))
    with signed_in_as(BEA):
        [waiting] = client.get("/api/proposals").json()
        assert (float(waiting["paid"]), float(waiting["owed"])) == (800, -300), "Ann owes Bea 300"
        form = client.get("/api/views/proposal-form", params={"proposal_id": waiting["id"]}).json()
        assert [g["title"] for g in form["accounts"]] == ["Cash"]
        body = {"proposal_id": waiting["id"], "category_id": pair["food"]["id"]}
        needs = client.post("/api/proposals/accept", json=body)
        assert needs.status_code == 400 and "choose the account" in needs.json()["detail"]
        made(client.post("/api/proposals/accept", json={**body, "account_id": pair["their_bank"]["id"]}), 200)
        assert float(client.get(f"/api/accounts/{pair['their_bank']['id']}").json()["balance"]) == 2200
        assert owed(client, pair["ann"]) == (300, 0)
        assert client.get("/api/reports/trial-balance").json()["balanced"]


def test_only_the_person_it_was_sent_to_can_answer_it(client, pair):
    made(send(client, pair, bill(client, pair)))
    with signed_in_as(BEA):
        [waiting] = client.get("/api/proposals").json()
    with signed_in_as(CAL):
        assert client.get("/api/proposals").json() == []
        assert client.get("/api/views/proposal-form", params={"proposal_id": waiting["id"]}).status_code == 404
        assert client.post("/api/proposals/decline", json={"proposal_id": waiting["id"]}).status_code == 404
    assert client.post("/api/proposals/decline", json={"proposal_id": waiting["id"]}).status_code == 404, "nor Ann"
    with signed_in_as(BEA):
        assert len(client.get("/api/proposals").json()) == 1


def test_declining_is_quiet_and_records_nothing(client, pair, session):
    entry = bill(client, pair)
    made(send(client, pair, entry))
    with signed_in_as(BEA):
        [waiting] = client.get("/api/proposals").json()
        made(client.post("/api/proposals/decline", json={"proposal_id": waiting["id"]}), 204)
        assert client.get("/api/proposals").json() == []
        assert owed(client, pair["ann"]) == (0, 0)
    assert sheet(client, pair["bea"], entry)["send"] == "sent"
    assert session.exec(select(ContactProposal)).one().status == "declined"


def test_what_cannot_be_sent(client, pair, monkeypatch):
    carl = made(client.post("/api/contacts/", json={"name": "Carl"}))
    three = bill(
        client,
        pair,
        total="900.00",
        people=[{"is_self": True}, {"contact_id": pair["bea"]["id"]}, {"contact_id": carl["id"]}],
    )
    assert sheet(client, pair["bea"], three)["send"] is None
    refused = send(client, pair, three)
    assert refused.status_code == 400 and "with Bea alone" in refused.json()["detail"]
    alone = bill(client, pair, people=[{"is_self": True}, {"contact_id": carl["id"]}])
    not_linked = client.post(f"/api/contacts/{carl['id']}/proposals", json={"transaction_id": alone["transaction_id"]})
    assert not_linked.status_code == 400 and "not linked" in not_linked.json()["detail"]
    monkeypatch.setattr(settings, "max_proposals_per_day", 1)
    made(send(client, pair, bill(client, pair)))
    capped = send(client, pair, bill(client, pair))
    assert capped.status_code == 400 and "1 bills a day" in capped.json()["detail"]


def test_reversing_the_bill_or_unlinking_withdraws_it(client, pair):
    entry = bill(client, pair)
    made(send(client, pair, entry))
    reversed_ = client.post(f"/api/contacts/{pair['bea']['id']}/entries/{entry['transaction_id']}/reverse")
    assert reversed_.status_code == 204, reversed_.text
    with signed_in_as(BEA):
        assert client.get("/api/proposals").json() == []
    made(send(client, pair, bill(client, pair)))
    with signed_in_as(BEA):
        [waiting] = client.get("/api/proposals").json()
        made(client.post(f"/api/contacts/{pair['ann']['id']}/unlink", json={}), 200)
        assert client.get("/api/proposals").json() == []
        gone = client.post("/api/proposals/decline", json={"proposal_id": waiting["id"]})
        assert gone.status_code == 404
    assert client.get("/api/proposals").json() == [], "nothing was ever sent to Ann"


def test_editing_the_bill_withdraws_what_was_sent_and_it_can_be_sent_again(client, pair):
    from tests.api.test_api_entry_share import shared_bill

    saved = made(client.post("/api/entries", json=shared_bill(pair["bank"], pair["dining"], pair["bea"], "900")))
    entry = {"transaction_id": saved["transaction_id"]}
    made(send(client, pair, entry))
    changed = client.put(
        f"/api/entries/{saved['transaction_id']}", json=shared_bill(pair["bank"], pair["dining"], pair["bea"], "600")
    )
    assert changed.status_code == 200, changed.text
    with signed_in_as(BEA):
        assert client.get("/api/proposals").json() == [], "the old copy no longer says what the bill does"
    assert sheet(client, pair["bea"], entry)["send"] == "can_send"
    made(send(client, pair, entry))
    with signed_in_as(BEA):
        assert float(client.get("/api/proposals").json()[0]["total_amount"]) == 600
