"""The MCP tools, called over HTTP through /mcp like a real assistant would."""

from datetime import date, timedelta

import pytest

from tests.books import leg, post_account
from tests.conftest import TEST_USER_ID
from tests.mcputil import ToolFailed, make_token, mcp_client, payload, running_app

pytestmark = pytest.mark.anyio

TODAY = date.today()


def make(client, name, parent, **extra):
    body = {"name": name, "parent_id": parent, **extra}
    response = post_account(client, body)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def books(client, root_accounts):
    """A small set of books: a bank with money, a card, three spending categories, salary."""
    bank_group = make(client, "Bank", root_accounts["Assets"])
    hdfc = make(client, "HDFC", bank_group["id"], balance="10000")
    card = make(client, "Card", root_accounts["Liabilities"])
    food = make(client, "Food", root_accounts["Expenses"])
    groceries = make(client, "Groceries", food["id"])
    make(client, "Travel", root_accounts["Expenses"])
    travel_food = make(client, "Travel food", root_accounts["Expenses"])
    salary = make(client, "Salary", root_accounts["Income"])
    return {
        "hdfc": hdfc,
        "card": card,
        "food": food,
        "groceries": groceries,
        "travel_food": travel_food,
        "salary": salary,
        "bank": bank_group,
    }


async def call(client, tool, /, **arguments):
    return payload(await client.call_tool(tool, arguments))


@pytest.fixture
def secret(session):
    return make_token(session, TEST_USER_ID, name="Claude")


# ---- reading ---------------------------------------------------------------------------------------


async def test_overview_and_accounts(session, books, secret):
    async with running_app(session), mcp_client(secret) as c:
        overview = await call(c, "get_overview")
        assert overview["currency"] == "INR" and overview["cash_on_hand"] == "10000.00"
        assert "net_worth" not in overview
        accounts = await call(c, "list_accounts")
        paths = {a["path"]: a for a in accounts["accounts"]}
        assert paths["Assets:Cash:HDFC"]["balance"] == "10000.00"
        assert paths["Assets:Cash"]["can_post"] is False, "a type's parent only holds accounts"
        assert paths["Assets:Cash:HDFC"]["account_kind"] == "Cash"
        assert "Expenses:Food" not in paths, "categories are listed by list_categories, not here"
        assert "holds" not in paths["Assets:Cash:HDFC"] and accounts["currency"] == "INR"
        only = await call(c, "list_accounts", type="Income")
        assert [a["path"] for a in only["accounts"]] == ["Income"]


async def test_record_by_short_names_and_read_it_back(session, client, books, secret):
    async with running_app(session), mcp_client(secret) as c:
        recorded = (
            await call(
                c, "record_transaction", amount="450", from_account="HDFC", to_account="Groceries", payee="DMart"
            )
        )["recorded"]
        assert recorded["total"] == "450.00" and recorded["payee"] == "DMart"
        assert {(p["account"], p["side"]) for p in recorded["postings"]} == {
            ("Expenses:Groceries", "debit"),
            ("Assets:Cash:HDFC", "credit"),
        }
        assert recorded["created_via"] == "assistant (Claude)"
        account = await call(c, "get_account", account="Assets:Cash:HDFC")
        assert account["balance"] == "9550.00" and account["recent"][0]["payee"] == "DMart"

    stored = client.get(f"/api/transactions/{recorded['id']}").json()
    assert stored["created_via"] == "mcp:Claude" and stored["updated_via"] == "mcp:Claude"


async def test_ambiguous_and_unknown_accounts_are_explained(session, books, secret):
    async with running_app(session), mcp_client(secret) as c:
        with pytest.raises(ToolFailed, match="Did you mean .*Groceries"):
            await call(c, "record_transaction", amount="10", from_account="HDFC", to_account="Grocries")
        # the full path, the end of one and other separators all work
        for name in ("Expenses:Travel food", "Travel food", "expenses › travel food", "Expense:Food"):
            await call(c, "record_transaction", amount="1", from_account="HDFC", to_account=name)


