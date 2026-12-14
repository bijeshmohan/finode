"""Account type icons in a browser: the Accounts page's rows (each in its tile; the type's heading is a quiet label), the new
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
    expect(heading.locator("xpath=..").locator("svg[data-icon]")).to_have_count(0)
    expect(
        page.get_by_role("link", name=re.compile("^Amex")).locator("[data-icon-tile] svg[data-icon='credit-card']")
    ).to_be_visible()
    expect(
        page.get_by_role("link", name=re.compile("^HDFC")).locator("[data-icon-tile] svg[data-icon='banknote']")
    ).to_be_visible()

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
