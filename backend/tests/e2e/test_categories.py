"""The React app's Categories page, a category's page and the category form in a browser (ports of
test_categories_page.py and test_under_picker.py; the comparisons with Budgets wait for step 6)."""

import re
from datetime import date

from playwright.sync_api import Page, expect

from ..books import leg
from .conftest import Api


def spend(api: Api, books, category, amount="300"):
    api.post(
        "/transactions/",
        date=date.today().isoformat(),
        postings=[leg(category, "debit", amount), leg(books["checking"], "credit", amount)],
    )


def row(page: Page, name: str):
    return page.get_by_role("link", name=re.compile(f"^{name}"))


def test_the_tab_bar_has_categories_and_no_transactions(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/")
    bar = page.get_by_role("navigation", name="Tab bar")
    expect(bar.get_by_role("link", name="Categories")).to_be_visible()
    expect(bar.get_by_role("link", name="Transactions")).to_have_count(0)


def test_categories_are_listed_by_name_with_their_note_and_a_category_opens_its_page(
    signed_in_page: Page, api: Api, books
):
    """No month, no figures, the note as the second line (the owner's choice, 2026-11-30, mock-ups
    https://claude.ai/artifact/MeLHp64iAQwr8aXPwteqxx)."""
    page = signed_in_page
    delivery = api.post("/categories/", name="Delivery", kind="spending", icon="tag")
    api.patch(f"/categories/{books['rent']['id']}", details="Flat in Indiranagar, paid on the 5th")
    spend(api, books, delivery, "120")
    page.goto("/categories")
    expect(row(page, "Rent")).to_contain_text("Flat in Indiranagar, paid on the 5th")
    names = page.locator("main a[href^='/categories/']:not([href^='/categories/new'])").evaluate_all(
        "els => els.map(e => e.querySelector('span > span').textContent)"
    )
    assert names == sorted(names, key=str.lower), names
    expect(page.locator("main")).not_to_contain_text("₹")
    expect(page.get_by_label("Choose a month")).to_have_count(0)
    row(page, "Delivery").click()
    page.wait_for_url(re.compile(rf"/categories/{delivery['id']}"))
    expect(page.get_by_role("heading", level=1, name="Delivery")).to_be_visible()
    expect(page.get_by_test_id("budget-spent")).to_have_text("120.00 spent of 0.00")
    expect(page.get_by_role("heading", name="Transactions")).to_be_visible()
    page.locator("main").get_by_role("link", name="Categories").click()
    page.wait_for_url(re.compile(r"/categories$"))


def test_the_earning_tab_and_an_earning_categorys_page(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    api.post(
        "/transactions/",
        date=date.today().isoformat(),
        postings=[leg(books["checking"], "debit", "5000"), leg(books["salary"], "credit", "5000")],
    )
    page.goto("/categories")
    page.get_by_role("radio", name="Earning").click()
    page.wait_for_url(re.compile(r"tab=income"))
    expect(page.locator("main").get_by_role("link", name="Add category")).to_have_attribute(
        "href", "/categories/new?root=income"
    )
    row(page, "Salary").click()
    expect(page.get_by_text(re.compile("^Earned in "))).to_be_visible()
    expect(page.locator("header p").last).to_have_text("₹5,000.00")
    expect(page.get_by_label(re.compile("^Assigned in "))).to_have_count(0)
    page.locator("main").get_by_role("link", name="Categories").click()
    page.wait_for_url(re.compile(r"/categories\?tab=income$"))


def test_a_category_opens_its_page_and_adding_a_transaction_comes_back_to_it(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    rent = books["rent"]["id"]
    spend(api, books, books["rent"], "900")
    page.goto("/categories")
    row(page, "Rent").click()
    page.wait_for_url(re.compile(rf"/categories/{rent}"))
    expect(page.get_by_test_id("budget-spent")).to_have_text("900.00 spent of 0.00")
    expect(
        page.get_by_role("navigation", name="Tab bar").get_by_role("link", name="New transaction")
    ).to_have_attribute("href", f"/transactions/new?category={rent}&back=/categories/{rent}")
    page.get_by_label("More actions").click()
    expect(page.get_by_role("link", name="See in Budgets")).to_be_visible()


def test_the_plus_sits_by_the_title_as_on_accounts(signed_in_page: Page, books):
    page = signed_in_page
    spots = {}
    for path, name in (("/accounts", "Add account"), ("/categories", "Add category")):
        page.goto(path)
        plus = page.locator("main").get_by_role("link", name=name).bounding_box()
        title = page.locator("main h1").first.bounding_box()
        assert plus and title
        assert abs((title["y"] + title["height"] / 2) - (plus["y"] + plus["height"] / 2)) < 4, f"{path}: beside"
        spots[path] = (round(plus["x"]), round(plus["y"]), round(plus["width"]), round(plus["height"]))
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert len(set(spots.values())) == 1, spots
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
    month = page.get_by_label("Choose a month")
    assert month.get_attribute("type") == "month" and month.get_attribute("max") == date.today().strftime("%Y-%m")
    month.fill("2026-02")
    page.wait_for_url(re.compile(r"month=2026-02"))
    expect(page.get_by_text("Earned in February")).to_be_visible()