async def test_ledger_rules_still_apply(session, books, secret):
    async with running_app(session), mcp_client(secret) as c:
        with pytest.raises(ToolFailed, match="top-level"):
            await call(c, "record_transaction", amount="10", from_account="Assets", to_account="Groceries")
        with pytest.raises(ToolFailed, match="name a category instead of plain Expenses"):
            await call(c, "record_transaction", amount="10", from_account="HDFC", to_account="Expenses")
        with pytest.raises(ToolFailed, match="must differ"):
            await call(c, "record_transaction", amount="10", from_account="HDFC", to_account="HDFC")
        with pytest.raises(ToolFailed, match="balance"):
            await call(
                c,
                "record_split",
                postings=[
                    {"account": "Groceries", "side": "debit", "amount": "100"},
                    {"account": "HDFC", "side": "credit", "amount": "90"},
                ],
            )
        with pytest.raises(ToolFailed):
            await call(c, "record_transaction", amount="-5", from_account="HDFC", to_account="Groceries")


async def test_amounts_respect_the_currencys_decimals(session, books, secret):
    async with running_app(session), mcp_client(secret) as c:
        with pytest.raises(ToolFailed, match="at most 2 decimal places"):
            await call(c, "record_transaction", amount="10.005", from_account="HDFC", to_account="Groceries")


async def test_the_removed_tools_and_arguments_are_gone(session, books, secret):
    async with running_app(session), mcp_client(secret) as c:
        names = {t.name for t in (await c.list_tools()).tools}
        assert "get_prices" not in names and "set_price" not in names
        recorded = (await call(c, "record_transaction", amount="10", from_account="HDFC", to_account="Groceries"))[
            "recorded"
        ]
        assert "currency" not in recorded and all(
            {"account", "account_id", "side", "amount"}
            <= set(p)
            <= {"account", "account_id", "side", "amount", "category", "category_id"}
            for p in recorded["postings"]
        )


async def test_split_update_and_delete(session, client, books, secret):
    async with running_app(session), mcp_client(secret) as c:
        split = (
            await call(
                c,
                "record_split",
                payee="Supermarket",
                date=(TODAY - timedelta(days=1)).isoformat(),
                postings=[
                    {"account": "Groceries", "side": "debit", "amount": "300"},
                    {"account": "Expenses:Travel food", "side": "debit", "amount": "200"},
                    {"account": "Card", "side": "credit", "amount": "500"},
                ],
            )
        )["recorded"]
        assert split["total"] == "500.00" and len(split["postings"]) == 3

        updated = (await call(c, "update_transaction", transaction_id=split["id"], payee="BigBasket", note=""))[
            "updated"
        ]
        assert updated["payee"] == "BigBasket" and len(updated["postings"]) == 3, "postings are kept"
        updated = (
            await call(
                c,
                "update_transaction",
                transaction_id=split["id"],
                postings=[
                    {"account": "Groceries", "side": "debit", "amount": "550"},
                    {"account": "Card", "side": "credit", "amount": "550"},
                ],
            )
        )["updated"]
        assert updated["total"] == "550.00" and len(updated["postings"]) == 2
        with pytest.raises(ToolFailed, match="nothing to change"):
            await call(c, "update_transaction", transaction_id=split["id"])
        with pytest.raises(ToolFailed, match="not a transaction id"):
            await call(c, "update_transaction", transaction_id="abc", payee="x")

        deleted = (await call(c, "delete_transaction", transaction_id=split["id"]))["deleted"]
        assert deleted["payee"] == "BigBasket"
        with pytest.raises(ToolFailed, match="not found"):
            await call(c, "delete_transaction", transaction_id=split["id"])
    assert client.get(f"/api/transactions/{split['id']}").status_code == 404


async def test_editing_a_web_entry_marks_who_changed_it(session, client, books, secret):
    created = client.post(
        "/api/entries",
        json={
            "kind": "expense",
            "payee": "Shop",
            "rows": [
                {"choice": books["groceries"]["id"], "side": "debit", "amount": "120"},
                {"choice": books["hdfc"]["id"], "side": "credit", "amount": "120"},
            ],
        },
    )
    assert created.status_code == 201, created.text
    transaction_id = created.json()["transaction_id"]
    async with running_app(session), mcp_client(secret) as c:
        updated = (await call(c, "update_transaction", transaction_id=transaction_id, note="eggs"))["updated"]
    assert updated["created_via"] == "web" and updated["updated_via"] == "assistant (Claude)", "made in the app"
    sheet = client.get(f"/api/views/transactions/{transaction_id}").json()
    assert (sheet["added_by"], sheet["changed_by"]) == ("the app", "Claude")


