"""An envelope's page shows one month at a time (the owner's choice, 2026-12-25); its money carries over."""

import re
from datetime import timedelta

from playwright.sync_api import Page, expect

from finode.clock import local_today

from .conftest import Api


def test_an_envelopes_month_goes_back_and_only_this_month_fills(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    today = local_today()
    last = today.replace(day=1) - timedelta(days=1)
    food = api.post("/envelopes/", name="Eating")
    for day, amount in ((last, "300"), (today, "50")):
        api.post("/envelopes/moves", to_envelope_id=food["id"], amount=amount, date=day.isoformat())
    page.goto(f"/envelopes/{food['id']}")
    card = page.get_by_role("region", name="Balance")
    expect(page.get_by_test_id("envelope-figure")).to_have_text("₹350")
    expect(card).to_contain_text("Today · started at ₹300")
    expect(page.get_by_test_id("summary")).to_have_text("1 entry")
    expect(card.get_by_role("button", name="Fill")).to_be_visible()

    page.get_by_role("button", name=re.compile("choose a month")).click()
    sheet = page.get_by_role("dialog", name="Choose a month")
    sheet.get_by_role("button", name=str(last.year), exact=True).click()
    sheet.get_by_role("button", name=last.strftime("%B %Y"), exact=True).click()
    page.wait_for_url(re.compile(rf"\?month={last:%Y-%m}$"))
    expect(page.get_by_test_id("envelope-figure")).to_have_text("₹300")
    expect(card).to_contain_text("At the month's end · started at ₹0")
    for name in ("Fill", "Move"):
        expect(card.get_by_role("button", name=name, exact=True)).to_have_count(0)
