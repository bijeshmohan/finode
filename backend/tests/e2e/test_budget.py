"""A category's page in a browser, now that the monthly Budgets page is gone (classic envelopes, 2026-12-19): its card
reads what the envelope held that month and leads to the envelope's own page. The Envelopes pages are in
test_envelopes.py; how a sheet behaves under a finger and over a keyboard is in test_sheets.py."""

import re

from playwright.sync_api import Page, expect

from ..books import leg
from .conftest import Api


def test_old_budgets_addresses_open_the_envelopes(signed_in_page: Page, books):
    page = signed_in_page
    for old in ("/budget", "/budget?month=2026-11", "/budget/move"):
        page.goto(old)
        page.wait_for_url(re.compile(r"/envelopes(\?.*)?$"))
        expect(page.get_by_test_id("unallocated-figure")).to_be_visible()


def test_a_categorys_page_reads_its_envelope_and_fits_a_phone(signed_in_page: Page, api: Api, books):
    """What is left, the bar, what was spent of what there was, and the way to the envelope's own page."""
    page = signed_in_page
    api.post("/envelopes/moves", to_category_id=books["food"]["id"], amount="1000")
    api.post("/transactions/", postings=[leg(books["food"], "debit", "290"), leg(books["checking"], "credit", "290")])
    for width in (320, 390, 1100):
        page.set_viewport_size({"width": width, "height": 800})
        page.goto(f"/categories/{books['food']['id']}")
        expect(page.get_by_text(re.compile("^Left in "))).to_be_visible()
        expect(page.get_by_text("₹710", exact=True)).to_be_visible()
        expect(page.get_by_test_id("budget-spent")).to_have_text("290 spent of 1,000")
        bar = page.get_by_test_id("budget-bar").locator("i").evaluate("e => e.style.width")
        assert bar == "29%", bar
        expect(page.get_by_label(re.compile("^Assigned in "))).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), width
        expect(page.get_by_role("heading", name="Transactions")).to_be_visible()
    page.get_by_role("link", name="Fill or move money").click()
    page.wait_for_url(re.compile(rf"/envelopes/{books['food']['id']}$"))
    expect(page.get_by_test_id("envelope-figure")).to_have_text("₹710")


def test_the_head_is_the_same_on_accounts_categories_and_envelopes(signed_in_page: Page, books):
    page = signed_in_page
    spots = {}
    # Categories has no hero (the owner's choice, 2026-11-30): only its title lines up.
    for path, testid in (("/accounts", None), ("/categories", None), ("/envelopes", "unallocated-figure")):
        page.goto(path)
        expect(page.get_by_role("banner", name="Top bar").locator("h1")).to_be_visible()
        title = page.get_by_role("banner", name="Top bar").locator("h1").bounding_box()
        assert title
        spots[path] = round(title["y"])
        if testid:
            expect(page.get_by_test_id(testid)).to_be_visible()
    assert len(set(spots.values())) == 1, f"the titles line up: {spots}"