async def test_search_filters(session, books, secret):
    async with running_app(session), mcp_client(secret) as c:
        for amount, payee, to in (
            ("100", "DMart", "Groceries"),
            ("2500", "Airline", "Travel food"),
            ("40", "Tea stall", "Groceries"),
        ):
            await call(c, "record_transaction", amount=amount, from_account="HDFC", to_account=to, payee=payee)
        found = await call(c, "search_transactions", text_contains="dmart")
        assert [t["payee"] for t in found["transactions"]] == ["DMart"]
        found = await call(c, "search_transactions", min_amount="50", max_amount="1000", account="Expenses")
        assert [t["payee"] for t in found["transactions"]] == ["DMart"]
        found = await call(c, "search_transactions", account="Groceries")
        assert {t["payee"] for t in found["transactions"]} == {"DMart", "Tea stall"}
        limited = await call(c, "search_transactions", limit=2)
        assert len(limited["transactions"]) == 2 and limited["truncated"] is True
        one = await call(c, "get_transaction", transaction_id=limited["transactions"][0]["id"])
        assert one["id"] == limited["transactions"][0]["id"]


async def test_spending_breakdown(session, books, secret):
    async with running_app(session), mcp_client(secret) as c:
        await call(c, "record_transaction", amount="100", from_account="HDFC", to_account="Groceries")
        await call(c, "record_transaction", amount="30", from_account="HDFC", to_account="Expenses:Food")
        await call(c, "record_transaction", amount="500", from_account="HDFC", to_account="Travel food")
        await call(c, "record_transaction", amount="5000", from_account="Salary", to_account="HDFC")
        top = await call(c, "spending_breakdown")
        assert top["total"] == "630.00"
        assert top["by_category"] == [
            {"category": "Travel food", "amount": "500.00"},
            {"category": "Groceries", "amount": "100.00"},
            {"category": "Food", "amount": "30.00"},
        ]
        income = await call(c, "spending_breakdown", kind="income")
        assert income["by_category"] == [{"category": "Salary", "amount": "5000.00"}]
        last_year = await call(c, "spending_breakdown", date_from="2020-01-01", date_to="2020-12-31")
        assert last_year["total"] == "0.00" and last_year["by_category"] == []


async def test_create_account(session, client, books, secret):
    async with running_app(session), mcp_client(secret) as c:
        created = (await call(c, "create_account", name="Savings", kind="Cash", opening_balance="10"))["created"]
        assert {k: v for k, v in created.items() if k != "id"} == {
            "path": "Assets:Cash:Savings",
            "balance": "10.00",
        }
        with pytest.raises(ToolFailed, match="already has an account named 'Savings'"):
            await call(c, "create_account", name="savings", kind="Cash")
        card = (await call(c, "create_account", name="Pluxee", kind="Credit"))["created"]
        assert card["path"] == "Liabilities:Credit:Pluxee"
        with pytest.raises(ToolFailed):
            await call(c, "create_account", name="Fund", kind="Investments")


async def test_a_reserve_is_outside_the_budget_and_money_into_it_needs_a_category(session, client, books, secret):
    from tests.books import category

    category(client, "SIP")
    category(client, "Redeemed", kind="earning")
    async with running_app(session), mcp_client(secret) as c:
        fund = (await call(c, "create_account", name="Axis fund", kind="Reserve"))["created"]
        assert fund["path"] == "Assets:Reserve:Axis fund"
        epf = (await call(c, "create_account", name="EPF", kind="Investment"))["created"]
        assert epf["path"] == "Assets:Reserve:EPF", "the type's old name still works"
        loan = (await call(c, "create_account", name="Home loan", kind="Loan"))["created"]
        assert loan["path"] == "Liabilities:Loan:Home loan"
        waits = await call(c, "record_transaction", amount="100", from_account="HDFC", to_account="Axis fund")
        assert any(p.get("category") == "Uncategorised" for p in waits["recorded"]["postings"]), waits
        await call(c, "record_transaction", amount="100", from_account="HDFC", to_account="Axis fund", category="SIP")
        await call(
            c, "record_transaction", amount="40", from_account="Axis fund", to_account="HDFC", category="Redeemed"
        )
        await call(c, "record_transaction", amount="10", from_account="Axis fund", to_account="Home loan")
        # Interest added to the loan stays outside the budget: it needs no category, and the budget does not count it.
        interest = await call(c, "record_transaction", amount="750", from_account="Home loan", to_account="Expenses")
        assert interest["recorded"]["postings"][0].get("category") is None, interest
        category(client, "Interest")
        with pytest.raises(ToolFailed, match="takes no category"):
            await call(c, "record_transaction", amount="750", from_account="Home loan", to_account="Interest")
        with pytest.raises(ToolFailed, match="name a category instead of plain Expenses"):
            await call(c, "record_transaction", amount="5", from_account="HDFC", to_account="Expenses")


