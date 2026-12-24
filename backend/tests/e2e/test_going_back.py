"""Going back to a list, by the page's own way or the browser's, returns to the same place in it (2026-12-24)."""

import re

import pytest
from playwright.sync_api import Page, expect

from ..books import leg
from .conftest import Api


def scrolled(page: Page) -> int:
    return page.evaluate("Math.round(window.scrollY)")


def expect_place(page: Page, place: int):
    """The page is where it was left (a row may have gone or changed its height: a few pixels do not matter)."""
    page.wait_for_function("place => Math.abs(window.scrollY - place) < 20", arg=place)


def deep_in_a_month(page: Page, api: Api, books) -> int:
    """A month of 60 entries, scrolled past its first part, with the details of one far down open."""
    for i in range(60):
        api.post(
            "/transactions/",
            payee=f"Shop {i:02d}",
            date=f"2026-01-{28 - i // 3:02d}",
            postings=[leg(books["food"], "debit", "10"), leg(books["checking"], "credit", "10")],
        )
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/transactions?month=2026-01")
    rows = page.get_by_role("button", name=re.compile(r"^Shop "))
    expect(rows).to_have_count(27)
    rows.last.scroll_into_view_if_needed()
    page.wait_for_function("() => document.querySelectorAll('main li button').length > 40")
    rows.nth(40).scroll_into_view_if_needed()
    place = scrolled(page)
    assert place > 1500, place
    rows.nth(40).click()
    expect(page.get_by_role("dialog", name="Transaction details")).to_be_visible()
    return place


@pytest.mark.parametrize("way", ["saved", "closed", "browser"])
def test_an_entry_goes_back_to_its_place_in_the_list(signed_in_page: Page, books, api: Api, way: str):
    page = signed_in_page
    place = deep_in_a_month(page, api, books)
    page.get_by_role("dialog", name="Transaction details").get_by_role("link", name="Edit").click()
    save = page.get_by_role("button", name=re.compile("^Save"))
    expect(save).to_be_visible()
    if way == "saved":
        save.click()
    elif way == "closed":
        page.get_by_role("link", name="Close").click()
    else:
        page.go_back()
        page.go_back()
    expect(page).to_have_url(re.compile(r"/transactions\?month=2026-01$"))
    expect_place(page, place)


def test_an_account_goes_back_to_its_place_among_the_accounts(signed_in_page: Page, api: Api):
    page = signed_in_page
    for i in range(30):
        api.post("/accounts/", name=f"Bank {i:02d}", type="assets.cash", balance="0")
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/accounts")
    page.get_by_role("link", name=re.compile("Bank 25")).scroll_into_view_if_needed()
    place = scrolled(page)
    assert place > 500, place
    page.get_by_role("link", name=re.compile("Bank 25")).click()
    expect(page).to_have_url(re.compile("/accounts/.+"))
    expect(page.get_by_role("heading", name="Bank 25")).to_be_visible()
    assert scrolled(page) == 0, "a page opened anew starts at its top"
    page.get_by_label("Top bar").get_by_role("link", name="Accounts").click()
    expect(page).to_have_url(re.compile("/accounts$"))
    expect_place(page, place)


def test_a_category_goes_back_to_its_place_on_the_same_side_of_the_switch(signed_in_page: Page, api: Api):
    page = signed_in_page
    for i in range(30):
        api.post("/categories/", name=f"Kind {i:02d}", kind="expense", icon="tag")
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/categories?kind=expense")
    page.get_by_role("link", name="Kind 25").scroll_into_view_if_needed()
    place = scrolled(page)
    assert place > 300, place
    page.get_by_role("link", name="Kind 25").click()
    expect(page.get_by_role("heading", level=1, name="Kind 25")).to_be_visible()
    # An edit on the way: saved, it returns to the category, and from there back to the list.
    page.get_by_label("More actions").click()
    page.get_by_role("link", name="Edit", exact=True).click()
    page.get_by_label("Name").fill("Kind 25 again")
    page.get_by_role("button", name=re.compile("^Save")).click()
    expect(page.get_by_role("heading", level=1, name="Kind 25 again")).to_be_visible()
    page.get_by_label("Top bar").get_by_role("link", name="Categories").click()
    expect(page).to_have_url(re.compile(r"/categories\?kind=expense$"))
    expect_place(page, place)
    expect(page.get_by_role("link", name="Kind 25 again")).to_be_in_viewport()
