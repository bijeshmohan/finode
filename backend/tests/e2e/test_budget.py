"""A category's page in a browser, now that the monthly Budgets page is gone and envelopes stand apart from categories
(2026-12-19). The Envelopes pages are in
test_envelopes.py; how a sheet behaves under a finger and over a keyboard is in test_sheets.py."""

import re

from playwright.sync_api import Page, expect

from finode.clock import local_today

from ..books import leg
from .conftest import Api


def test_a_categorys_page_fits_a_phone_and_reads_no_envelope(signed_in_page: Page, api: Api, books):
    """Envelopes are apart from categories (2026-12-19): a category's page has its month and entries, no envelope."""
    page = signed_in_page
    api.post("/envelopes/moves", to_envelope_id=books["groceries_envelope"]["id"], amount="1000")
    api.post("/transactions/", postings=[leg(books["food"], "debit", "290"), leg(books["checking"], "credit", "290")])
    for width in (320, 390, 1100):
        page.set_viewport_size({"width": width, "height": 800})
        page.goto(f"/categories/{books['food']['id']}")
        expect(page.get_by_test_id("summary")).to_have_text(f"{local_today():%B} · 1 transaction · 290 spent")
        expect(page.get_by_text(re.compile("^Left in "))).to_have_count(0)
        expect(page.get_by_role("link", name="Fill or move money")).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), width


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
