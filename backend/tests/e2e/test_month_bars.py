"""The months as bars (the owner's choice, 2026-12-28): six at a time, a tap goes to one, scrolling only looks."""

import os
import re
from datetime import date

import pytest
from playwright.sync_api import Browser, Page, expect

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

        # A page opened on a month brings its bar into view.
        page.goto(path)
        expect(row.locator("[aria-pressed=true]")).to_have_accessible_name(re.compile(f"^{names[0]}, "))
        assert names[0] in row.evaluate(SEEN), path


def test_the_bars_grow_when_a_page_is_opened_and_only_then(browser: Browser, signed_in_page: Page, server: str, year):
    # The other tests ask for less motion, which stops this too.
    context = browser.new_context(
        viewport={"width": 390, "height": 844},
        base_url=server,
        storage_state=signed_in_page.context.storage_state(),
        bypass_csp=True,  # wait_for_function below evals its text in the page, which the app's own policy refuses
    )
    try:
        page = context.new_page()
        page.set_default_timeout(8000)
        page.add_init_script(
            "window.grew = 0; addEventListener('animationstart', e => { if (e.target.matches('[aria-label=Months] *')) grew++ })"
        )
        page.goto("/accounts")
        page.get_by_role("link", name=re.compile("^Checking")).click()
        row = page.get_by_role("group", name="Months", exact=True)
        expect(row).to_be_visible()
        page.wait_for_function("grew > 0")
        expect(row).not_to_have_attribute("data-grow", "yes")

        # Another month, and the way back from a page opened over this one, leave them standing.
        page.evaluate("grew = 0")
        row.get_by_role("button", name=re.compile(f"^{back(2):%B %Y}, ")).click()
        page.wait_for_url(re.compile("month="))
        page.get_by_label("More actions").click()
        page.get_by_role("link", name="Edit", exact=True).click()
        expect(row).not_to_be_visible()
        page.go_back()
        expect(row.locator("[aria-pressed=true]")).to_have_accessible_name(re.compile(f"^{back(2):%B %Y}, "))
        page.wait_for_timeout(300)
        assert page.evaluate("grew") == 0
    finally:
        context.close()


def test_a_long_amount_is_not_cut_at_either_edge(signed_in_page: Page, api: Api, books):
    """The amount over a bar is often wider than the bar, and the row cuts what sticks out of it (2026-12-29)."""
    page = signed_in_page
    api.patch("/profile/", currency="INR")
    for n in range(8):
        api.post(
            "/transactions/",
            date=back(n).isoformat(),
            payee="Shop",
            postings=[
                leg(books["food"], "debit", "88888" if n else "708888"),
                leg(books["checking"], "credit", "88888" if n else "708888"),
            ],
        )
    row = page.get_by_role("group", name="Months", exact=True)
    for width in (320, 390):
        page.set_viewport_size({"width": width, "height": 844})
        for path in (f"/categories/{books['food']['id']}", f"/accounts/{books['checking']['id']}"):
            page.goto(path)
            for n in (0, 5):
                row.get_by_role("button", name=re.compile(f"^{back(n):%B %Y}, ")).click()
                expect(row.locator("[aria-pressed=true]")).to_have_accessible_name(re.compile(f"^{back(n):%B %Y}, "))
                room = row.evaluate("""row => {
                  const words = document.createRange();
                  words.selectNodeContents(row.querySelector('[aria-pressed=true] span span'));
                  const [a, box] = [words.getBoundingClientRect(), row.getBoundingClientRect()];
                  return [words.toString(), a.left - box.left, box.right - a.right];
                }""")
                assert min(room[1:]) > -0.5, (width, path, room)


def test_what_is_owed_has_bars_as_tall_as_any_other_balance(signed_in_page: Page, api: Api, books):
    """A card without its bill days and a loan: their bars were flat, whatever was owed (2026-12-30)."""
    page = signed_in_page
    row = page.get_by_role("group", name="Months", exact=True)
    for kind, name in (("liabilities.cards", "Store card"), ("liabilities.loan", "Car loan")):
        owed = api.post("/accounts/", name=name, type=kind)
        for n in (1, 0):
            api.post(
                "/transactions/",
                date=back(n).isoformat(),
                payee="Shop",
                postings=[leg(books["food"], "debit", "400"), leg(owed, "credit", "400")],
            )
        page.goto(f"/accounts/{owed['id']}")
        expect(row.locator("[aria-pressed=true]")).to_be_visible()
        if out := os.environ.get("OUT"):
            page.wait_for_load_state("networkidle")
            page.screenshot(path=f"{out}/owed-{name.split()[0]}.png")
        tall = row.evaluate("row => [...row.children].map(b => b.querySelector('span > span:last-child').offsetHeight)")
        assert tall[:4] == [4, 4, 4, 4], (name, tall)
        assert tall[5] > 60, (name, tall)
        assert abs(tall[4] * 2 - tall[5]) <= 2, (name, tall)
