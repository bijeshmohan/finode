"""A list row's second line (services/transaction_rows.row_line; the owner's choice, 2026-11-29: option A of
https://claude.ai/artifact/7Vkxm7sDwkJMyfsx2415ug with https://claude.ai/artifact/PSDymjojSdZqDYMESHr6Qe): the account
with its type's icon, then the category, never an arrow; of several accounts, people or categories, the one with the
most money and "(+N)" for the rest."""

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID, uuid4

from finode.services.transaction_rows import AccountIndex, LinePart, row_line


@dataclass
class Leg:
    account_id: UUID
    amount: Decimal
    category_id: UUID | None = None


ROOTS = {name: uuid4() for name in ("Assets", "Liabilities", "Equity", "Expenses", "Income")}
BANK, CARD, CASH, WALLET, OPENING = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
DUE_FROM_ANU, DUE_TO_ANU, DUE_FROM_RAVI, DUE_FROM_MEERA = uuid4(), uuid4(), uuid4(), uuid4()
FOOD, GROCERIES, HOUSEHOLD, CARE, SALARY, BONUS = (uuid4() for _ in range(6))

INDEX = AccountIndex(
    names={
        **{v: k for k, v in ROOTS.items()},
        BANK: "HDFC Savings",
        CARD: "HDFC Card",
        CASH: "Cash",
        WALLET: "Paytm Wallet",
        OPENING: "Opening Balances",
        DUE_FROM_ANU: "Due from Anu",
        DUE_TO_ANU: "Due to Anu",
        DUE_FROM_RAVI: "Due from Ravi",
        DUE_FROM_MEERA: "Due from Meera",
    },
    roots={
        **{v: k for k, v in ROOTS.items()},
        BANK: "Assets",
        CASH: "Assets",
        WALLET: "Assets",
        CARD: "Liabilities",
        OPENING: "Equity",
        DUE_FROM_ANU: "Assets",
        DUE_FROM_RAVI: "Assets",
        DUE_FROM_MEERA: "Assets",
        DUE_TO_ANU: "Liabilities",
    },
    categories={
        FOOD: "Eating out",
        GROCERIES: "Groceries",
        HOUSEHOLD: "Household",
        CARE: "Personal care",
        SALARY: "Salary",
        BONUS: "Bonus",
    },
    contacts=frozenset({DUE_FROM_ANU, DUE_TO_ANU, DUE_FROM_RAVI, DUE_FROM_MEERA}),
    opening=OPENING,
    types={BANK: "landmark", CARD: "credit-card", CASH: "banknote", WALLET: "wallet"},
    people={DUE_FROM_ANU: "Anu", DUE_TO_ANU: "Anu", DUE_FROM_RAVI: "Ravi", DUE_FROM_MEERA: "Meera"},
)


def spend(category, amount):
    return Leg(ROOTS["Expenses"], Decimal(amount), category)


def earn(category, amount):
    return Leg(ROOTS["Income"], Decimal(amount), category)


def on(account, amount):
    return Leg(account, Decimal(amount))


def text(parts: list[LinePart]) -> str:
    return "".join(p.joint + p.text for p in parts)


def test_one_account_and_one_category_read_account_then_category_with_the_accounts_icon():
    title, parts = row_line(INDEX, [spend(FOOD, "640")], [on(BANK, "640")], payee=True)
    assert title == "Eating out"
    assert parts == [LinePart("HDFC Savings", icon="landmark"), LinePart("Eating out", joint=" · ")]
    assert "→" not in text(parts)


def test_income_reads_the_same_way_round():
    _, parts = row_line(INDEX, [on(BANK, "85000")], [earn(SALARY, "85000")], payee=True)
    assert parts == [LinePart("HDFC Savings", icon="landmark"), LinePart("Salary", joint=" · ")]


def test_several_accounts_name_the_one_that_paid_most_and_count_the_rest():
    _, two = row_line(INDEX, [spend(GROCERIES, "2400")], [on(CASH, "1000"), on(CARD, "1400")], payee=True)
    assert two[0] == LinePart("HDFC Card (+1)", icon="credit-card")
    _, three = row_line(
        INDEX, [spend(GROCERIES, "3150")], [on(CASH, "150"), on(CARD, "2000"), on(WALLET, "1000")], payee=True
    )
    assert text(three) == "HDFC Card (+2) · Groceries"


