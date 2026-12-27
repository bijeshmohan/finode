"""The React app's Categories page, a category's page and the category form in a browser (ports of
test_categories_page.py and test_under_picker.py; the comparisons with Budgets wait for step 6)."""

import re
from datetime import date, timedelta

from playwright.sync_api import Locator, Page, expect

from ..books import leg
from .conftest import Api


def spend(api: Api, books, category, amount="300"):
    api.post(
        "/transactions/",
        date=date.today().isoformat(),
        postings=[leg(category, "debit", amount), leg(books["checking"], "credit", amount)],
    )


def row(page: Page | Locator, name: str):
    where = page.locator("main") if isinstance(page, Page) else page
    return where.get_by_role("link", name=re.compile(f"^{name}"))


def test_the_tab_bar_has_categories_and_no_transactions(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/")
    bar = page.get_by_role("navigation", name="Tab bar")
    expect(bar.get_by_role("link", name="Categories")).to_be_visible()
    expect(bar.get_by_role("link", name="Transactions")).to_have_count(0)


def test_categories_are_listed_by_name_and_a_row_opens_its_page(signed_in_page: Page, api: Api, books):
    """A sliding switch picks Income or Expense (the owner's choice, 2026-12-20); no month, no figures, no
    note (2026-12-24); a row opens the category's own page, the only place it is changed
    (the owner's choice, 2026-12-24)."""
    page = signed_in_page
    api.post("/categories/", name="Freelance", kind="income", icon="laptop")
    page.goto("/categories")
    income = page.get_by_role("region", name="Income")
    expect(row(income, "Salary")).to_have_text("Salary")
    expect(row(page, "Rent")).to_have_count(0)
    # No explanation under the switch (the owner's choice, 2026-12-23).
    expect(page.locator("main").get_by_role("paragraph")).to_have_count(0)
    names = income.locator("[data-icon-tile] + span > span:first-child").all_text_contents()
    assert names == sorted(names, key=str.lower), names
    tile = row(income, "Salary").locator("[data-icon-tile]").bounding_box()
    name = row(income, "Salary").get_by_text("Salary", exact=True).bounding_box()
    assert tile and name and abs(tile["y"] + tile["height"] / 2 - name["y"] - name["height"] / 2) <= 1, "level"
    page.get_by_role("radio", name="Expense").click()
    page.wait_for_url(re.compile(r"kind=expense"))
    expect(row(page.get_by_role("region", name="Expense"), "Rent")).to_have_count(1)
    expect(row(page, "Salary")).to_have_count(0)
    page.get_by_role("radio", name="Income").click()
    expect(page.locator("main")).not_to_contain_text("₹")
    expect(page.get_by_role("button", name=re.compile("choose a month"))).to_have_count(0)
    page.get_by_role("radio", name="Expense").click()
    row(page, "Rent").click()
    page.wait_for_url(re.compile(rf"/categories/{books['rent']['id']}$"))
    page.get_by_role("banner", name="Top bar").get_by_role("link", name="Categories").click()
    page.wait_for_url(re.compile(r"/categories\?kind=expense$"))  # back on the list it came from
    page.get_by_role("radio", name="Income").click()
    row(page, "Salary").click()
    page.wait_for_url(re.compile(rf"/categories/{books['salary']['id']}$"))
    page.get_by_label("More actions").click()
    page.get_by_role("link", name="Edit", exact=True).click()
    page.wait_for_url(re.compile(rf"/categories/{books['salary']['id']}/edit"))
    expect(page.get_by_text("note")).to_have_count(0)  # a name, an icon and a colour, no note (2026-12-24)
    page.get_by_label("Name").fill("Pay")
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_role("heading", level=1, name="Pay")).to_be_visible()
    page.get_by_role("banner", name="Top bar").get_by_role("link", name="Categories").click()
    expect(row(page, "Pay")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_deleting_from_its_page_asks_first_and_takes_it_off_the_list(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    page.goto("/categories")
    row(page, "Salary").click()
    page.get_by_label("More actions").click()
    page.once("dialog", lambda dialog: dialog.accept())  # the confirmation
    page.get_by_role("button", name="Delete category").click()
    expect(page.get_by_text("Category deleted")).to_be_visible()
    page.wait_for_url(re.compile(r"/categories$"))
    expect(row(page, "Salary")).to_have_count(0)


def test_envelopes_are_added_and_edited_from_the_envelopes_pages(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    shop = books["groceries_envelope"]["id"]
    api.post("/envelopes/moves", to_envelope_id=shop, amount="100")
    page.goto("/envelopes")
    page.locator("main").get_by_role("link", name="Add envelope", exact=True).click()
    page.wait_for_url(re.compile(r"/envelopes/new$"))
    expect(page.get_by_role("heading", name="Add envelope")).to_be_visible()
    page.get_by_label("Name").fill("Treats")
    page.get_by_role("button", name="Add envelope").click()
    page.wait_for_url(re.compile(r"/envelopes$"))
    expect(page.locator("main").get_by_role("link", name=re.compile("^Treats"))).to_be_visible()
    page.locator("main").get_by_role("link", name=re.compile("^Groceries")).click()
    page.wait_for_url(re.compile(r"/envelopes/[0-9a-f-]{36}$"))
    page.get_by_label("More actions").click()
    page.get_by_role("link", name="Edit envelope").click()
    expect(page.get_by_role("heading", name="Edit envelope")).to_be_visible()
    page.get_by_label("Name").fill("Food shop")
    page.get_by_role("button", name="Save changes").click()
    page.wait_for_url(re.compile(rf"/envelopes/{shop}$"))
    expect(page.get_by_role("heading", level=1, name="Food shop")).to_be_visible()


def test_the_add_line_follows_the_list_as_on_accounts(signed_in_page: Page, api: Api, books):
    """Not by the title (the owner's choice, 2026-12-01): one line after the list, as on Accounts."""
    page = signed_in_page
    api.post("/envelopes/moves", to_envelope_id=books["groceries_envelope"]["id"], amount="100")
    for path, name in (
        ("/accounts", "Add account"),
        ("/categories?kind=expense", "Add expense category"),
        ("/envelopes", "Add envelope"),
    ):
        page.goto(path)
        expect(page.locator("main").get_by_role("link", name=name, exact=True)).to_have_count(1)
        assert page.get_by_role("banner", name="Top bar").get_by_role("link", name=name).count() == 0
        link = page.locator("main").get_by_role("link", name=name, exact=True)
        rows = link.locator("xpath=preceding::*[self::a or self::button][1]").bounding_box()  # the last row of the list
        add = link.bounding_box()
        assert rows and add and add["y"] >= rows["y"] + rows["height"] - 1, f"{path}: after the list"
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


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
    expect(page.get_by_role("heading", name="Nothing in February")).to_be_visible()
    page.get_by_role("link", name=re.compile("^Go to ")).click()
    expect(page.get_by_test_id("summary")).to_contain_text("1 transaction")
