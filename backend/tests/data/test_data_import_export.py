from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from finode.repositories import AccountRepository, ProfileRepository, TransactionRepository
from finode.services import AccountService, DataService, TransactionService
from finode.services.data import ImportRejected
from tests.books import leg, post_account

JOURNAL = """\
account Assets:Bank Account:HDFC
    note Salary account
2026-09-01 Opening
    Assets:Bank Account:HDFC        10000.00
    Equity:Opening Balances
2026-09-03 DMart
    ; weekly groceries
    Expenses:Food           1250.50
    Assets:Bank Account:HDFC
2026-09-30 Salary
    Assets:Bank Account:HDFC        5000.00
    Income:Salary
"""


PERIOD = {"date_from": "2026-09-01", "date_to": "2026-09-30"}


def _import(client: TestClient, text: str, **params):
    return client.post("/api/import", files={"file": ("a.ledger", text.encode())}, params=params)


def _balances(client: TestClient) -> dict[str, str]:
    return {a["name"]: a["balance"] for a in client.get("/api/accounts/").json()}


def test_dry_run_reports_without_saving(client: TestClient):
    response = _import(client, JOURNAL, dry_run="true")
    assert response.status_code == 200
    body = response.json()
    assert body["errors"] == [] and body["transactions"] == 3
    assert body["date_from"] == "2026-09-01" and body["date_to"] == "2026-09-30"
    assert "Assets:Cash:HDFC" in body["new_accounts"]
    assert client.get("/api/transactions/").json() == []


def test_import_creates_accounts_and_transactions(client: TestClient):
    response = _import(client, JOURNAL)
    assert response.status_code == 200
    balances = _balances(client)
    assert balances["HDFC"] == "13749.50"
    assert "Food" not in balances and "Salary" not in balances, "Expenses and Income paths become categories"
    spent = {
        line["account"]: line["amount"] for line in client.get("/api/reports/breakdown", params=PERIOD).json()["lines"]
    }
    earned = {
        line["account"]: line["amount"]
        for line in client.get("/api/reports/breakdown", params={**PERIOD, "kind": "income"}).json()["lines"]
    }
    assert spent == {"Food": "1250.50"} and earned == {"Salary": "5000.00"}
    accounts = {a["name"]: a for a in client.get("/api/accounts/").json()}
    assert accounts["HDFC"]["details"] == "Salary account"
    transactions = client.get("/api/transactions/").json()
    assert len(transactions) == 3
    assert any(t["comment"] == "weekly groceries" and t["payee"] == "DMart" for t in transactions)


def test_import_maps_top_level_aliases_and_opening_balances(client: TestClient):
    text = "2026-01-01 x\n    asset:Cash:Wallet  50\n    equity:opening balances\n"
    assert _import(client, text).status_code == 200
    equity = next(a for a in client.get("/api/accounts/").json() if a["name"] == "Opening Balances")
    assert equity["balance"] == "50.00"


def test_import_rejected_when_transactions_exist(client: TestClient, account, expense_account):
    client.post(
        "/api/transactions/",
        json={
            "postings": [
                leg(expense_account, "debit", "1.00"),
                leg(account, "credit", "1.00"),
            ]
        },
    )
    response = _import(client, JOURNAL)
    assert response.status_code == 400
    assert "no transactions" in response.json()["detail"]["errors"][0]


def test_failed_import_saves_nothing(client: TestClient):
    bad = JOURNAL + "2026-10-01 oops\n    Expenses:Food  5\n    Assets:Bank Account:HDFC  -4\n"
    response = _import(client, bad)
    assert response.status_code == 400
    assert any("does not balance" in e for e in response.json()["detail"]["errors"])
    assert client.get("/api/transactions/").json() == []
    assert not [a for a in client.get("/api/accounts/").json() if a["parent_id"] and a["name"] == "HDFC"]


def test_unknown_top_level_account_rejected(client: TestClient):
    text = "2026-01-01 x\n    Savings:Pot  5\n    Assets:Cash:Wallet\n"
    errors = _import(client, text).json()["detail"]["errors"]
    assert "must start with Assets" in errors[0]


