"""The React app's Categories page, a category's page and the category form in a browser (ports of
test_categories_page.py and test_under_picker.py; the comparisons with Budgets wait for step 6)."""

import re
from datetime import date, timedelta

from playwright.sync_api import Page, expect

from ..books import leg
from .conftest import Api, new_entry


def spend(api: Api, books, category, amount="300"):
    api.post(
        "/transactions/",
        date=date.today().isoformat(),
        postings=[leg(category, "debit", amount), leg(books["checking"], "credit", amount)],
    )


def row(page: Page, name: str):
    return page.locator("main").get_by_role("button", name=re.compile(f"^{name}"))


def test_the_tab_bar_has_categories_and_no_transactions(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/")
    bar = page.get_by_role("navigation", name="Tab bar")
    expect(bar.get_by_role("link", name="Categories")).to_be_visible()
    expect(bar.get_by_role("link", name="Transactions")).to_have_count(0)


def test_categories_are_listed_by_name_with_their_note_and_a_row_opens_its_sheet(signed_in_page: Page, api: Api, books):
    """No month, no figures, the note as the second line (https://claude.ai/artifact/MeLHp64iAQwr8aXPwteqxx); a row
    opens its sheet with Edit and Delete (option B of https://claude.ai/artifact/SKHj94hshuGeEv12xioze7, the owner's
    choice, 2026-11-30)."""
    page = signed_in_page
    api.post("/categories/", name="Delivery", kind="spending", icon="tag")
    api.patch(f"/categories/{books['rent']['id']}", details="Flat in Indiranagar, paid on the 5th")
    page.goto("/categories")
    expect(row(page, "Rent")).to_contain_text("Flat in Indiranagar, paid on the 5th")
    names = page.locator("main [data-icon-tile] + span > span:first-child").all_text_contents()
    assert names == sorted(names, key=str.lower), names
    expect(page.locator("main")).not_to_contain_text("₹")
    expect(page.get_by_role("button", name=re.compile("choose a month"))).to_have_count(0)
    row(page, "Rent").click()
    sheet = page.get_by_role("dialog", name="Rent")
    expect(sheet).to_contain_text("Spending")
    expect(sheet).to_contain_text("Flat in Indiranagar, paid on the 5th")
    expect(sheet.get_by_role("button", name="Delete", exact=True)).to_be_visible()
    sheet.get_by_role("link", name="Edit").click()
    page.wait_for_url(re.compile(rf"/categories/{books['rent']['id']}/edit"))
    page.get_by_label("Name").fill("House rent")
    page.get_by_role("button", name="Save changes").click()
    page.wait_for_url(re.compile(r"/categories$"))
    expect(row(page, "House rent")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_deleting_from_the_sheet_asks_first_and_takes_it_off_the_list(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    page.goto("/categories")
    row(page, "Rent").click()
    page.once("dialog", lambda dialog: dialog.accept())  # the confirmation
    page.get_by_role("dialog", name="Rent").get_by_role("button", name="Delete", exact=True).click()
    expect(page.get_by_text("Category deleted")).to_be_visible()
    expect(page.get_by_role("dialog", name="Rent")).to_have_count(0)
    expect(row(page, "Rent")).to_have_count(0)


def test_the_earning_tab_and_an_earning_categorys_sheet(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/categories")
    page.get_by_role("radio", name="Earning").click()
    page.wait_for_url(re.compile(r"tab=income"))
    row(page, "Salary").click()
    sheet = page.get_by_role("dialog", name="Salary")
    expect(sheet).to_contain_text("Earning")
    sheet.get_by_role("link", name="Edit").click()
    page.get_by_role("banner", name="Top bar").get_by_role("link", name="Categories").click()
    page.wait_for_url(re.compile(r"/categories\?tab=income$"))


def test_a_categorys_page_from_budgets_adds_a_transaction_and_comes_back(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    rent = books["rent"]["id"]
    api.post("/envelopes/moves", to_category_id=books["food"]["id"], amount="10")  # envelopes in use: Rent's is empty
    spend(api, books, books["rent"], "900")
    page.goto(f"/categories/{rent}")
    expect(page.get_by_test_id("budget-spent")).to_have_text("900 spent of 0")
    new_entry(page)
    page.wait_for_url(re.compile(rf"/transactions/new\?category={rent}&back=/categories/{rent}&kind=expense$"))
    page.go_back()
    page.get_by_label("More actions").click()
    expect(page.get_by_role("link", name="Open the envelope")).to_be_visible()


def test_the_add_line_follows_the_list_as_on_accounts(signed_in_page: Page, books):
    """Not by the title (the owner's choice, 2026-12-01): one line after the list, as on Accounts."""
    page = signed_in_page
    for path, name in (("/accounts", "Add account"), ("/categories", "Add category")):
        page.goto(path)
        expect(page.locator("main").get_by_role("link", name=name, exact=True)).to_have_count(1)
        assert page.get_by_role("banner", name="Top bar").get_by_role("link", name=name).count() == 0
        link = page.locator("main").get_by_role("link", name=name, exact=True)
        rows = link.locator("xpath=preceding::*[self::a or self::button][1]").bounding_box()  # the last row of the list
        add = link.bounding_box()
        assert rows and add and add["y"] >= rows["y"] + rows["height"] - 1, f"{path}: after the list"
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.goto("/categories")
    chips = page.get_by_role("radiogroup", name="What to show").bounding_box()
    assert chips and chips["width"] > page.viewport_size["width"] - 60, "the switcher spans the page"


def test_a_categorys_month_pill_goes_straight_to_that_month(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    api.post(
        "/transactions/",
        date=date.today().isoformat(),
        postings=[leg(books["checking"], "debit", "5000"), leg(books["salary"], "credit", "5000")],
    )
    page.goto(f"/categories/{books['salary']['id']}")
    page.get_by_role("button", name=re.compile("choose a month")).click()
    sheet = page.get_by_role("dialog", name="Choose a month")
    # What came in is never ahead: the month after this one is greyed, or its year is not offered.
    ahead = date.today().replace(day=28) + timedelta(days=5)
    if ahead.year == date.today().year:
        expect(sheet.get_by_role("button", name=ahead.strftime("%B %Y"), exact=True)).to_be_disabled()
    else:
        expect(sheet.get_by_role("button", name=str(ahead.year), exact=True)).to_have_count(0)
    sheet.get_by_role("button", name="2026", exact=True).click()
    sheet.get_by_role("button", name="February 2026", exact=True).click()
    page.wait_for_url(re.compile(r"month=2026-02"))
    expect(page.get_by_text("Earned in February")).to_be_visible()
