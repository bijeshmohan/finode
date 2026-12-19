"""Category icons in their tiles (the owner's choice, 2026-11-29: option A of
https://claude.ai/artifact/XKCsATyEgYMPap7giequBM, made 44px with a 24px icon by option A of
https://claude.ai/artifact/TGUcqJ1egHMmvxCEg5yW86): a rounded square on every list that leads with
a category's icon, Envelopes included; each tile centred on its row's text, the tiles of a list in one column, and the
Categories add line's text in line with the names above it. Entry lists lead with a bare icon in day cards since
2026-12-13 (tests/e2e/test_day_cards.py)."""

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
           rowMiddle: row.top + row.height / 2,
           // The card a tile sits on (Home's tiles, 2026-12-13), else the page: each is a list of its own.
           list: t.closest('section[aria-labelledby], section[aria-label]')?.getAttribute('aria-labelledby')
             ?? t.closest('section[aria-label]')?.getAttribute('aria-label') ?? 'page' };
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
            envelopes=[
                {
                    "envelope_id": books[f"{'groceries' if category == 'food' else category}_envelope"]["id"],
                    "amount": amount,
                }
            ],
        )
    api.post("/categories/", name="Freelance", kind="earning", icon="laptop")  # Categories lists income only
    api.post(
        "/envelopes/moves",
        to_envelope_id=books["groceries_envelope"]["id"],
        amount="6000",
        date=today.replace(day=1).isoformat(),
    )
    api.post(
        "/envelopes/moves",
        to_envelope_id=books["rent_envelope"]["id"],
        amount="2500",
        date=today.replace(day=1).isoformat(),
    )
    return books


@pytest.mark.parametrize("path", ["/categories", "/envelopes"])
def test_every_list_leads_with_a_44px_tile_centred_on_its_row_in_one_column(signed_in_page: Page, spent, path: str):
    page = signed_in_page
    page.goto(path)
    expect(page.locator("main [data-icon-tile]").first).to_be_visible()
    tiles = page.evaluate(TILES)
    assert len(tiles) >= 2, path
    for tile in tiles:
        assert (round(tile["width"]), round(tile["height"])) == (44, 44), f"{path}: {tile}"
        assert [round(side) for side in tile["icon"]] == [24, 24], f"{path}: {tile}"
        # An envelope's row has its bar under the text: the tile is centred on the whole row (name, line and bar).
        middle = tile["rowMiddle"] if path == "/envelopes" else tile["textMiddle"]
        assert abs(tile["tileMiddle"] - middle) < 2, f"{path}: centred on its text, {tile}"
    for name in {t["list"] for t in tiles}:
        column = {round(t["left"]) for t in tiles if t["list"] == name}
        assert len(column) == 1, f"{path}: one column in {name}, {tiles}"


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


# Envelopes are left out: their bars part the rows.
@pytest.mark.parametrize("path", ["/categories"])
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