async def test_accounts_cannot_be_deleted_and_prompts_exist(session, secret):
    async with running_app(session), mcp_client(secret) as c:
        names = {t.name for t in (await c.list_tools()).tools}
        assert "delete_transaction" in names
        assert not any("account" in n and n.startswith(("delete", "remove")) for n in names), (
            "accounts are never deleted"
        )
        tools = {t.name: t for t in (await c.list_tools()).tools}
        assert tools["delete_transaction"].annotations.destructive_hint is True
        assert tools["get_overview"].annotations.read_only_hint is True
        assert tools["record_transaction"].annotations.read_only_hint is False
        prompts = {p.name for p in (await c.list_prompts()).prompts}
        assert "monthly_review" in prompts


# ---- recurring transactions -------------------------------------------------------------------------------


@pytest.mark.anyio
async def test_assistants_can_list_create_and_stop_recurring_transactions(session, root_accounts, client):
    post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"], "balance": "5000"})
    post_account(client, {"name": "Rent", "parent_id": root_accounts["Expenses"]})
    async with running_app(session), mcp_client(make_token(session, TEST_USER_ID)) as c:
        assert payload(await c.call_tool("list_recurring", {}))["recurring"] == []
        made = payload(
            await c.call_tool(
                "create_recurring",
                {
                    "amount": "1500",
                    "from_account": "Bank",
                    "to_account": "Rent",
                    "payee": "Landlord",
                    "start_date": "2999-01-01",
                    "tags": ["#Rent", "home"],
                },
            )
        )["created"]
        assert made["from"] == "Assets:Cash:Bank" and made["to"] == "Expenses:Rent" and made["next_due"] == "2999-01-01"
        assert made["tags"] == ["rent", "home"]
        listed = payload(await c.call_tool("list_recurring", {}))["recurring"]
        assert listed[0]["id"] == made["id"] and listed[0]["every"] == "monthly" and listed[0]["status"] == "active"
        assert listed[0]["tags"] == ["rent", "home"]
        with pytest.raises(ToolFailed, match="differ"):
            payload(
                await c.call_tool("create_recurring", {"amount": "1", "from_account": "Bank", "to_account": "Bank"})
            )
        assert payload(await c.call_tool("stop_recurring", {"recurring_id": made["id"]}))["paused"] == made["id"]
        assert payload(await c.call_tool("list_recurring", {}))["recurring"][0]["status"] == "paused or ended"
        with pytest.raises(ToolFailed, match="not a recurring transaction id"):
            payload(await c.call_tool("stop_recurring", {"recurring_id": "nope"}))
        with pytest.raises(ToolFailed, match="no recurring transaction"):
            payload(await c.call_tool("stop_recurring", {"recurring_id": "00000000-0000-4000-8000-0000000000aa"}))


@pytest.mark.anyio
async def test_read_only_assistants_can_list_but_not_create_recurring(session, root_accounts):
    secret = make_token(session, TEST_USER_ID, scope="read")
    async with running_app(session), mcp_client(secret) as c:
        assert payload(await c.call_tool("list_recurring", {}))["recurring"] == []
        with pytest.raises(ToolFailed, match="read-only"):
            payload(await c.call_tool("create_recurring", {"amount": "1", "from_account": "a", "to_account": "b"}))
        with pytest.raises(ToolFailed, match="read-only"):
            payload(await c.call_tool("stop_recurring", {"recurring_id": "x"}))


@pytest.mark.anyio
async def test_assistants_can_check_the_books(session, root_accounts, client):
    post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"], "balance": "250"})
    async with running_app(session), mcp_client(make_token(session, TEST_USER_ID, scope="read")) as c:
        result = payload(await c.call_tool("check_books", {}))
        assert result["balanced"] and result["problems"] == []
        assert (result["currency"], result["total_debit"], result["total_credit"]) == ("INR", "250.00", "250.00")
        assert {a["account"] for a in result["accounts"]} == {"Assets:Cash:Bank", "Equity:Opening Balances"}
        with pytest.raises(ToolFailed, match="YYYY-MM-DD"):
            payload(await c.call_tool("check_books", {"as_of": "yesterday"}))


