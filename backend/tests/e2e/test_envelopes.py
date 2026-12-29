"""Classic envelopes in a browser (docs/developer/reference/budget.md): filling envelopes, a short envelope covered from
Unallocated, and an envelope's own page with its register."""

import re

from playwright.sync_api import Page, expect

from ..books import leg
from .conftest import Api


def test_fill_spend_and_cover(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    page.goto("/envelopes")
    expect(page.get_by_test_id("unallocated-figure")).to_have_text("₹5,000")
    page.get_by_role("button", name="Fill envelopes").click()
    sheet = page.get_by_role("dialog", name="Fill envelopes")
    sheet.get_by_label("Fill Groceries").fill("1200")
    sheet.get_by_role("button", name="Fill envelopes").click()
    expect(page.get_by_test_id("unallocated-figure")).to_have_text("₹3,800")

    api.post(
        "/transactions/",
        postings=[leg(books["rent"], "debit", "300"), leg(books["checking"], "credit", "300")],
        envelopes=[{"envelope_id": books["rent_envelope"]["id"], "amount": "300"}],
    )
    page.reload()
    needs = page.get_by_test_id("needs-you")
    expect(needs.get_by_role("link", name=re.compile("^Rent"))).to_contain_text("−\u202f₹300")
    page.get_by_role("button", name="Cover Rent").click()
    cover = page.get_by_role("dialog", name="Cover Rent")
    cover.get_by_role("button", name="Move money").click()
    expect(page.get_by_role("button", name="Cover Rent")).to_have_count(0)
    expect(page.get_by_test_id("unallocated-figure")).to_have_text("₹3,500")

    page.locator("main").get_by_role("link", name=re.compile("^Groceries")).click()
    page.wait_for_url(re.compile(r"/envelopes/[0-9a-f-]{36}$"))
    expect(page.get_by_test_id("envelope-figure")).to_have_text("₹1,200")
    expect(page.get_by_text("Filled from Unallocated")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "no sideways scrolling"


def test_the_page_starts_with_the_envelopes_when_nothing_needs_you(signed_in_page: Page, api: Api, books):
    """No card saying ₹0 (the owner's choice, 2026-12-23); once too much is allocated, Take back gives it back."""
    page = signed_in_page
    shop = books["groceries_envelope"]["id"]
    api.post("/envelopes/fill", fills={shop: "5000"})
    page.goto("/envelopes")
    row = page.locator("main").get_by_role("link", name=re.compile("^Groceries"))
    expect(row).to_contain_text("₹5,000")
    expect(page.get_by_test_id("needs-you")).to_have_count(0)
    api.post("/envelopes/moves", to_envelope_id=shop, amount="700")
    page.set_viewport_size({"width": 320, "height": 700})
    page.reload()
    expect(page.get_by_test_id("unallocated-figure")).to_have_text("−\u202f₹700")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "no sideways scrolling"
    page.get_by_role("button", name="Take back").click()
    page.get_by_role("dialog", name="Take back").get_by_role("button", name="Move money").click()
    expect(page.get_by_test_id("needs-you")).to_have_count(0)
    expect(row).to_contain_text("₹5,000")


def test_an_entry_on_an_envelope_page_opens_in_its_sheet(signed_in_page: Page, api: Api, books):
    """An entry in the register opens over the envelope's page; it once led to a page that does not exist."""
    page = signed_in_page
    shop = books["groceries_envelope"]["id"]
    api.post("/envelopes/fill", fills={shop: "100"})
    api.post(
        "/transactions/",
        payee="Market",
        postings=[leg(books["food"], "debit", "40"), leg(books["checking"], "credit", "40")],
        envelopes=[{"envelope_id": shop, "amount": "40"}],
    )
    page.goto(f"/envelopes/{shop}")
    page.locator("main").get_by_role("button", name=re.compile("^Market")).click()
    expect(page.get_by_role("dialog")).to_be_visible()
    expect(page.get_by_role("dialog").get_by_text("Market").first).to_be_visible()
    expect(page.get_by_text("Page not found")).to_have_count(0)
    assert re.search(r"/envelopes/[0-9a-f-]{36}\?open=", page.url)


def test_an_envelope_is_merged_into_another(signed_in_page: Page, api: Api, books):
    """Rent becomes part of Groceries: the sheet says what Groceries will hold, and its page opens afterwards."""
    page = signed_in_page
    shop, rent = books["groceries_envelope"]["id"], books["rent_envelope"]["id"]
    api.post("/envelopes/fill", fills={shop: "1200", rent: "300"})
    page.goto(f"/envelopes/{rent}")
    page.get_by_label("More actions").click()
    page.get_by_role("button", name="Merge into…").click()
    sheet = page.get_by_role("dialog", name="Merge Rent")
    sheet.get_by_role("button", name="Into: Choose an envelope").click()
    page.get_by_role("dialog", name="Merge into").get_by_text("Groceries").click()
    expect(sheet.get_by_text("₹1,500")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "no sideways scrolling"
    sheet.get_by_role("button", name="Merge into Groceries").click()
    page.wait_for_url(re.compile(f"/envelopes/{shop}$"))
    expect(page.get_by_test_id("envelope-figure")).to_have_text("₹1,500")
    page.goto("/envelopes")
    expect(page.locator("main").get_by_role("link", name=re.compile("^Groceries"))).to_be_visible()
    expect(page.locator("main").get_by_role("link", name=re.compile("^Rent"))).to_have_count(0)


def test_card_spending_is_kept_in_credit_dues_until_the_bill_is_paid(signed_in_page: Page, api: Api, books):
    """Spending on a card moves its money to Credit Dues by itself. Money moved out of it leaves it short, listed and
    covered with the other short envelopes (2026-12-23)."""
    page = signed_in_page
    shop = books["groceries_envelope"]["id"]
    api.post("/envelopes/fill", fills={shop: "1200"})
    api.post(
        "/transactions/",
        payee="Market",
        postings=[leg(books["food"], "debit", "400"), leg(books["card"], "credit", "400")],
        envelopes=[{"envelope_id": shop, "amount": "400"}],
    )
    page.goto("/envelopes")
    row = page.locator("main").get_by_role("link", name=re.compile("^Credit Dues"))
    expect(row).to_contain_text("₹400")
    expect(page.get_by_test_id("unallocated-figure")).to_have_text("₹3,800")
    api.post(
        "/transactions/",
        payee="Visa bill",
        postings=[leg(books["card"], "debit", "150"), leg(books["checking"], "credit", "150")],
    )
    page.reload()
    expect(row).to_contain_text("₹250")
    expect(page.get_by_test_id("unallocated-figure")).to_have_text("₹3,800")
    row.click()
    expect(page.get_by_test_id("envelope-figure")).to_have_text("₹250")
    expect(page.locator("main").get_by_role("button", name=re.compile("^Visa bill"))).to_be_visible()
    expect(page.get_by_label("More actions")).to_have_count(0), "never renamed, merged or deleted"
    page.locator("main").get_by_role("button", name=re.compile("^Market")).click()
    expect(page.get_by_role("dialog").get_by_text("Market").first).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "no sideways scrolling"
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_be_hidden()
    page.get_by_role("button", name="Move", exact=True).click()
    sheet = page.get_by_role("dialog", name="Move from Credit Dues")
    sheet.get_by_label("Amount").fill("100")
    sheet.get_by_role("button", name="Move money").click()
    expect(sheet.get_by_role("alert")).to_contain_text("it will be short")
    sheet.get_by_role("button", name="Move anyway").click()
    expect(sheet).to_be_hidden()
    page.goto("/envelopes")
    expect(page.get_by_test_id("needs-you").get_by_role("link", name=re.compile("^Credit Dues"))).to_contain_text(
        "−\u202f₹100"
    )
    page.get_by_role("button", name="Cover Credit Dues").click()
    cover = page.get_by_role("dialog", name="Cover Credit Dues")
    cover.get_by_role("button", name="Move money").click()
    expect(cover).to_be_hidden()
    expect(page.get_by_role("button", name="Cover Credit Dues")).to_have_count(0)
    expect(row).to_contain_text("₹250")
