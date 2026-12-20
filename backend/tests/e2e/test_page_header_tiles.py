"""An account's and a category's own page lead with the same icon tile their rows have, beside the name and its type
line (option A of https://claude.ai/artifact/HGun8TSmv3s7V7jG5v7qDB, the owner's choice, 2026-11-30)."""

from playwright.sync_api import Page, expect

from .conftest import Api


def _tile_leads_the_header(page: Page, name: str, icon: str, sub: str) -> None:
    heading = page.get_by_role("heading", name=name, level=1)
    header = page.locator("header").filter(has=heading)
    tile = header.locator(f"[data-icon-tile] svg[data-icon='{icon}']").locator("xpath=..")
    expect(tile).to_be_visible()
    expect(header.locator("svg[data-icon]")).to_have_count(1)  # the tile is the only icon: no small one by the name
    t, h, s = tile.bounding_box(), heading.bounding_box(), header.get_by_text(sub, exact=True).bounding_box()
    assert t and h and s
    assert t["x"] + t["width"] <= h["x"], "the tile sits left of the name"
    assert abs(s["x"] - h["x"]) < 1, "the type line starts under the name, not under the tile"
    middle = t["y"] + t["height"] / 2
    assert h["y"] < middle < s["y"] + s["height"], "the tile is centred on the name and its type line"


def test_account_page_leads_with_its_tile(signed_in_page: Page, api: Api):
    account = api.post("/accounts/", name="HDFC Savings", type="assets.cash", balance="5000")
    signed_in_page.goto(f"/accounts/{account['id']}")
    _tile_leads_the_header(signed_in_page, "HDFC Savings", "banknote", "Cash")


def test_category_page_leads_with_its_tile(signed_in_page: Page, api: Api):
    category = api.post("/categories/", name="Pantry", kind="expense", icon="shopping-cart")
    signed_in_page.goto(f"/categories/{category['id']}?back=%2Fcategories")
    _tile_leads_the_header(signed_in_page, "Pantry", "shopping-cart", "Expense category")