@pytest.mark.anyio
async def test_assistants_can_read_and_plan_the_budget(session, root_accounts, client):
    post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"], "balance": "1000"})
    post_account(client, {"name": "Food", "parent_id": root_accounts["Expenses"]})
    post_account(client, {"name": "Rent", "parent_id": root_accounts["Expenses"]})
    async with running_app(session), mcp_client(make_token(session, TEST_USER_ID)) as c:
        start = payload(await c.call_tool("get_budget", {}))
        assert start["ready_to_assign"] == "1000.00" and start["budget_accounts"] == ["Assets:Cash:Bank"]
        assert [x["category"] for x in start["categories"]] == ["Food", "Rent"]

        after = payload(await c.call_tool("assign_to_category", {"category": "Food", "amount": "300"}))
        assert after["ready_to_assign"] == "700.00"
        assert after["categories"][0]["assigned"] == "300.00" and after["categories"][0]["available"] == "300.00"

        moved = payload(
            await c.call_tool("move_budget_money", {"from_category": "Food", "to_category": "Rent", "amount": "120"})
        )
        assert [x["available"] for x in moved["categories"]] == ["180.00", "120.00"]
        assert moved["ready_to_assign"] == "700.00"

        with pytest.raises(ToolFailed, match="only 180.00 is available"):
            payload(
                await c.call_tool(
                    "move_budget_money", {"from_category": "Food", "to_category": "Rent", "amount": "500"}
                )
            )
        with pytest.raises(ToolFailed, match="no category matches"):
            payload(await c.call_tool("assign_to_category", {"category": "Bank", "amount": "5"}))
        with pytest.raises(ToolFailed, match="YYYY-MM"):
            payload(await c.call_tool("get_budget", {"month": "last"}))
        assert payload(await c.call_tool("get_budget", {"month": "2020-01"}))["month"] == "2020-01"


@pytest.mark.anyio
async def test_the_budget_tool_reports_last_months_overspending(session, root_accounts, client):
    from datetime import date, timedelta

    this = date.today().replace(day=1)
    last = (this - timedelta(days=1)).replace(day=1)
    bank = post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"]}).json()
    salary = post_account(client, {"name": "Salary", "parent_id": root_accounts["Income"]}).json()
    food = post_account(client, {"name": "Food", "parent_id": root_accounts["Expenses"]}).json()
    for debit, credit, amount, on in ((bank, salary, "1000", 2), (food, bank, "30", 5)):
        client.post(
            "/api/transactions/",
            json={
                "date": last.replace(day=on).isoformat(),
                "postings": [
                    leg(debit, "debit", amount),
                    leg(credit, "credit", amount),
                ],
            },
        )
    client.put(f"/api/budget/categories/{food['id']}", json={"month": last.isoformat(), "amount": "10"})
    async with running_app(session), mcp_client(make_token(session, TEST_USER_ID)) as c:
        data = payload(await c.call_tool("get_budget", {}))
        assert data["overspent_last_month"] == "20.00" and data["ready_to_assign"] == "970.00"
        assert data["categories"][0]["overspent_last_month"] == "20.00" and data["categories"][0]["available"] == "0.00"


@pytest.mark.anyio
async def test_the_budget_lists_a_credit_card_with_its_id(session, root_accounts, client):
    post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"], "balance": "1000"})
    food = post_account(client, {"name": "Food", "parent_id": root_accounts["Expenses"]}).json()
    card = post_account(client, {"name": "Visa", "parent_id": root_accounts["Liabilities"], "on_budget": True}).json()
    client.post(
        "/api/transactions/",
        json={"postings": [leg(food, "debit", "40"), leg(card, "credit", "40")]},
    )
    async with running_app(session), mcp_client(make_token(session, TEST_USER_ID, scope="read")) as c:
        data = payload(await c.call_tool("get_budget", {}))
        [listed] = data["credit_cards"]
        assert listed["card_id"] == card["id"] and listed["card"] == "Liabilities:Credit:Visa"
        assert (listed["to_pay"], listed["charged_this_month"]) == ("40.00", "40.00")


