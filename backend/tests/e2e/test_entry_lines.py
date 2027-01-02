"""The React app's Add screen with several lines on a side, each with its own amount and posting day (ports of
test_transaction_form.py, test_posting_date.py and test_category_chip.py)."""

import re
from datetime import timedelta

from playwright.sync_api import Page, expect

from finode.clock import local_today

from ..books import leg
from .conftest import Api
from .test_entry import choose, choose_several, from_menu, type_payee


def section(page: Page, title: str):
    return page.locator("section", has=page.get_by_role("heading", name=title, exact=True))


def rows(page: Page, title: str):
    return section(page, title).get_by_role("button", name=re.compile(f"^{title}"))


def amount_of(page: Page, name: str):
    return page.get_by_label(f"Amount for {name}", exact=True)


def posts_on(page: Page, name: str, day: str):
    """The day an account posts its line, from the menu."""
    from_menu(page, "Posting day")
    sheet = page.get_by_role("dialog", name="Posting day")
    sheet.get_by_label(f"{name} posts it on").fill(day)
    sheet.get_by_role("button", name="Done").click()
    expect(sheet).to_have_count(0)


def card(api: Api, books, name="Regalia Gold"):
    return api.post("/accounts/", name=name, parent_id=books["roots"]["Liabilities"], statement_day=16, due_day=5)


def test_the_last_takes_the_rest_and_typing_less_leaves_some(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/transactions/new")
    page.get_by_label("Amount", exact=True).fill("1000")
    choose_several(page, "Account", "Checking", "Cash")
    expect(amount_of(page, "Cash")).to_be_focused()
    page.keyboard.type("600")
    expect(amount_of(page, "Checking")).to_have_value("400")
    amount_of(page, "Checking").fill("300")
    expect(rows(page, "Account")).to_have_count(3)
    expect(rows(page, "Account").nth(2)).to_contain_text("Choose")
    amount_of(page, "Checking").fill("400")
    expect(rows(page, "Account")).to_have_count(2)


def test_unticking_one_leaves_the_other_with_the_whole_amount(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/transactions/new")
    page.get_by_label("Amount", exact=True).fill("1000")
    choose_several(page, "Account", "Checking", "Cash")
    page.keyboard.type("600")
    rows(page, "Account").first.click()
    sheet = page.get_by_role("dialog", name="2 selected")
    sheet.get_by_role("button", name=re.compile("Checking")).click()
    page.locator("dialog[open]").get_by_role("button", name="Done").click()
    expect(rows(page, "Account")).to_have_count(1)
    expect(rows(page, "Account").first).to_contain_text("Cash")
    expect(amount_of(page, "Cash")).to_have_count(0)


def test_a_later_date_is_stored_and_shown_on_the_row(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    regalia = card(api, books)
    later = str(local_today() + timedelta(days=2))
    page.goto("/transactions/new")
    page.get_by_label("Amount", exact=True).fill("180")
    choose(page, "Account", "Regalia Gold")
    posts_on(page, "Regalia Gold", later)
    expect(rows(page, "Account").first).to_contain_text("Posts")
    expect(rows(page, "Account").first).not_to_contain_text("180")
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(re.compile(r"/transactions(\?|$)"))
    [entry] = api.get("/transactions/")[:1]
    line = next(p for p in entry["postings"] if p["account_id"] == regalia["id"])
    assert line["posted_on"] == later
    assert all(p["posted_on"] is None for p in entry["postings"] if p["account_id"] != regalia["id"])


def test_a_split_across_two_cards_has_a_date_for_each(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    regalia, neu = card(api, books), card(api, books, "NEUCARD")
    later = str(local_today() + timedelta(days=3))
    page.goto("/transactions/new")
    page.get_by_label("Amount", exact=True).fill("1250")
    choose_several(page, "Account", "Regalia Gold", "NEUCARD")
    amount_of(page, "Regalia Gold").fill("800")
    expect(amount_of(page, "NEUCARD")).to_have_value("450")
    posts_on(page, "Regalia Gold", later)
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(re.compile(r"/transactions(\?|$)"))
    [entry] = api.get("/transactions/")[:1]
    days = {p["account_id"]: p["posted_on"] for p in entry["postings"] if p["side"] == "credit"}
    assert days == {regalia["id"]: later, neu["id"]: None}


def test_editing_shows_a_posting_date_and_keeps_it(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    regalia = card(api, books)
    on, later = str(local_today() - timedelta(days=5)), str(local_today() - timedelta(days=2))
    entry = api.post(
        "/transactions/",
        date=on,
        payee="IGST",
        postings=[leg(books["food"], "debit", "180"), {**leg(regalia, "credit", "180"), "posted_on": later}],
    )
    page.goto(f"/transactions/{entry['id']}/edit")
    expect(rows(page, "Account").first).to_contain_text("Posts")
    type_payee(page, "IGST on fuel")
    page.get_by_role("button", name="Save changes").click()
    page.wait_for_url(re.compile(r"/transactions(\?|$)"))
    kept = api.get(f"/transactions/{entry['id']}")
    assert next(p for p in kept["postings"] if p["account_id"] == regalia["id"])["posted_on"] == later


def test_an_entry_with_several_lines_opens_with_them(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    entry = api.post(
        "/transactions/",
        payee="DMart",
        postings=[
            leg(books["food"], "debit", "600"),
            leg(books["rent"], "debit", "400"),
            leg(books["checking"], "credit", "1000"),
        ],
    )
    page.goto(f"/transactions/{entry['id']}/edit")
    expect(rows(page, "Category")).to_have_count(2)
    expect(amount_of(page, "Groceries")).to_have_value("600")
    page.get_by_role("button", name="Save changes").click()
    page.wait_for_url(re.compile(r"/transactions(\?|$)"))
    amounts = sorted(p["amount"] for p in api.get(f"/transactions/{entry['id']}")["postings"])
    assert amounts == ["1000.00", "400.00", "600.00"]


def test_moving_the_entry_past_a_posting_date_puts_the_line_back_on_the_entrys_day(
    signed_in_page: Page, books, api: Api
):
    page = signed_in_page
    card(api, books)
    page.goto("/transactions/new")
    page.get_by_label("Amount", exact=True).fill("180")
    choose(page, "Account", "Regalia Gold")
    posts_on(page, "Regalia Gold", str(local_today() + timedelta(days=1)))
    expect(rows(page, "Account").first).to_contain_text("Posts")
    page.get_by_label("Date", exact=True).first.fill(str(local_today() + timedelta(days=4)))
    expect(rows(page, "Account").first).not_to_contain_text("Posts")
