"""The months as bars (the owner's choice, 2026-12-28): six at a time, a tap goes to one, scrolling only looks."""

import os
import re
from datetime import date

import pytest
from playwright.sync_api import Page, expect

from finode.clock import local_today

from ..books import leg
from .conftest import Api


def back(months: int) -> date:
    """The first of the month this many months ago."""
    at = local_today().year * 12 + local_today().month - 1 - months
    return date(at // 12, at % 12 + 1, 1)


@pytest.fixture
def year(api: Api, books) -> dict:
    """Groceries in each of the last fourteen months, 100 more every month, from an account and an envelope."""
    api.post("/envelopes/moves", to_envelope_id=books["groceries_envelope"]["id"], amount="3000")
    for n in range(14):
        api.post(
            "/transactions/",
            date=back(n).isoformat(),
            payee="Shop",
            postings=[
                leg(books["food"], "debit", str(1400 - n * 100)),
                leg(books["checking"], "credit", str(1400 - n * 100)),
            ],
            envelopes=[{"envelope_id": books["groceries_envelope"]["id"], "amount": str(1400 - n * 100)}],
        )
    return books


# Which bars are in view, by their month.
SEEN = """row => {
  const box = row.getBoundingClientRect();
  return [...row.children].filter(b => {
    const r = b.getBoundingClientRect();
    return r.left > box.left - 1 && r.right < box.right + 1;
  }).map(b => b.getAttribute('aria-label').split(',')[0]);
}"""


def test_a_tap_goes_to_a_month_and_scrolling_only_looks(signed_in_page: Page, year):
    page = signed_in_page
    names = [f"{back(n):%B %Y}" for n in range(14)]
    for path in (
        "/transactions",
        f"/categories/{year['food']['id']}",
        f"/accounts/{year['checking']['id']}",
        f"/envelopes/{year['groceries_envelope']['id']}",
    ):
        page.goto(path)
        row = page.get_by_role("group", name="Months", exact=True)
        expect(row.locator("[aria-pressed=true]")).to_have_accessible_name(re.compile(f"^{names[0]}, "))
        assert row.evaluate(SEEN) == names[5::-1], path
        if out := os.environ.get("OUT"):
            page.wait_for_load_state("networkidle")
            page.screenshot(path=f"{out}/bars-{path.split('/')[1]}.png")

        # Scrolled to the oldest: nothing else on the page changes.
        address = page.url
        row.evaluate("row => { row.scrollLeft = 0 }")
        expect(row.get_by_text(str(back(13).year), exact=True)).to_be_visible()
        assert row.evaluate(SEEN) == names[13:7:-1], path
        assert page.url == address

        row.get_by_role("button", name=re.compile(f"^{names[10]}, ")).click()
        page.wait_for_url(re.compile(rf"month={back(10):%Y-%m}"))
        expect(row.locator("[aria-pressed=true]")).to_have_accessible_name(re.compile(f"^{names[10]}, "))
        assert row.evaluate(SEEN) == names[13:7:-1], path  # they stay where they were
        if out := os.environ.get("OUT"):
            page.wait_for_load_state("networkidle")
            page.screenshot(path=f"{out}/bars-{path.split('/')[1]}-older.png")

        # A month chosen from the pill brings its bar into view.
        page.get_by_role("button", name=re.compile("choose a month")).click()
        page.get_by_role("button", name="Back to this month").click()
        expect(row.locator("[aria-pressed=true]")).to_have_accessible_name(re.compile(f"^{names[0]}, "))
        assert names[0] in row.evaluate(SEEN), path