@pytest.mark.anyio
async def test_assistants_can_copy_last_months_budget(session, root_accounts, client):
    from datetime import date, timedelta

    this = date.today().replace(day=1)
    last = (this - timedelta(days=1)).replace(day=1)
    post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"], "balance": "1000"})
    food = post_account(client, {"name": "Food", "parent_id": root_accounts["Expenses"]}).json()
    client.put(f"/api/budget/categories/{food['id']}", json={"month": last.isoformat(), "amount": "200"})
    async with running_app(session), mcp_client(make_token(session, TEST_USER_ID)) as c:
        data = payload(await c.call_tool("copy_budget_from_previous_month", {}))
        assert data["categories"][0]["assigned"] == "200.00" and data["ready_to_assign"] == "600.00"
        with pytest.raises(ToolFailed, match="already assigned"):
            payload(await c.call_tool("copy_budget_from_previous_month", {}))


@pytest.mark.anyio
async def test_assistants_can_create_split_recurring_transactions_and_skip_one(session, root_accounts, client):
    post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"], "balance": "5000"})
    post_account(client, {"name": "Rent", "parent_id": root_accounts["Expenses"]})
    post_account(client, {"name": "Water", "parent_id": root_accounts["Expenses"]})
    async with running_app(session), mcp_client(make_token(session, TEST_USER_ID)) as c:
        made = payload(
            await c.call_tool(
                "create_recurring",
                {
                    "postings": [
                        {"account": "Rent", "side": "debit", "amount": "1400"},
                        {"account": "Water", "side": "debit", "amount": "100"},
                        {"account": "Bank", "side": "credit", "amount": "1500"},
                    ],
                    "payee": "Landlord",
                    "start_date": "2999-01-01",
                },
            )
        )["created"]
        assert made["next_due"] == "2999-01-01" and len(made["postings"]) == 3
        listed = payload(await c.call_tool("list_recurring", {}))["recurring"][0]
        assert {p["account"] for p in listed["postings"]} == {
            "Expenses:Rent",
            "Expenses:Water",
            "Assets:Cash:Bank",
        }
        with pytest.raises(ToolFailed, match="not both"):
            payload(
                await c.call_tool(
                    "create_recurring",
                    {
                        "amount": "1",
                        "from_account": "Bank",
                        "to_account": "Rent",
                        "postings": [
                            {"account": "Rent", "side": "debit", "amount": "1"},
                            {"account": "Bank", "side": "credit", "amount": "1"},
                        ],
                    },
                )
            )
        with pytest.raises(ToolFailed, match="or postings"):
            payload(await c.call_tool("create_recurring", {"amount": "1"}))
        with pytest.raises(ToolFailed, match="balance"):
            payload(
                await c.call_tool(
                    "create_recurring",
                    {
                        "postings": [
                            {"account": "Rent", "side": "debit", "amount": "10"},
                            {"account": "Bank", "side": "credit", "amount": "9"},
                        ]
                    },
                )
            )

        skipped = payload(await c.call_tool("skip_recurring_occurrence", {"recurring_id": made["id"]}))
        assert skipped["skipped"] == "2999-01-01" and skipped["next_due"] == "2999-02-01"
        assert payload(await c.call_tool("list_recurring", {}))["recurring"][0]["next_due"] == "2999-02-01"
        with pytest.raises(ToolFailed, match="no recurring transaction"):
            payload(
                await c.call_tool("skip_recurring_occurrence", {"recurring_id": "00000000-0000-4000-8000-0000000000aa"})
            )
        await c.call_tool("stop_recurring", {"recurring_id": made["id"]})
        with pytest.raises(ToolFailed, match="resume it first"):
            payload(await c.call_tool("skip_recurring_occurrence", {"recurring_id": made["id"]}))


@pytest.mark.anyio
async def test_only_expense_categories_can_be_planned(session, root_accounts, client):
    post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"], "balance": "1000"})
    post_account(client, {"name": "Fund", "parent_id": root_accounts["Assets"], "on_budget": False})
    post_account(client, {"name": "Salary", "parent_id": root_accounts["Income"]})
    async with running_app(session), mcp_client(make_token(session, TEST_USER_ID)) as c:
        for name in ("Bank", "Fund", "Salary"):
            with pytest.raises(ToolFailed, match="no category matches|not a spending one"):
                payload(await c.call_tool("assign_to_category", {"category": name, "amount": "5"}))


