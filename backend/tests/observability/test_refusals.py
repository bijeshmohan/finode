"""A request that was refused says which rule refused it and which app asked, and never repeats what was sent."""

import json
import logging
from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from finode.auth.identity import require_authenticated_user
from finode.main import app
from tests.api.test_sync import Phone
from tests.books import post_account
from tests.conftest import TEST_USER_ID
from tests.mcputil import make_token, mcp_client, running_app
from tests.observability.test_crashes import Kept

SECRET = "Rao4512"


@pytest.fixture
def kept() -> Iterator[Kept]:
    handler = Kept()
    root = logging.getLogger()
    before = root.level
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    yield handler
    root.removeHandler(handler)
    root.setLevel(before)


def last(kept: Kept) -> dict:
    line = [x for x in kept.lines if x["logger"] == "finode.request"][-1]
    assert SECRET not in json.dumps(line)
    return line


def test_a_rule_that_refuses_is_told_by_its_place_in_the_code(client: TestClient, root_accounts, kept):
    account = {"name": SECRET, "parent_id": root_accounts["Assets"]}
    post_account(client, account)
    answer = post_account(client, account)
    assert answer.status_code == 400 and SECRET in answer.text, "the contact is told in words"
    line = last(kept)
    assert line["code.file.path"] == "finode/services/ledger/account.py"
    assert line["code.function.name"].startswith("AccountService.") and int(line["code.line.number"]) > 0
    assert line["error.type"] == "ValueError"


def test_a_route_that_refuses_by_itself_is_told_too(client: TestClient, kept):
    client.get(f"/api/accounts/{uuid4()}")
    line = last(kept)
    assert line["http.response.status_code"] == 404 and line["code.file.path"] == "finode/routers/accounts.py"


def test_a_sign_in_that_is_missing_is_told(client: TestClient, kept):
    del app.dependency_overrides[require_authenticated_user]
    assert client.get("/api/accounts/").headers["WWW-Authenticate"] == "Bearer"
    assert last(kept)["code.file.path"] == "finode/auth/identity.py"


@pytest.mark.parametrize(
    ("path", "body", "kind", "field"),
    [
        ("/api/accounts/", {"name": SECRET}, "missing", "body.type"),
        # The ids are keys here, so a key can be anything that was typed.
        ("/api/envelopes/fill", {"fills": {SECRET: "1"}}, "uuid_parsing", "body.fills"),
        ("/api/envelopes/fill", SECRET, "model_attributes_type", "body"),
    ],
)
def test_what_does_not_fit_is_told_by_its_field_and_kind(client: TestClient, kept, path, body, kind, field):
    answer = client.post(path, json=body)
    assert answer.status_code == 422 and answer.json()["detail"][0]["type"] == kind
    line = last(kept)
    assert (line["error.type"], line["refused.field"]) == (kind, field)


def test_an_address_no_route_answers_has_no_rule(client: TestClient, kept):
    client.get(f"/api/{SECRET}")
    assert not {"error.type", "code.file.path"} & set(last(kept))


def test_what_went_well_has_no_rule(client: TestClient, kept):
    client.get("/api/accounts/")
    assert not {"error.type", "code.file.path"} & set(last(kept))


def test_a_phones_change_that_is_refused_says_which_rule(client: TestClient, kept):
    phone = Phone(client)
    phone.pull()
    action = {"do": "move", "id": str(uuid4()), "move": {"to_envelope_id": str(uuid4()), "amount": "5"}}
    sent = client.post("/api/sync", json={"epoch": phone.epoch, "key": str(uuid4()), "action": action})
    assert sent.json()["status"] == "refused"
    line = last(kept)
    assert (line["outcome"], line["code.function.name"]) == ("refused", "PhoneService._make")


@pytest.mark.anyio
async def test_an_assistants_call_that_is_refused_says_which_rule(session, kept):
    secret = make_token(session, TEST_USER_ID)
    async with running_app(session), mcp_client(secret) as assistant:
        result = await assistant.call_tool("get_account", {"account": SECRET})
    assert result.is_error
    line = next(x for x in kept.lines if x.get("gen_ai.tool.name") == "get_account")
    assert line["outcome"] == "refused" and line["code.file.path"].startswith("finode/")
    assert SECRET not in json.dumps(kept.lines)


@pytest.mark.parametrize(
    ("said", "logged"),
    [
        ("ios/1.0.0 (12)", ("ios", "1.0.0 (12)")),
        ("android/1.0.0 (3)", ("android", "1.0.0 (3)")),
        ("web/index-B1x_2y3", ("web", "index-B1x_2y3")),
        ("curl/8", (None, None)),
        ("ios/", (None, None)),
        (f"ios/{SECRET}: paid", (None, None)),
        ("ios/" + "1" * 61, (None, None)),
        (None, (None, None)),
    ],
)
def test_the_app_that_asked_and_its_version(client: TestClient, kept, said, logged):
    client.get("/api/accounts/", headers={"X-Finode-Client": said} if said else {})
    line = last(kept)
    assert (line.get("client.app"), line.get("client.version")) == logged
