"""Icons in a browser: a category's shows on Transactions; an envelope has none, on its form or in a list (2026-12-23)."""

import re
from datetime import date

from playwright.sync_api import Page, expect

from ..books import leg
from .conftest import Api


def test_a_category_shows_its_icon_and_an_envelope_has_none(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    page.goto("/envelopes/new")
    page.get_by_label("Name").fill("Pantry")
    expect(page.get_by_role("button", name=re.compile("icon", re.IGNORECASE))).to_have_count(0)
    page.get_by_role("button", name="Add envelope").click()
    page.wait_for_url(re.compile(r"/envelopes$"))

    pantry = next(e for e in api.get("/views/envelopes")["rows"] if e["name"] == "Pantry")
    api.post(
        "/transactions/",
        date=date.today().isoformat(),
        payee="BigBasket",
        postings=[leg(books["food"], "debit", "250"), leg(books["checking"], "credit", "250")],
        envelopes=[{"envelope_id": pantry["envelope_id"], "amount": "250"}],
    )

    api.post("/envelopes/moves", to_envelope_id=pantry["envelope_id"], amount="300")
    page.goto("/envelopes")
    line = page.locator("main").get_by_role("link", name=re.compile("^Pantry"))
    expect(line).to_be_visible()
    expect(line.locator("svg")).to_have_count(0)

    page.goto("/transactions")
    entry = page.get_by_role("button", name=re.compile("BigBasket"))
    expect(entry).to_be_visible()
    expect(entry.locator("svg").first).to_be_visible()