# ---- related entries, deleted entries, resuming -------------------------------------------------------------


async def test_assistants_can_link_a_refund_to_the_purchase(session, books, secret):
    async with running_app(session), mcp_client(secret) as c:
        bought = (
            await call(
                c, "record_transaction", amount="1200", from_account="HDFC", to_account="Groceries", payee="DMart"
            )
        )["recorded"]
        assert bought["related_to"] is None
        refund = (
            await call(
                c,
                "record_transaction",
                amount="400",
                from_account="Groceries",
                to_account="HDFC",
                payee="DMart",
                related_to=bought["id"],
            )
        )["recorded"]
        assert refund["related_to"] == bought["id"]
        original = await call(c, "get_transaction", transaction_id=bought["id"])
        assert [r["id"] for r in original["related"]] == [refund["id"]]
        # a split can be linked too, and the link can be changed and removed
        split = (
            await call(
                c,
                "record_split",
                postings=[
                    {"account": "Groceries", "side": "credit", "amount": "50"},
                    {"account": "HDFC", "side": "debit", "amount": "50"},
                ],
                related_to=bought["id"],
            )
        )["recorded"]
        assert split["related_to"] == bought["id"]
        moved = (await call(c, "update_transaction", transaction_id=split["id"], related_to=refund["id"]))["updated"]
        assert moved["related_to"] == refund["id"]
        cleared = (await call(c, "update_transaction", transaction_id=split["id"], related_to=""))["updated"]
        assert cleared["related_to"] is None
        with pytest.raises(ToolFailed, match="related transaction was not found"):
            await call(
                c, "update_transaction", transaction_id=split["id"], related_to="00000000-0000-4000-8000-0000000000aa"
            )
        with pytest.raises(ToolFailed, match="relate"):
            await call(c, "update_transaction", transaction_id=bought["id"], related_to=bought["id"])
        with pytest.raises(ToolFailed, match="not a transaction id"):
            await call(
                c, "record_transaction", amount="1", from_account="HDFC", to_account="Groceries", related_to="abc"
            )


async def test_assistants_can_resume_a_paused_recurring_transaction(session, books, secret):
    async with running_app(session), mcp_client(secret) as c:
        made = (
            await call(
                c,
                "create_recurring",
                from_account="HDFC",
                to_account="Groceries",
                amount="10",
                frequency="monthly",
                start_date="2999-01-01",
            )
        )["created"]
        await call(c, "stop_recurring", recurring_id=made["id"])
        assert (await call(c, "list_recurring"))["recurring"][0]["next_due"] is None
        resumed = await call(c, "resume_recurring", recurring_id=made["id"])
        assert resumed["resumed"] == made["id"] and resumed["next_due"] == "2999-01-01"
        with pytest.raises(ToolFailed, match="no recurring transaction"):
            await call(c, "resume_recurring", recurring_id="00000000-0000-4000-8000-0000000000aa")


async def test_a_read_only_connection_refuses_the_new_tools(session, books):
    read_only = make_token(session, TEST_USER_ID, scope="read")
    async with running_app(session), mcp_client(read_only) as c:
        names = {t.name for t in (await c.list_tools()).tools}
        assert not {"list_deleted_transactions", "restore_transaction", "recent_changes"} & names, "no history tools"
        for tool, args in (("resume_recurring", {"recurring_id": "x"}),):
            with pytest.raises(ToolFailed, match="read-only"):
                await call(c, tool, **args)


# ---- ids, status and search totals (agent-friendly, phase 1) ---------------------------------------------------


async def test_ids_and_account_facts_are_listed(session, books, secret):
    async with running_app(session), mcp_client(secret) as c:
        accounts = {a["path"]: a for a in (await call(c, "list_accounts"))["accounts"]}
        hdfc = accounts["Assets:Cash:HDFC"]
        assert hdfc["id"] == books["hdfc"]["id"] and hdfc["type"] == "Assets" and hdfc["account_kind"] == "Cash"
        assert "details" in hdfc and "Expenses:Food" not in accounts
        by_id = await call(c, "get_account", account=hdfc["id"])
        assert by_id["id"] == hdfc["id"] and by_id["path"] == "Assets:Cash:HDFC"
        made = await call(c, "record_transaction", amount="10", from_account=hdfc["id"], to_account="Groceries")
        assert made["recorded"]["postings"][0]["account_id"] in {hdfc["id"], books["groceries"]["id"]}
        created = await call(c, "create_account", name="Amex", kind="Credit")
        assert created["created"]["id"]


