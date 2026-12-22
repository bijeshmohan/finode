"""The React app's Add screen sharing a bill or an income with people (ports of test_people.py's Split tests)."""

import re

from playwright.sync_api import Locator, Page, expect

from .conftest import Api, pick_kind
from .test_entry import choose
from .test_entry_lines import tune


def person(api: Api, name: str = "Alice") -> dict:
    return api.post("/contacts/", name=name)


def split(page: Page, *names: str):
    """Open the Split sheet of a bill, tick these people and keep it."""
    sheet = open_split(page)
    for name in names:
        sheet.get_by_role("button", name=name, exact=True).click()
    done(sheet)


def open_split(page: Page) -> Locator:
    page.get_by_role("button", name=re.compile("^Split")).click()
    sheet = page.get_by_role("dialog", name=re.compile("^Split"))
    expect(sheet).to_be_visible()
    return sheet


def done(sheet: Locator):
    sheet.get_by_role("button", name=re.compile("^(Done|Don't split)$")).click()
    expect(sheet).to_have_count(0)


def split_row(page: Page) -> Locator:
    return page.get_by_role("button", name=re.compile("^Split with"))


def add_people(page: Page, *names: str):
    """An income's people, chosen in their own sheet."""
    page.get_by_role("button", name="+ Add people").click()
    sheet = page.get_by_role("dialog", name="Split with")
    for name in names:
        sheet.get_by_role("button", name=name, exact=True).click()
    sheet.get_by_role("button", name=re.compile("^Done")).click()
    expect(sheet).to_have_count(0)


def field(page: Page, label: str, option: str):
    page.get_by_role("button", name=re.compile(f"^{label}:")).click()
    page.get_by_role("dialog", name=label).get_by_role("button", name=re.compile(re.escape(option))).first.click()


def preview(page: Page):
    return page.locator("[aria-live=polite]").filter(has_text=re.compile("After this|owes|choose"))


def saved(page: Page):
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(lambda u: "/new" not in u and "/edit" not in u)


