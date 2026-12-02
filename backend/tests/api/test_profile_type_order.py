"""Each person orders the account types; Accounts, the pickers and the assistants' list follow that order."""

import pytest

from tests.books import post_account
from tests.mcputil import make_token, mcp_client, payload, running_app

START = ["assets.cash", "liabilities.cards"]
MINE = ["liabilities.cards", "assets.cash"]


def order(client):
    return client.get("/api/profile/").json()["account_type_order"]


def test_a_new_profile_starts_in_the_starting_order(client):
    assert order(client) == START


def test_a_saved_order_shapes_accounts_and_the_pickers(client):
    post_account(client, {"name": "HDFC", "type": "assets.cash"})
    post_account(client, {"name": "Amex", "type": "liabilities.cards"})
    assert client.patch("/api/profile/", json={"account_type_order": MINE}).status_code == 200
    assert order(client) == MINE
    assert [k["type"] for k in client.get("/api/views/accounts").json()["kinds"]] == MINE
    titles = [g["title"] for g in client.get("/api/views/entry-form").json()["groups"]]
    assert titles[:2] == ["Credit", "Cash"]
    form = client.get("/api/views/account-form").json()
    assert [t["key"] for t in form["types"]] == MINE


def test_a_type_with_no_account_has_no_heading(client):
    post_account(client, {"name": "HDFC", "type": "assets.cash"})
    titles = [g["title"] for g in client.get("/api/views/entry-form").json()["groups"]]
    assert "Cash" in titles and "Credit" not in titles


@pytest.mark.parametrize(
    "bad",
    [
        ["assets.cash"],
        ["assets.cash", "assets.cash"],
        ["assets.cash", "liabilities.cards", "assets.investments"],
        ["assets.bank", "liabilities.cards"],
    ],
)
def test_an_order_that_is_not_the_types_once_each_is_refused(client, bad):
    response = client.patch("/api/profile/", json={"account_type_order": bad})
    assert response.status_code == 422, response.text  # a missing or repeated one is named; an unknown one is no type
    assert order(client) == START


@pytest.mark.anyio
async def test_the_assistants_list_follows_the_order(session, client):
    from tests.conftest import TEST_USER_ID

    post_account(client, {"name": "HDFC", "type": "assets.cash"})
    post_account(client, {"name": "Amex", "type": "liabilities.cards"})
    client.patch("/api/profile/", json={"account_type_order": MINE})
    async with running_app(session), mcp_client(make_token(session, TEST_USER_ID)) as c:
        listed = [
            a["path"] for a in payload(await c.call_tool("list_accounts", {}))["accounts"] if a.get("account_kind")
        ]
    assert listed == ["Liabilities:Credit:Amex", "Assets:Cash:HDFC"]
