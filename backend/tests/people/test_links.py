"""Contacts who use finode: one person invites from a contact, the other accepts and picks (or makes) their own contact
for them, and the two contacts are linked. Nothing in either ledger changes; declining is quiet; either may unlink,
and a block keeps them apart until it is lifted."""

from contextlib import contextmanager
from datetime import timedelta
from uuid import UUID

import pytest
from sqlmodel import select

from finode.auth.identity import CookieSession, CurrentUser, require_authenticated_user, require_cookie_session
from finode.config import settings
from finode.main import app
from finode.models.contact_link import ContactInvite, ContactLink
from tests.conftest import TEST_USER_ID
from tests.svc import report

BEA = UUID("00000000-0000-4000-8000-0000000000be")
CAL = UUID("00000000-0000-4000-8000-0000000000ca")


def as_user(user_id: UUID) -> None:
    user = CurrentUser(id=user_id, email=f"{user_id.hex[-2:]}@example.com", claims={})
    app.dependency_overrides[require_authenticated_user] = lambda: user
    app.dependency_overrides[require_cookie_session] = lambda: CookieSession(user=user, access_token="t")


@contextmanager
def signed_in_as(user_id: UUID):
    as_user(user_id)
    try:
        yield
    finally:
        as_user(TEST_USER_ID)


def person(client, name):
    made = client.post("/api/contacts/", json={"name": name})
    assert made.status_code == 201, made.text
    return made.json()


@pytest.fixture
def ann(client):
    """The signed-in person (Ann), with her name set and a contact for Bea."""
    client.patch("/api/profile/", json={"first_name": "Ann", "last_name": "Rao"})
    return person(client, "Bea")


@pytest.fixture
def bea(client):
    with signed_in_as(BEA):
        client.patch("/api/profile/", json={"first_name": "Bea"})
        return person(client, "Annie")


def invite(client, contact):
    made = client.post(f"/api/contacts/{contact['id']}/invite")
    assert made.status_code == 201, made.text
    return made.json()


def state(client, contact):
    return client.get(f"/api/contacts/{contact['id']}/link").json()["state"]


def books(client):
    return report(client, "trial-balance")


def test_an_invite_accepted_links_the_two_contacts(client, ann, bea):
    made = invite(client, ann)
    assert made["path"] == f"/invite/{made['token']}" and len(made["token"]) >= 40
    assert state(client, ann) == "invited"
    before = books(client)
    with signed_in_as(BEA):
        seen = client.post("/api/invites/open", json={"token": made["token"]})
        assert seen.status_code == 200, seen.text
        assert seen.json()["inviter_name"] == "Ann Rao"
        assert [p["name"] for p in seen.json()["people"]] == ["Annie"]
        done = client.post("/api/invites/accept", json={"token": made["token"], "contact_id": bea["id"]})
        assert done.status_code == 200, done.text
        assert state(client, bea) == "linked"
        assert client.get(f"/api/views/people/{bea['id']}").json()["link"]["state"] == "linked"
        assert client.post("/api/invites/open", json={"token": made["token"]}).status_code == 404, "used once"
    assert state(client, ann) == "linked"
    assert books(client) == before, "linking changes nothing in the books"


def test_accepting_can_make_a_new_contact(client, ann, session):
    made = invite(client, ann)
    with signed_in_as(CAL):
        client.patch("/api/profile/", json={"first_name": "Cal"})
        done = client.post("/api/invites/accept", json={"token": made["token"], "name": "Ann from work"})
        assert done.status_code == 200, done.text
        assert [c["name"] for c in client.get("/api/contacts/").json()] == ["Ann from work"]
    sides = session.exec(select(ContactLink)).all()
    assert {s.user_id for s in sides} == {TEST_USER_ID, CAL} and len({s.link_id for s in sides}) == 1


def test_what_an_invite_will_not_do(client, ann, bea, session):
    assert client.post("/api/invites/open", json={"token": "nope"}).status_code == 404
    made = invite(client, ann)
    own = client.post("/api/invites/open", json={"token": made["token"]})
    assert own.status_code == 400 and "your own invite" in own.json()["detail"]
    with signed_in_as(BEA):
        both = client.post("/api/invites/accept", json={"token": made["token"], "contact_id": bea["id"], "name": "X"})
        assert both.status_code == 422
    # a new invite replaces the open one
    again = invite(client, ann)
    with signed_in_as(BEA):
        assert client.post("/api/invites/open", json={"token": made["token"]}).status_code == 404
        assert client.post("/api/invites/open", json={"token": again["token"]}).status_code == 200
    # one that ran out no longer opens
    for row in session.exec(select(ContactInvite)).all():
        row.expires_at = row.created - timedelta(seconds=1)
        session.add(row)
    session.commit()
    with signed_in_as(BEA):
        assert client.post("/api/invites/open", json={"token": again["token"]}).status_code == 404
    assert state(client, ann) == "none"