def test_several_categories_name_the_largest_and_count_the_rest():
    _, two = row_line(INDEX, [spend(GROCERIES, "700"), spend(HOUSEHOLD, "2500")], [on(CARD, "3200")], payee=True)
    assert text(two) == "HDFC Card · Household (+1)"
    _, three = row_line(
        INDEX,
        [spend(GROCERIES, "4000"), spend(HOUSEHOLD, "2000"), spend(CARE, "800")],
        [on(BANK, "6800")],
        payee=True,
    )
    assert text(three) == "HDFC Savings · Groceries (+2)"
    _, income = row_line(INDEX, [on(BANK, "92000")], [earn(SALARY, "85000"), earn(BONUS, "7000")], payee=True)
    assert text(income) == "HDFC Savings · Salary (+1)"


def test_lines_on_one_category_add_up_before_the_largest_is_picked():
    _, parts = row_line(
        INDEX,
        [spend(HOUSEHOLD, "300"), spend(GROCERIES, "500"), spend(HOUSEHOLD, "300")],
        [on(CARD, "1100")],
        payee=True,
    )
    assert text(parts) == "HDFC Card · Household (+1)"


def test_a_tie_goes_to_the_name_first_in_the_alphabet():
    _, parts = row_line(INDEX, [spend(GROCERIES, "500"), spend(HOUSEHOLD, "500")], [on(CARD, "1000")], payee=True)
    assert text(parts) == "HDFC Card · Groceries (+1)"


def test_a_shared_bill_says_who_with_by_name_and_icon():
    _, one = row_line(INDEX, [spend(FOOD, "600"), on(DUE_FROM_ANU, "600")], [on(BANK, "1200")], payee=True)
    assert one == [
        LinePart("HDFC Savings", icon="landmark"),
        LinePart("Eating out", joint=" · "),
        LinePart("Anu", joint=" · with ", icon="user"),
    ]
    _, three = row_line(
        INDEX,
        [spend(FOOD, "2000"), on(DUE_FROM_ANU, "2000"), on(DUE_FROM_RAVI, "3000"), on(DUE_FROM_MEERA, "2000")],
        [on(CARD, "9000")],
        payee=True,
    )
    assert text(three) == "HDFC Card · Eating out · with Ravi (+2)"


def test_someone_who_paid_for_you_stands_where_the_account_would():
    _, parts = row_line(INDEX, [spend(FOOD, "800")], [on(DUE_TO_ANU, "800")], payee=True)
    assert parts == [LinePart("Anu", icon="user"), LinePart("Eating out", joint=" · ")]


def test_money_between_accounts_or_people_reads_from_to():
    _, bill = row_line(INDEX, [on(CARD, "18400")], [on(BANK, "18400")], payee=True)
    assert bill == [LinePart("HDFC Savings", icon="landmark"), LinePart("HDFC Card", joint=" to ", icon="credit-card")]
    _, lent = row_line(INDEX, [on(DUE_FROM_ANU, "5000")], [on(BANK, "5000")], payee=True)
    assert text(lent) == "HDFC Savings to Anu" and lent[1].icon == "user"
    _, back = row_line(INDEX, [on(BANK, "5000")], [on(DUE_FROM_ANU, "5000")], payee=True)
    assert text(back) == "Anu to HDFC Savings"


def test_without_a_payee_the_title_takes_one_side_and_the_line_the_other():
    title, parts = row_line(INDEX, [spend(FOOD, "10")], [on(CARD, "10")], payee=False)
    assert (title, text(parts)) == ("Eating out", "HDFC Card")
    title, parts = row_line(INDEX, [spend(GROCERIES, "700"), spend(HOUSEHOLD, "2500")], [on(CARD, "3200")], payee=False)
    assert (title, text(parts)) == ("Household (+1)", "HDFC Card")
    title, parts = row_line(INDEX, [on(CARD, "100")], [on(BANK, "100")], payee=False)
    assert (title, text(parts)) == ("HDFC Card", "HDFC Savings")
    title, parts = row_line(INDEX, [on(BANK, "50")], [earn(SALARY, "50")], payee=False)
    assert (title, text(parts)) == ("HDFC Savings", "Salary")


def test_a_note_follows_the_line():
    _, parts = row_line(INDEX, [spend(FOOD, "120")], [on(CASH, "120")], payee=True, note="with Anu")
    assert text(parts) == "Cash · Eating out · with Anu"
    assert parts[-1] == LinePart("with Anu", joint=" · ")


def test_an_opening_balance_names_just_the_account():
    _, parts = row_line(INDEX, [on(BANK, "500")], [on(OPENING, "500")], payee=True)
    assert parts == [LinePart("HDFC Savings", icon="landmark")]