def test_posting_to_asset_group_rejected_but_expense_group_allowed(client: TestClient):
    a_type = "2026-01-01 x\n    Assets:Bank Account  5\n    Assets:Bank Account:HDFC  -5\n"
    assert "is a kind, not an account" in _import(client, a_type).json()["detail"]["errors"][0]
    expense_group = "2026-01-01 x\n    Expenses:Food  5\n    Expenses:Food:Dining  3\n    Assets:Cash:Wallet  -8\n"
    assert _import(client, expense_group).status_code == 200


def test_long_payee_moves_to_note_and_zero_postings_skipped(client: TestClient):
    payee = "P" * 50
    text = f"2026-01-01 {payee}\n    Expenses:A  5\n    Assets:Bank Account:B  -5\n    Assets:Bank Account:C  0\n2026-01-02 nothing\n    Assets:Bank Account:B  0\n    Assets:Bank Account:C  0\n"
    body = _import(client, text, dry_run="true").json()
    assert body["errors"] == [] and body["transactions"] == 1 and body["skipped_empty"] == 1
    assert _import(client, text).status_code == 200
    [t] = client.get("/api/transactions/").json()
    assert t["payee"] == "P" * 40 and t["comment"] == payee


def test_empty_and_oversized_and_binary_files(client: TestClient):
    assert _import(client, "; nothing here\n", dry_run="true").json()["errors"] == [
        "The file has no transactions to import."
    ]
    big = client.post("/api/import", files={"file": ("a", b"x" * (5 * 1024 * 1024 + 1))})
    assert big.status_code == 400 and "5 MB" in big.json()["detail"]
    bad = client.post("/api/import", files={"file": ("a", b"\xff\xfe\x00")})
    assert bad.status_code == 400 and "UTF-8" in bad.json()["detail"]


def test_export_formats_and_headers(client: TestClient):
    _import(client, JOURNAL)
    response = client.get("/api/export")
    assert response.status_code == 200
    assert response.headers["content-disposition"].startswith('attachment; filename="finode-')
    assert response.headers["content-disposition"].endswith('.ledger"')
    text = response.text
    assert "account Assets:Cash:HDFC  ; kind: Cash\n    note Salary account" in text
    assert "2026-09-03 DMart\n    ; weekly groceries\n" in text
    assert "Expenses:Food" in text and "-1250.50" in text

    csv_response = client.get("/api/export", params={"format": "csv"})
    assert csv_response.headers["content-disposition"].endswith('.csv"')
    lines = csv_response.content.decode("utf-8-sig").splitlines()
    assert lines[0] == "date,payee,note,tags,account,category,debit,credit"
    assert "2026-09-03,DMart,weekly groceries,,Expenses:Food,Food,1250.50," in lines
    assert client.get("/api/export", params={"format": "xml"}).status_code == 422


def test_the_csv_keeps_every_decimal_the_currency_has(client: TestClient):
    """The spreadsheet used to round every amount to two decimals, so a dinar's third one was lost."""
    client.patch("/api/profile/", json={"default_currency": "KWD"})
    _import(client, "2026-01-01 Souk\n    Expenses:Food  1.005\n    Assets:Bank Account:Bank\n")
    lines = client.get("/api/export", params={"format": "csv"}).text.splitlines()
    assert (
        "2026-01-01,Souk,,,Expenses:Food,Food,1.005," in lines and "2026-01-01,Souk,,,Assets:Cash:Bank,,,1.005" in lines
    )


def test_csv_neutralises_spreadsheet_formulas(client: TestClient):
    _import(client, "2026-01-01 =HYPERLINK(1)\n    Expenses:A  5\n    Assets:Bank Account:B\n")
    lines = client.get("/api/export", params={"format": "csv"}).text.splitlines()
    assert any(line.startswith("2026-01-01,'=HYPERLINK(1),") for line in lines)


def test_export_sanitises_colons_and_spaces_in_names(client: TestClient, root_accounts):
    post_account(client, {"name": "Rent  Flat", "parent_id": root_accounts["Expenses"]})
    text = client.get("/api/export").text
    assert "account Expenses:Rent Flat" in text


def test_colon_in_account_name_rejected(client: TestClient, root_accounts):
    response = post_account(client, {"name": "a:b", "parent_id": root_accounts["Assets"]})
    assert response.status_code == 422


