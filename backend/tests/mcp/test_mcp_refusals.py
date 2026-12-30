"""What an assistant is told when it names a place that is not one, or asks for what cannot be: each answer says what to
do instead, since the assistant reads it and tries again. Also merging accounts, and the few things a good call leaves out."""

from datetime import date
from types import SimpleNamespace

import pytest

from finode.mcp_server import context, tools
from finode.mcp_server.accounts import AccountIndex
from finode.services.ledger.account import AccountService
from tests.books import category, new_envelope
from tests.conftest import TEST_USER_ID
from tests.mcputil import ToolFailed, make_token, mcp_client, payload, running_app

pytestmark = pytest.mark.anyio


async def call(client, tool, /, **arguments):
    return payload(await client.call_tool(tool, arguments))


@pytest.fixture
def books(client, root_accounts):
    def account(name: str, type: str, **extra: object) -> dict:
        response = client.post("/api/accounts/", json={"name": name, "type": type, **extra})
        assert response.status_code == 201, response.text
        return response.json()

    made = {
        "bank": account("HDFC", "assets.cash", balance="1000"),
        "card": account("HDFC", "liabilities.cards", statement_day=5, due_day=25),
        "wallet": account("Wallet", "assets.cash", balance="50"),
        "food": account("Food", "assets.cash"),
        "spending": category(client, "Food"),
        "gifts": category(client, "Gifts"),
        "gifts_in": category(client, "Gifts", kind="income"),
        "salary": category(client, "Salary", kind="income"),
        "old": category(client, "Old"),
        "envelope": new_envelope(client, "Shop"),
        "shut": new_envelope(client, "Shut"),
    }
    assert client.post(f"/api/categories/{made['old']['id']}/close").status_code == 200
    assert client.post(f"/api/envelopes/{made['shut']['id']}/close").status_code == 200
    return made


@pytest.fixture
async def assistant(session, books):
    async with running_app(session), mcp_client(make_token(session, TEST_USER_ID, scope="manage")) as c:
        yield c


PAID = {"amount": "10", "from_account": "Assets:Cash:HDFC"}


async def test_a_place_that_is_not_one_is_explained(assistant):
    for tool, sent, said in (
        ("get_account", {"account": " "}, "an account is required"),
        ("get_account", {"account": "HDFC"}, "matches 2 accounts: .*Use the full path"),
        ("record_transaction", {**PAID, "from_account": "HDFC", "to_account": "Food"}, "matches 2 accounts"),
        ("record_transaction", {**PAID, "to_account": "Food"}, "matches 2 places: .*Use the full path"),
        ("record_transaction", {**PAID, "to_account": "Gifts"}, "matches 2 categories: .*Use the full path"),
        ("record_transaction", {**PAID, "to_account": "Assets:Nowhere"}, "nothing matches 'Assets:Nowhere'"),
        ("record_transaction", {**PAID, "to_account": "Old"}, "'Old' is closed"),
        ("record_transaction", {**PAID, "to_account": "Liabilities:Nowhere:Else"}, "nothing matches"),
        ("record_transaction", {**PAID, "to_account": "Assets:Cash"}, "has sub-accounts"),
        ("update_category", {"category": " ", "name": "x"}, "a category is required"),
        ("update_category", {"category": "Salary"}, "nothing to change"),
        ("search_transactions", {"account": "Nowhere"}, "no account matches"),
    ):
        with pytest.raises(ToolFailed, match=said):
            await call(assistant, tool, **sent)


async def test_what_cannot_be_asked_is_explained(assistant):
    entry = (await call(assistant, "record_transaction", **PAID, to_account="Expenses:Food"))["recorded"]
    row = {"account": "Assets:Cash:HDFC", "side": "credit", "amount": "1"}
    for tool, sent, said in (
        ("record_split", {"postings": [row, {"side": "debit", "amount": "1"}]}, "needs an account or a category"),
        ("record_transactions", {"entries": [{**PAID, "postings": [row, row]}]}, "not both"),
        ("update_transaction", {"transaction_id": entry["id"], "tags": ["a"], "add_tags": ["b"]}, "not both"),
        ("get_envelopes", {"as_of": "soon"}, "'soon' is not a day"),
        ("fill_envelope", {"envelope": "Shut", "amount": "1"}, "is closed: reopen it"),
        (
            "set_envelope_split",
            {"transaction_id": entry["id"], "envelopes": [{"envelope": "Credit Dues", "amount": "1"}]},
            "finode's own",
        ),
    ):
        with pytest.raises(ToolFailed, match=said):
            await call(assistant, tool, **sent)


