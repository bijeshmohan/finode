"""Entry lists in day cards (the owner's choice, 2026-12-13: direction B of project files txn-list/): each day is one
card with its heading above; a row leads with the category's bare icon in one column, says a second line only when it
has something the row does not show (a note, a person, where a transfer went), and the hairline between rows starts at
the text."""

import re
from datetime import date, timedelta

import pytest
from playwright.sync_api import Page, expect

from finode.clock import local_today

from ..books import leg


@pytest.fixture
def spent(api, books):
    return _spend(api, books, local_today())


def _spend(api, books, today: date):
    """Two entries on that day and one on the day before."""
    for payee, days, category, amount, note in (
        ("Swiggy", 0, "food", "640", None),
        ("Blue Tokai", 0, "food", "320", "with the team"),
        ("Landlord", 1, "rent", "2500", None),
    ):
        api.post(
            "/transactions/",
            payee=payee,
            comment=note,
            date=(today - timedelta(days=days)).isoformat(),
            postings=[leg(books[category], "debit", amount), leg(books["checking"], "credit", amount)],
        )
    return books


# Each bare icon: its box, the text beside it, the card it sits in and that card's look.
GLYPHS = """() => [...document.querySelectorAll('main [data-icon-glyph]')].map(g => {
  const box = g.getBoundingClientRect(), text = g.nextElementSibling.getBoundingClientRect();
  const card = g.closest('ul'), look = getComputedStyle(card);
  return { left: box.left, width: box.width, middle: box.top + box.height / 2, textMiddle: text.top + text.height / 2,
           card: [...document.querySelectorAll('main ul')].indexOf(card), radius: parseFloat(look.borderTopLeftRadius),
           background: look.backgroundColor, page: getComputedStyle(document.body).backgroundColor };
})"""


def test_each_day_is_a_card_of_rows_led_by_a_bare_icon(signed_in_page: Page, api, books):
    page = signed_in_page
    # The end of last month: on the 1st, the day before today is on another month's list.
    last = local_today().replace(day=1) - timedelta(days=1)
    _spend(api, books, last)
    page.goto(f"/transactions?month={last:%Y-%m}")
    expect(page.locator("main [data-icon-glyph]").first).to_be_visible()
    glyphs = page.evaluate(GLYPHS)
    assert len(glyphs) >= 3, glyphs
    assert len({g["card"] for g in glyphs}) == 2, f"one card a day, {glyphs}"
    assert len({round(g["left"]) for g in glyphs}) == 1, f"the icons stand in one column, {glyphs}"
    for glyph in glyphs:
        assert round(glyph["width"]) == 24, glyph
        assert abs(glyph["middle"] - glyph["textMiddle"]) < 2, f"centred on its text, {glyph}"
        assert glyph["radius"] > 0 and glyph["background"] != glyph["page"], f"on a card, {glyph}"


def test_a_row_says_a_second_line_only_when_it_has_something_new(signed_in_page: Page, spent):
    page = signed_in_page
    page.goto("/transactions")
    swiggy = page.locator("main").get_by_role("button", name=re.compile("^Swiggy"))
    expect(swiggy).to_be_visible()
    expect(swiggy).not_to_contain_text("Groceries")
    expect(swiggy).not_to_contain_text("Checking")
    expect(page.locator("main").get_by_role("button", name=re.compile("^Blue Tokai"))).to_contain_text("with the team")
    expect(page.get_by_role("heading", name=re.compile(r"^Today.*960 spent$"))).to_be_visible()


def test_the_hairline_between_rows_starts_at_the_text(signed_in_page: Page, spent):
    page = signed_in_page
    page.goto("/transactions")
    expect(page.locator("main [data-icon-glyph]").first).to_be_visible()
    lines = page.evaluate(
        """() => [...document.querySelectorAll('main [data-icon-glyph]')].map(g => {
          const row = g.closest('li'), line = getComputedStyle(row, '::before');
          if (line.content === 'none' || line.borderTopStyle !== 'solid') return null;
          return { lineLeft: row.getBoundingClientRect().left + parseFloat(line.left),
                   textLeft: g.nextElementSibling.getBoundingClientRect().left };
        }).filter(Boolean)"""
    )
    assert lines, "no hairline between two rows of a day"
    for line in lines:
        assert abs(line["lineLeft"] - line["textLeft"]) < 2, line