def test_export_then_import_round_trips_for_another_user(client: TestClient, session: Session):
    _import(client, JOURNAL)
    post_account(
        client,
        {
            "name": "Empty",
            "parent_id": next(a["id"] for a in client.get("/api/accounts/").json() if a["name"] == "Assets"),
        },
    )
    exported = client.get("/api/export").text

    other = UUID("00000000-0000-4000-8000-000000000002")
    ar, tr, pr = (
        AccountRepository(session, other),
        TransactionRepository(session, other),
        ProfileRepository(session, other),
    )
    data = DataService(AccountService(ar, tr, pr), ar, tr, pr)
    summary = data.run_import(exported)
    assert summary.errors == [] and summary.transactions == 3
    assert data.export_ledger().split("\n", 1)[1] == exported.split("\n", 1)[1]
    with pytest.raises(ImportRejected):
        data.run_import(exported)  # no longer empty


def test_tags_survive_an_export_and_an_import(client: TestClient, session: Session, root_accounts):
    bank = post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"], "balance": "100"}).json()
    food = post_account(client, {"name": "Food", "parent_id": root_accounts["Expenses"]}).json()
    client.post(
        "/api/transactions/",
        json={
            "date": "2026-09-03",
            "payee": "DMart",
            "comment": "weekly groceries",
            "tags": ["weekly-shop", "Food"],
            "postings": [
                leg(food, "debit", "20"),
                leg(bank, "credit", "20"),
            ],
        },
    )
    exported = client.get("/api/export").text
    assert "; weekly groceries" in exported and "; tags: food, weekly-shop" in exported
    csv_lines = client.get("/api/export", params={"format": "csv"}).content.decode("utf-8-sig").splitlines()
    assert '2026-09-03,DMart,weekly groceries,"food, weekly-shop",Expenses:Food,Food,20.00,' in csv_lines
    other = UUID("00000000-0000-4000-8000-000000000002")
    ar, tr, pr = (
        AccountRepository(session, other),
        TransactionRepository(session, other),
        ProfileRepository(session, other),
    )
    data = DataService(AccountService(ar, tr, pr), ar, tr, pr)
    summary = data.run_import(exported)
    assert summary.errors == []
    entry = next(t for t in TransactionService(tr, ar, pr).list() if t.payee == "DMart")
    assert entry.tags == ["food", "weekly-shop"] and entry.comment == "weekly groceries"


def test_a_bad_tags_line_in_an_import_names_the_line(client: TestClient):
    summary = client.post(
        "/api/import",
        files={
            "file": (
                "a.ledger",
                "2026-01-01 X\n    ; tags: not valid!\n    Expenses:A  5\n    Assets:Bank Account:B\n",
                "text/plain",
            )
        },
        params={"dry_run": "true"},
    ).json()
    assert any("cannot be a tag" in e and "line 1" in e for e in summary["errors"])


def test_a_posting_date_is_read_and_kept(client: TestClient):
    text = JOURNAL.replace(
        "    Assets:Bank Account:HDFC\n2026-09-30", "    Assets:Bank Account:HDFC  ; posted: 2026-09-05\n2026-09-30"
    )
    done = _import(client, text)
    assert done.status_code == 200, done.text
    lines = [p for t in client.get("/api/transactions/").json() for p in t["postings"] if p["posted_on"]]
    assert [p["posted_on"] for p in lines] == ["2026-09-05"]


def test_a_posting_date_before_the_entry_is_refused_with_its_line(client: TestClient):
    text = JOURNAL.replace(
        "    Assets:Bank Account:HDFC\n2026-09-30", "    Assets:Bank Account:HDFC  ; posted: 2026-09-01\n2026-09-30"
    )
    refused = _import(client, text)
    assert refused.status_code == 400 and "cannot post before the entry's own date" in refused.text


# Ported from test_web_data.py (the old import page), step 10: what the preview (a dry run) says.

FOREIGN = """\
2026-01-02 Opening
    Assets:Bank Account:HDFC           100000.00 USD
    Equity:Opening Balances
"""


def preview(client, text: str):
    return client.post("/api/import", params={"dry_run": True}, files={"file": ("a.ledger", text.encode())})


def test_a_file_in_another_currency_is_refused_and_explained(client):
    found = preview(client, FOREIGN).json()
    assert found["errors"] and "your currency is INR" in " ".join(found["errors"])


