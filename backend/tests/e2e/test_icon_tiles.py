"""Category icons in their tiles (the owner's choice, 2026-11-29: option A of
https://claude.ai/artifact/XKCsATyEgYMPap7giequBM, made 44px with a 24px icon by option A of
https://claude.ai/artifact/TGUcqJ1egHMmvxCEg5yW86): a rounded square on every list that leads with
a category's icon, Budgets included; each tile centred on its row's text, the tiles of a list in one column, and the
Categories add line's text in line with the names above it."""

import re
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
  const row = t.parentElement.getBoundingClientRect();
  return { left: box.left, top: box.top, width: box.width, height: box.height, icon: [icon.width, icon.height],
           tileMiddle: box.top + box.height / 2, textMiddle: text.top + text.height / 2,
           rowMiddle: row.top + row.height / 2 };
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
def test_every_list_leads_with_a_44px_tile_centred_on_its_row_in_one_column(signed_in_page: Page, spent, path: str):
    page = signed_in_page
    page.goto(path)
    expect(page.locator("main [data-icon-tile]").first).to_be_visible()
    tiles = page.evaluate(TILES)
    assert len(tiles) >= 2, path
    for tile in tiles:
        assert (round(tile["width"]), round(tile["height"])) == (44, 44), f"{path}: {tile}"
        assert [round(side) for side in tile["icon"]] == [24, 24], f"{path}: {tile}"
        # A Budgets row's second line is its bar: the tile is centred on the whole row (name and bar).
        middle = tile["rowMiddle"] if path == "/budget" else tile["textMiddle"]
        assert abs(tile["tileMiddle"] - middle) < 2, f"{path}: centred on its text, {tile}"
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
    assert box and (round(box["width"]), round(box["height"])) == (44, 44)


def test_every_row_has_two_lines_with_the_accounts_icon_on_the_second(signed_in_page: Page, spent):
    """A row says no more than two lines (the owner's choice, 2026-11-29), so every tile sits the same way; the account
    on the second line has its type's icon, small and on the line's text."""
    page = signed_in_page
    page.goto("/transactions")
    swiggy = page.locator("main").get_by_role("button", name=re.compile("^Swiggy"))
    expect(swiggy).to_contain_text("Checking · Groceries")
    heights = page.evaluate(
        """() => [...document.querySelectorAll('main [data-icon-tile]')].map(t => t.nextElementSibling.children.length)"""
    )
    assert heights and all(n <= 2 for n in heights), heights
    icon = swiggy.locator('[data-icon="landmark"]').bounding_box()
    line = swiggy.get_by_text("Checking · Groceries").bounding_box()
    assert icon and line and round(icon["width"]) == 14
    assert line["y"] <= icon["y"] and icon["y"] + icon["height"] <= line["y"] + line["height"] + 1, (icon, line)


# Each hairline between two rows led by tiles, and the text of the row under it: where each starts and ends.
HAIRLINES = """() => [...document.querySelectorAll('main [data-icon-tile]')].map(t => {
  const row = t.closest('li') || t.parentElement;
  const line = getComputedStyle(row, '::before');
  if (line.content === 'none' || line.borderTopStyle !== 'solid') return null;
  const box = row.getBoundingClientRect();
  return { lineLeft: box.left + parseFloat(line.left), lineRight: box.right - parseFloat(line.right),
           rowRight: box.right, textLeft: t.nextElementSibling.getBoundingClientRect().left,
           tileRight: t.getBoundingClientRect().right };
}).filter(Boolean)"""


# Budgets has no hairline between its rows: its bars part them (tests/e2e/test_budget.py).
@pytest.mark.parametrize("path", ["/", "/transactions", "/categories"])
def test_the_hairline_between_tiled_rows_starts_at_the_text(signed_in_page: Page, spent, path: str):
    page = signed_in_page
    page.goto(path)
    expect(page.locator("main [data-icon-tile]").first).to_be_visible()
    lines = page.evaluate(HAIRLINES)
    assert lines, f"{path}: no hairline between tiled rows"
    for line in lines:
        assert line["lineLeft"] > line["tileRight"], f"{path}: clear of the tile, {line}"
        assert abs(line["lineLeft"] - line["textLeft"]) < 2, f"{path}: from the text, {line}"
        assert abs(line["lineRight"] - line["rowRight"]) < 1, f"{path}: to the row's end, {line}"