async def test_status_says_what_the_connection_may_do(session, books, secret):
    async with running_app(session), mcp_client(secret) as c:
        empty = await call(c, "get_status")
        assert empty["connection"] == {
            "name": "Claude",
            "access": "read & write",
            "can_change_things": True,
            "can_change_accounts": False,
        }
        before = empty["books"]["transactions"]  # the bank's opening balance is an entry too
        await call(c, "record_transaction", amount="10", from_account="HDFC", to_account="Groceries")
        status = await call(c, "get_status")
        assert status["currency"] == "INR" and status["books"]["transactions"] == before + 1
        assert status["books"]["last_change"] and status["limits"]["new_transactions_left_today"] == 999 - before
    read_only = make_token(session, TEST_USER_ID, name="Looker", scope="read")
    async with running_app(session), mcp_client(read_only) as c:
        got = await call(c, "get_status")
        assert got["connection"]["access"] == "read only" and got["connection"]["can_change_things"] is False


async def test_search_counts_totals_and_pages(session, books, secret):
    async with running_app(session), mcp_client(secret) as c:
        for amount, payee in (("100", "DMart"), ("40", "Tea stall"), ("7", "DMart")):
            await call(c, "record_transaction", amount=amount, from_account="HDFC", to_account="Groceries", payee=payee)
        await call(c, "record_transaction", amount="900", from_account="Salary", to_account="HDFC", payee="Acme")
        everything = await call(c, "search_transactions", limit=2)
        assert everything["count"] == 5 and everything["truncated"] is True
        assert everything["spent"] == "147.00" and everything["earned"] == "900.00"
        second = await call(c, "search_transactions", limit=2, offset=2)
        last = await call(c, "search_transactions", limit=2, offset=4)
        assert second["truncated"] is True and last["truncated"] is False and len(last["transactions"]) == 1
        seen = {t["id"] for page in (everything, second, last) for t in page["transactions"]}
        assert len(seen) == 5 and everything["transferred"] == "10000.00"
        dmart = await call(c, "search_transactions", payee="dmart")
        assert dmart["count"] == 2 and dmart["spent"] == "107.00"
        assert (await call(c, "search_transactions", kind="income"))["count"] == 1
        bank = await call(c, "search_transactions", account="HDFC")
        assert bank["account_net_change"] == "10753.00"  # with the opening balance


@pytest.mark.anyio
async def test_assistants_can_fill_and_move_envelopes(session, root_accounts, client):
    post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"], "balance": "1000"})
    post_account(client, {"name": "Food", "parent_id": root_accounts["Expenses"]})
    post_account(client, {"name": "Rent", "parent_id": root_accounts["Expenses"]})
    async with running_app(session), mcp_client(make_token(session, TEST_USER_ID)) as c:
        start = payload(await c.call_tool("get_envelopes", {}))
        assert start["unallocated"] == "1000.00" and {e["envelope"] for e in start["envelopes"]} == {"Food", "Rent"}
        filled = payload(await c.call_tool("fill_envelope", {"envelope": "Food", "amount": "300"}))
        assert filled["balance"] == "300.00" and filled["unallocated"] == "700.00"
        moved = payload(
            await c.call_tool("move_envelope_money", {"from_envelope": "Food", "to_envelope": "Rent", "amount": "120"})
        )
        assert {e["envelope"]: e["balance"] for e in moved["envelopes"]} == {"Food": "180.00", "Rent": "120.00"}
        with pytest.raises(ToolFailed, match="holds only 180.00"):
            payload(await c.call_tool("move_envelope_money", {"from_envelope": "Food", "amount": "500"}))
        short = payload(
            await c.call_tool("move_envelope_money", {"from_envelope": "Food", "amount": "500", "allow_short": True})
        )
        assert short["unallocated"] == "1200.00" and short["envelopes"][0]["short"]
        register = payload(await c.call_tool("get_envelope", {"envelope": "Food"}))
        assert [l["kind"] for l in register["lines"]] == ["take_back", "move_out", "fill"]
