"""What a ledger file may not hold, each named with its line, and what the export keeps of amounts and labels."""

from datetime import date
from decimal import Decimal

import pytest

from finode.ledger import AccountDecl, LedgerPosting, LedgerTransaction, parse, write
from finode.repositories import TransactionRepository

GOOD = """\
account Assets:HDFC  ; kind: Cash
2026-09-01 Opening
    Assets:HDFC        100.00
    Equity:Opening Balances
"""


def send(client, text: str, **params: object):
    return client.post("/api/import", params=params, files={"file": ("a.ledger", text.encode())})


def problems(client, text: str) -> str:
    return "\n".join(send(client, text, dry_run=True).json()["errors"])


def entry(*lines: str, head: str = "2026-09-02 Shop") -> str:
    return GOOD + "\n".join([head, *(f"    {line}" for line in lines)]) + "\n"


@pytest.mark.parametrize(
    ("text", "said"),
    [
        (entry("Assets::HDFC  1", "Expenses:Food"), "has an empty account name"),
        ("account Assets::HDFC  ; kind: Cash\n" + GOOD, "has an empty account name"),
        (GOOD.replace("Cash", "Chequebook"), "'Chequebook' is not a kind of account"),
        (entry("Expenses:Food:Out:Lunch  1", "Assets:HDFC"), "levels deep"),
        (entry("Assets  1", "Assets:HDFC"), "cannot post to the top-level account 'Assets'"),
        (entry("Assets:Cash:HDFC:Joint  1", "Assets:Cash:HDFC"), "has sub-accounts"),
        (entry("Assets:HDFC  1.005", "Expenses:Food"), "has more than 2 decimal places"),
        (f"account Assets:{'H' * 45}  ; kind: Cash\n{GOOD}", "at most 40"),
        (entry(f"Expenses:{'F' * 45}  1", "Assets:HDFC"), "category 'Expenses:FFF"),
        (entry(f"; {'n' * 230}", "Expenses:Food  1", "Assets:HDFC"), "at most 200"),
        (GOOD + "    stray line\n\n    another\n", "unexpected indented line"),
        (GOOD + "2026-9 Shop\n", "cannot read the transaction date"),
        (entry("Assets:HDFC  1  ; posted: 2026-13-40", "Expenses:Food"), "is not a date"),
        (entry("Assets:HDFC  1 = many", "Expenses:Food"), "cannot read the amount"),
        (entry("Assets:HDFC  0.123456789", "Expenses:Food"), "has more than 8 decimal places"),
        (entry("Assets:HDFC  many", "Expenses:Food"), "cannot read the amount 'many'"),
        ("decimal-mark ,\n" + GOOD, "only '.' as the decimal mark"),
    ],
)
def test_each_problem_is_named(client, text, said):
    assert said in problems(client, text)


def test_what_a_file_may_say_and_finode_has_no_use_for(client):
    text = (
        "decimal-mark .\naccount Assets:HDFC  ; my bank\n    note\n    ; kind: Cash\n"
        "2026-09-01 Opening\n    ;\n    Assets:HDFC  100.00\n    ; a note under a line\n    Equity:Opening Balances\n"
        "\n    ; a loose note\n"
    )
    assert problems(client, text) == ""


def test_twenty_problems_are_enough(client):
    text = GOOD + "".join(f"2026-09-02 Shop\n    Assets:B{n}  1\n    Expenses:Food\n" for n in range(30))
    errors = send(client, text, dry_run=True).json()["errors"]
    assert len(errors) == 21
    assert errors[-1] == "…and 40 more problems"


def test_an_account_already_here_is_used_whatever_the_file_calls_its_place(client):
    assert send(client, GOOD, dry_run=False).status_code == 200
    for t in client.get("/api/transactions/").json():
        assert client.delete(f"/api/transactions/{t['id']}").status_code == 204
    again = "2026-09-01 Opening\n    Assets:HDFC  5.00\n    Equity:Opening Balances\n"
    found = send(client, again).json()
    assert found["errors"] == [] and found["new_accounts"] == []


def test_an_import_that_breaks_half_way_saves_nothing(client, monkeypatch: pytest.MonkeyPatch):
    def broken(*_: object, **__: object) -> None:
        raise RuntimeError("the database went away")

    monkeypatch.setattr(TransactionRepository, "create_many", broken)
    with pytest.raises(RuntimeError):
        send(client, GOOD)
    monkeypatch.undo()
    assert "HDFC" not in {a["name"] for a in client.get("/api/accounts/").json()}


def test_the_ledger_file_keeps_every_decimal_the_currency_has(client):
    """A dinar has three: an amount rounded on the way out would come back different, or not balance."""
    client.patch("/api/profile/", json={"default_currency": "KWD"})
    text = GOOD.replace("100.00", "100.125")
    assert send(client, text).json()["errors"] == []
    exported = client.get("/api/export", params={"format": "ledger"})
    assert exported.status_code == 200, exported.text
    assert "100.125" in exported.text and "-100.125" in exported.text


def test_a_line_keeps_its_category_and_an_empty_note_is_left_out():
    lines = [
        LedgerPosting("Liabilities:Loan", Decimal(5), category="EMI"),
        LedgerPosting("Assets:B", Decimal(-5)),
    ]
    text = write(
        [AccountDecl("Assets:B", None)], [LedgerTransaction(date(2026, 9, 1), "Bank", [" "], lines)], date.today()
    )
    assert "; category: EMI" in text
    assert "    ; \n" not in text
    assert parse(text).transactions[0].postings[0].category == "EMI"