def test_the_rupee_sign_and_code_are_accepted_as_labels(client):
    text = "2026-01-02 Opening\n    Assets:Bank Account:HDFC  ₹500.00\n    Equity:Opening Balances  -500.00 INR\n"
    found = preview(client, text).json()
    assert found["errors"] == [] and found["assets"] == "500.00"


def test_a_conversion_is_not_supported(client):
    found = preview(
        client, "2026-01-05 Buy\n    Assets:Bank Account:Wise  100.00 @@ 8350.00\n    Assets:Bank Account:HDFC\n"
    ).json()
    assert found["errors"] and "one currency" in " ".join(found["errors"])


def test_a_preview_without_a_file_says_so(client):
    assert client.post("/api/import", params={"dry_run": True}).status_code in (400, 422)


def test_import_is_offered_only_before_there_are_transactions(client):
    assert client.get("/api/data-options").json()["can_import"] is True
    journal = "2026-09-01 Opening\n    Assets:Cash:Wallet  100\n    Equity:Opening Balances\n"
    done = client.post("/api/import", files={"file": ("a.ledger", journal.encode())})
    assert done.status_code == 200, done.text
    assert client.get("/api/data-options").json()["can_import"] is False


def test_imports_are_marked(client):
    """Moved from test_web_assistants.py (step 10)."""
    journal = "2026-09-01 Shop\n    Expenses:Food  10\n    Assets:Cash:Wallet\n"
    response = client.post("/api/import", files={"file": ("a.ledger", journal.encode())})
    assert response.status_code == 200, response.text
    assert client.get("/api/transactions/").json()[0]["created_via"] == "import"


@pytest.mark.parametrize(
    "path",
    ["Assets:HDFC", "Assets:Banks:HDFC", "Liabilities:Reserve:Axis", "Assets:Loan:Home", "Equity:Capital"],
)
def test_an_account_outside_the_four_types_is_refused(client: TestClient, path):
    errors = _import(client, f"2026-01-01 x\n    {path}  5\n    Assets:Cash:Wallet\n").json()["detail"]["errors"]
    assert any("accounts go under Assets:Cash, Assets:Reserve, Liabilities:Credit" in e for e in errors), errors


def test_investments_and_loans_import_as_their_types_and_cross_with_a_category(client: TestClient):
    """A plural group name, or the type's old name (Investment), reads as the type; money between the budget and a
    Reserve or a Loan carries a category on the outside line (SIP going in, Redeemed or Borrowed coming out), and one without it is refused."""
    bare = "2026-01-01 SIP\n    Assets:Investments:Axis  5\n    Assets:Cash:Wallet\n"
    errors = _import(client, bare).json()["detail"]["errors"]
    assert any("crosses the budget's edge" in e for e in errors), errors
    text = (
        "account Expenses:SIP\naccount Income:Redeemed\naccount Income:Borrowed\n\n"
        "2026-01-01 SIP\n    Assets:Investments:Axis  5  ; category: SIP\n    Assets:Cash:Wallet\n\n"
        "2026-01-02 Sold\n    Assets:Cash:Wallet  2\n    Assets:Investment:Axis  -2  ; category: Redeemed\n\n"
        "2026-01-03 Loan\n    Assets:Cash:Wallet  100\n    Liabilities:Loans:Home  -100  ; category: Borrowed\n\n"
        "2026-01-04 Within\n    Liabilities:Loan:Home  1\n    Assets:Reserve:Axis  -1\n"
    )
    response = _import(client, text)
    assert response.status_code == 200, response.text
    types = {a["name"]: a["type"] for a in client.get("/api/accounts/").json()}
    assert (types["Axis"], types["Home"]) == ("assets.investment", "liabilities.loan")
    exported = client.get("/api/export").text
    assert "category: Redeemed" in exported and "category: SIP" in exported
    assert "Assets:Reserve:Axis" in exported and "Assets:Investment" not in exported


def test_the_old_group_names_are_read_as_the_types(client: TestClient):
    text = "2026-01-01 x\n    Liabilities:Credit Cards:Amex  -5\n    Assets:Bank Accounts:HDFC  5\n"
    assert _import(client, text).status_code == 200
    paths = {a["name"]: a["type"] for a in client.get("/api/accounts/").json()}
    assert (paths["Amex"], paths["HDFC"]) == ("liabilities.cards", "assets.cash")