async def test_a_category_of_one_kind_is_found_by_its_name(assistant):
    """Gifts are given and got: with no kind said it is the Expense one, and Salary, which is only earned, is found too."""
    rows = [
        {"account": "Assets:Cash:HDFC", "side": "credit", "amount": "5"},
        {"category": "Gifts", "side": "debit", "amount": "5"},
    ]
    assert "Expenses:Gifts" in str(await call(assistant, "record_split", postings=rows))
    rows = [{**rows[0], "side": "debit"}, {"category": "Salary", "side": "credit", "amount": "5"}]
    assert "Income:Salary" in str(await call(assistant, "record_split", postings=rows))


async def test_an_entry_is_changed_whole(assistant):
    entry = (await call(assistant, "record_transaction", **PAID, to_account="Expenses:Food"))["recorded"]
    changed = await call(
        assistant,
        "update_transaction",
        transaction_id=entry["id"],
        date="2026-10-01",
        envelopes=[{"envelope": "Shop", "amount": "4"}],
    )
    assert changed["updated"]["date"] == "2026-10-01"
    found = await call(assistant, "get_transaction", transaction_id=entry["id"])
    assert "Shop" in str(found["envelope_split"])
    moved = await call(assistant, "record_transaction", **PAID, to_account="Wallet")
    assert "envelope_split" not in await call(assistant, "get_transaction", transaction_id=moved["recorded"]["id"])


async def test_a_dry_run_says_what_is_there_already(assistant):
    sent = {**PAID, "to_account": "Expenses:Food", "source": "upi", "external_id": "9"}
    made = await call(assistant, "record_transaction", **sent)
    again = await call(assistant, "record_transaction", **sent, dry_run=True)
    assert again["already_recorded"] == made["recorded"]["id"]


async def test_two_accounts_become_one(assistant, client, books):
    said = await call(assistant, "merge_accounts", from_account="Wallet", into_account="Assets:Cash:HDFC", dry_run=True)
    assert (said["merged"], said["balance_moved"], said["entries_moved"]) == (False, "50.00", 1)
    assert "into_id" not in said and client.get(f"/api/accounts/{books['wallet']['id']}").status_code == 200
    done = await call(assistant, "merge_accounts", from_account="Wallet", into_account="Assets:Cash:HDFC")
    assert done["merged"] and done["into_id"] == books["bank"]["id"]
    assert client.get(f"/api/accounts/{books['wallet']['id']}").status_code == 404
    assert client.get(f"/api/accounts/{books['bank']['id']}").json()["balance"] == "1050.00"


async def test_a_cards_bill_can_be_rounded(assistant, books):
    changed = await call(assistant, "update_account", account="Liabilities:Credit:HDFC", bill_rounding="nearest")
    assert changed["updated"]["id"] == books["card"]["id"]


async def test_an_account_that_goes_between_two_questions(assistant, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(AccountService, "check_balance", lambda *_: None)
    monkeypatch.setattr(AccountService, "bill", lambda *_: None)
    with pytest.raises(ToolFailed, match="account not found"):
        await call(assistant, "check_balance", account="Wallet", statement_balance="1")
    with pytest.raises(ToolFailed, match="account not found"):
        await call(assistant, "get_card_bill", account="Liabilities:Credit:HDFC")


async def test_an_entry_that_goes_between_two_questions(assistant, monkeypatch: pytest.MonkeyPatch):
    entry = (await call(assistant, "record_transaction", **PAID, to_account="Expenses:Food"))["recorded"]
    monkeypatch.setattr("finode.services.ledger.transaction.TransactionService.update", lambda *_: None)
    with pytest.raises(ToolFailed, match="transaction not found"):
        await call(assistant, "update_transaction", transaction_id=entry["id"], payee="x")


async def test_a_missing_key_is_an_answer_too():
    @tools._tool_errors
    def lost(*names: str) -> None:
        raise KeyError(*names)

    with pytest.raises(tools.ToolError, match="no such thing"):
        lost("no such thing")
    with pytest.raises(tools.ToolError, match="not found"):
        lost()


async def test_a_month_is_reviewed_on_request():
    assert "the month 2026-10" in tools.monthly_review("2026-10")
    assert "this month so far" in tools.monthly_review()


async def test_nobody_is_served_without_a_token():
    assert context.current_owner.get() is None
    with pytest.raises(PermissionError), context.services():
        pass


async def test_a_closed_twin_is_not_the_one_meant():
    """Two accounts of one name, one of them closed: the open one is found without its full path."""

    def account(n: int, name: str, parent: int | None, closed: date | None = None) -> SimpleNamespace:
        return SimpleNamespace(
            id=n, name=name, parent_id=parent, closed_on=closed, type=None, system_key=None, contact_id=None
        )

    rows = [account(1, "Assets", None), account(2, "Liabilities", None)]
    rows += [account(3, "HDFC", 1), account(4, "HDFC", 2, date(2026, 1, 1))]
    assert AccountIndex(rows).find("HDFC").account.id == 3