def test_an_invite_needs_your_name_and_respects_the_daily_cap(client, monkeypatch):
    bea = person(client, "Bea")
    nameless = client.post(f"/api/contacts/{bea['id']}/invite")
    assert nameless.status_code == 400 and "add your name" in nameless.json()["detail"]
    client.patch("/api/profile/", json={"first_name": "Ann"})
    monkeypatch.setattr(settings, "max_invites_per_day", 2)
    invite(client, bea)
    invite(client, bea)
    third = client.post(f"/api/contacts/{bea['id']}/invite")
    assert third.status_code == 400 and "2 invites a day" in third.json()["detail"]


def test_declining_is_quiet(client, ann, bea):
    made = invite(client, ann)
    with signed_in_as(BEA):
        assert client.post("/api/invites/decline", json={"token": made["token"]}).status_code == 204
        assert client.post("/api/invites/open", json={"token": made["token"]}).status_code == 404
    assert state(client, ann) == "invited", "the sender is not told"


def test_linking_twice_is_refused(client, ann, bea):
    made = invite(client, ann)
    with signed_in_as(BEA):
        client.post("/api/invites/accept", json={"token": made["token"], "contact_id": bea["id"]})
    other = person(client, "Bea again")
    second = invite(client, other)
    with signed_in_as(BEA):
        twice = client.post("/api/invites/accept", json={"token": second["token"], "name": "Ann 2"})
        assert twice.status_code == 409 and "linked with Ann Rao already" in twice.json()["detail"]
    again = client.post(f"/api/contacts/{ann['id']}/invite")
    assert again.status_code == 409


def test_unlinking_ends_it_for_both_and_a_block_keeps_them_apart(client, ann, bea):
    made = invite(client, ann)
    with signed_in_as(BEA):
        client.post("/api/invites/accept", json={"token": made["token"], "contact_id": bea["id"]})
        ended = client.post(f"/api/contacts/{bea['id']}/unlink", json={"block": True})
        assert ended.status_code == 200 and ended.json()["state"] == "blocked"
    assert state(client, ann) == "none"
    blocked = invite(client, ann)
    with signed_in_as(BEA):
        assert client.post("/api/invites/open", json={"token": blocked["token"]}).status_code == 404
        refused = client.post(f"/api/contacts/{bea['id']}/invite")
        assert refused.status_code == 409 and "lift the block" in refused.json()["detail"]
        lifted = client.post(f"/api/contacts/{bea['id']}/unblock")
        assert lifted.status_code == 200 and lifted.json()["state"] == "none"
        assert client.post("/api/invites/open", json={"token": blocked["token"]}).status_code == 200
    assert client.post(f"/api/contacts/{ann['id']}/unlink", json={}).status_code == 400, "not linked"


def test_erasing_ends_the_link_and_deleting_a_contact_takes_its_invite(client, ann, bea):
    made = invite(client, ann)
    with signed_in_as(BEA):
        client.post("/api/invites/accept", json={"token": made["token"], "contact_id": bea["id"]})
        assert client.post("/api/erase", json={"confirm": "be@example.com"}).status_code == 204
    assert state(client, ann) == "none", "Bea's side is gone, so the link is"
    # Ann can link Bea again, with a new contact of Bea's
    again = invite(client, ann)
    with signed_in_as(BEA):
        assert client.post("/api/invites/accept", json={"token": again["token"], "name": "Ann"}).status_code == 200
    assert state(client, ann) == "linked"
    spare = person(client, "Dee")
    invite(client, spare)
    gone = client.delete(f"/api/contacts/{spare['id']}")
    assert gone.status_code == 200 and gone.json()["outcome"] == "deleted"
    removed = client.delete(f"/api/contacts/{ann['id']}")
    assert removed.status_code == 200
    with signed_in_as(BEA):
        assert [c for c in client.get("/api/contacts/").json() if c["name"] == "Ann"]
        ann_there = next(c for c in client.get("/api/contacts/").json() if c["name"] == "Ann")
        assert state(client, ann_there) == "none", "deleting a contact ends its link for both"
