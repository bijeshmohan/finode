"""Category icons in their tiles (the owner's choice, 2026-11-29: option A of
https://claude.ai/artifact/XKCsATyEgYMPap7giequBM): a 40px rounded square with a 22px icon on every list that leads with
a category's icon, Budgets included; each tile centred on its row's text, the tiles of a list in one column, and the
Categories add line's text in line with the names above it."""

from datetime import timedelta

import pytest
from playwright.sync_api import Page, expect

from finode.clock import local_today

from ..books import leg

# Each tile's box, its icon's box, and the box of the text beside it (the tile's next sibling).
TILES = """() => [...document.querySelectorAll('main [data-icon-tile]')].map(t => {
  const box = t.getBoundingClientRect();
  const icon = t.querySelector('svg').getBoundingClientRect();
  const text = t.nextElementSibling.getBoundingClientRect();
  return { left: box.left, top: box.top, width: box.width, height: box.height, icon: [icon.width, icon.height],
           tileMiddle: box.top + box.height / 2, textMiddle: text.top + text.height / 2 };
})"""


@pytest.fixture
def spent(api, books):
    today = local_today()
    for payee, days, category, amount in (("Swiggy", 0, "food", "640"), ("Landlord", 1, "rent", "2500")):
        api.post(
            "/transactions/",
            payee=payee,
            date=(today - timedelta(days=days)).isoformat(),
            postings=[leg(books[category], "debit", amount), leg(books["checking"], "credit", amount)],
        )
    api.put(f"/budget/categories/{books['food']['id']}", amount="6000")
    api.put(f"/budget/categories/{books['rent']['id']}", amount="2500")
    return books


@pytest.mark.parametrize("path", ["/", "/transactions", "/categories", "/budget"])
def test_every_list_leads_with_a_40px_tile_centred_on_its_row_in_one_column(signed_in_page: Page, spent, path: str):
    page = signed_in_page
    page.goto(path)
    expect(page.locator("main [data-icon-tile]").first).to_be_visible()
    tiles = page.evaluate(TILES)
    assert len(tiles) >= 2, path
    for tile in tiles:
        assert (round(tile["width"]), round(tile["height"])) == (40, 40), f"{path}: {tile}"
        assert [round(side) for side in tile["icon"]] == [22, 22], f"{path}: {tile}"
        assert abs(tile["tileMiddle"] - tile["textMiddle"]) < 2, f"{path}: centred on its text, {tile}"
    assert len({round(t["left"]) for t in tiles}) == 1, f"{path}: one column, {tiles}"


def test_the_categories_add_line_lines_up_with_the_names(signed_in_page: Page, spent):
    page = signed_in_page
    page.goto("/categories")
    add = page.get_by_role("link", name="Add category")
    expect(add).to_be_visible()
    left_of = (
        """e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect().left; }"""
    )
    name = page.get_by_text("Groceries", exact=True).first
    text = add.get_by_text("Add category", exact=True)
    assert abs(text.evaluate(left_of) - name.evaluate(left_of)) < 2
    tile = add.locator("[data-icon-tile]")
    expect(tile).to_have_count(1)
    box = tile.bounding_box()
    assert box and (round(box["width"]), round(box["height"])) == (40, 40)