def test_a_bill_paid_from_two_accounts_and_shared(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    alice, bob = person(api), person(api, "Bob")
    page.goto("/transactions/new")
    page.get_by_label("Amount", exact=True).fill("3000")
    page.get_by_placeholder("Add a payee").fill("Dinner")
    choose(page, "Paid from", "Checking")
    tune(page, "Paid from", amount="2000")
    page.get_by_role("button", name=re.compile("^Paid from")).nth(1).click()
    page.get_by_role("dialog").get_by_role("button", name=re.compile("Visa")).first.click()
    split(page, "Alice", "Bob")
    expect(split_row(page)).to_contain_text("Split with Alice and Bob")
    expect(split_row(page)).to_contain_text(re.compile(r"You .*1,000.* they owe you .*2,000"))
    expect(page.get_by_role("button", name=re.compile("^Paid from"))).to_have_count(2)
    saved(page)
    assert float(api.get(f"/contacts/{alice['id']}")["receivable"]) == 1000
    assert float(api.get(f"/contacts/{bob['id']}")["receivable"]) == 1000
    assert float(next(a for a in api.get("/accounts/") if a["name"] == "Checking")["balance"]) == 3000


def test_the_sheet_shows_each_share_as_you_type(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    alice, bob = person(api), person(api, "Bob")
    page.goto(f"/transactions/new?mode=split&with={alice['id']}")
    expect(split_row(page)).to_contain_text("Split with Alice")
    page.get_by_label("Amount", exact=True).fill("900")
    choose(page, "Paid from", "Checking")
    sheet = open_split(page)
    expect(sheet.get_by_text("Alice owes you")).to_be_visible()
    expect(sheet.get_by_text(re.compile("450")).first).to_be_visible()
    sheet.get_by_role("button", name="Bob", exact=True).click()
    expect(sheet.get_by_text("Alice and Bob owe you")).to_be_visible()
    sheet.get_by_role("radio", name="%").check()
    sheet.get_by_label("Your share value").fill("50")
    sheet.get_by_label("Alice's share value").fill("30")
    expect(sheet.locator("[aria-live=polite]")).to_contain_text("every participant needs a value")
    sheet.get_by_label("Bob's share value").fill("20")
    expect(sheet.get_by_text(re.compile("270"))).to_be_visible()
    done(sheet)
    saved(page)
    assert float(api.get(f"/contacts/{alice['id']}")["receivable"]) == 270
    assert float(api.get(f"/contacts/{bob['id']}")["receivable"]) == 180


def test_an_old_expense_is_shared_then_sorted_and_made_ordinary_again(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    alice = person(api)
    person(api, "Bob")
    entry = api.post(
        "/transactions/",
        payee="Restaurant",
        date="2026-10-09",
        postings=[
            {"category_id": books["food"]["id"], "side": "debit", "amount": "3000"},
            {"account_id": books["checking"]["id"], "side": "credit", "amount": "3000"},
        ],
    )
    page.goto(f"/transactions/{entry['id']}/edit")
    split(page, "Alice", "Bob")
    expect(split_row(page)).to_contain_text("1,000")
    saved(page)
    assert float(api.get(f"/contacts/{alice['id']}")["receivable"]) == 1000
    assert api.get(f"/transactions/{entry['id']}")["date"] == "2026-10-09"

    page.goto(f"/transactions?month=2026-10&open={entry['id']}")
    sheet = page.get_by_role("dialog", name="Transaction details")
    expect(sheet.get_by_text(re.compile("^Your share is"))).to_contain_text("2 people still owe you")
    expect(sheet.get_by_role("region", name="Split with").get_by_text("Owes you")).to_have_count(2)
    expect(sheet.get_by_role("heading", name=re.compile("^Categories · your .*1,000"))).to_be_visible()
    expect(sheet.get_by_role("region", name="Categories")).to_contain_text("Groceries")

    page.goto(f"/transactions/{entry['id']}/edit")
    expect(split_row(page)).to_contain_text("Split with Alice and Bob")
    split(page, "Alice", "Bob")  # unticked
    expect(page.get_by_role("button", name=re.compile("^Spent on"))).to_contain_text("Groceries")
    saved(page)
    assert float(api.get(f"/contacts/{alice['id']}")["receivable"]) == 0


def test_the_sheets_rows_sit_in_a_line_and_fit_the_phone(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    person(api)
    page.goto("/transactions/new")
    page.get_by_label("Amount", exact=True).fill("900")
    sheet = open_split(page)
    sheet.get_by_role("button", name="Alice", exact=True).click()
    sheet.get_by_role("radio", name="Amounts").check()
    mine, hers = (
        sheet.get_by_label("Your share value").bounding_box(),
        sheet.get_by_label("Alice's share").bounding_box(),
    )
    assert mine and hers and abs(mine["x"] - hers["x"]) < 2, "the boxes line up"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "nothing scrolls sideways"


def test_income_shared_with_a_person(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    who = person(api)
    page.goto("/transactions/new")
    pick_kind(page, "Income")
    page.get_by_label("Amount", exact=True).fill("10000")
    page.get_by_placeholder("Add a payee").fill("Rent, Flat 4B")
    page.get_by_role("button", name="Split").click()
    field(page, "Earned from", "Salary")
    field(page, "Paid into", "Checking")
    add_people(page, "Alice")
    page.get_by_label("Alice's part").fill("4000")
    expect(preview(page)).to_contain_text("Your income")
    expect(preview(page)).to_contain_text("6,000")
    expect(preview(page)).to_contain_text("you hold it for them")
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(re.compile(r"/transactions(\?|$)"))
    assert float(api.get(f"/contacts/{who['id']}")["payable"]) == 4000
    assert float(next(a for a in api.get("/accounts/") if a["name"] == "Checking")["balance"]) == 15000
    entry = next(t for t in api.get("/transactions/") if t["payee"] == "Rent, Flat 4B")
    page.goto(f"/transactions/{entry['id']}/edit")
    expect(page.get_by_role("button", name="Split")).to_have_attribute("aria-pressed", "true")
    expect(page.get_by_label("Alice's part")).to_have_value("4,000.00")


def test_the_mode_switch_is_drawn_in_the_kinds_colour(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    person(api)
    page.goto("/transactions/new")
    ink = page.locator("[data-entry-kind]").evaluate("(el) => getComputedStyle(el).color")
    mode = page.get_by_role("button", name="Split").evaluate("(el) => getComputedStyle(el).color")
    assert ink == "rgb(255, 255, 255)" and mode in (ink, "rgba(255, 255, 255, 0.78)"), (ink, mode)
