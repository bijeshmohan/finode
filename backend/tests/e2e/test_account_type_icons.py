"""Account type icons in a browser: the Accounts page's type headings (bare, blue for the budget's types, grey for the
rest; the accounts under them have none, 2026-12-14), the new
account form's kinds, and a card payment's row on Transactions, which leads with the credit card it went into."""

import re
from datetime import date

from playwright.sync_api import Page, expect

from ..books import leg
from .conftest import Api


def test_account_type_icons(signed_in_page: Page, api: Api):
    page = signed_in_page
    bank = api.post("/accounts/", name="HDFC", type="assets.cash", balance="5000")
    card = api.post("/accounts/", name="Amex", type="liabilities.cards")
    api.post(
        "/transactions/",
        date=date.today().isoformat(),
        payee="Card bill",
        postings=[leg(card, "debit", "300"), leg(bank, "credit", "300")],
    )

    page.goto("/accounts")
    heading = page.get_by_role("heading", name="Credit", level=2)
    expect(heading.locator("xpath=..").locator("[data-icon-glyph] svg[data-icon='credit-card']")).to_be_visible()
    expect(page.get_by_role("link", name=re.compile("^Amex")).locator("svg[data-icon]")).to_have_count(0)
    expect(page.get_by_role("link", name=re.compile("^HDFC")).locator("svg[data-icon]")).to_have_count(0)
    colour = "e => getComputedStyle(e).color"
    ink = page.evaluate(
        "n => { const p = document.createElement('p'); p.style.color = `var(--tint-${n}-ink)`; document.body.append(p);"
        " const c = getComputedStyle(p).color; p.remove(); return c; }",
        "blue",
    )
    assert heading.locator("xpath=..").locator("[data-icon-glyph]").evaluate(colour) == ink, "the budget's types: blue"
    reserve = page.get_by_role("heading", name="Reserve", level=2).locator("xpath=..").locator("[data-icon-glyph]")
    assert reserve.evaluate(colour) != ink, "Reserve and Loan: grey"

    page.goto("/accounts/new")
    kinds = page.get_by_role("radiogroup", name="Kind of account")
    expect(kinds.locator("svg[data-icon]")).to_have_count(4)
    box = kinds.bounding_box()
    assert box and box["width"] <= page.viewport_size["width"], "the four kinds fit across the screen"
    for radio in kinds.get_by_role("radio").all():
        each = radio.bounding_box()
        assert each and each["x"] >= 0 and each["x"] + each["width"] <= page.viewport_size["width"], radio.inner_text()

    page.goto("/transactions")
    row = page.get_by_role("button", name=re.compile("Card bill"))
    expect(row.locator("[data-icon-glyph] svg[data-icon='credit-card']")).to_be_visible()
    # Its second line names both accounts, each with its type's icon: "[bank] HDFC to [card] Amex".
    expect(row).to_contain_text("HDFC to Amex")
    expect(row.locator("svg[data-icon='credit-card']")).to_have_count(2)
    expect(row.locator("svg[data-icon='banknote']")).to_have_count(1)
