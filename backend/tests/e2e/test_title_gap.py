"""Every page starts the same distance under its title (2026-12-24): its first card, or the switch or line that comes
before it. The distance is `--title-gap` in tokens.css."""

import os
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from finode.clock import local_today

from ..books import leg
from .conftest import Api
from .test_hero_cards import filled, month_end  # noqa: F401 (filled is a fixture)

# From the end of the title (the top bar for a title in it, else the title with its quiet line) to the first card,
# switch, button or line of text, and to the first card.
GAPS = """() => {
  const seen = e => e.checkVisibility({ opacityProperty: true, visibilityProperty: true }) && !e.closest('dialog');
  const probe = document.createElement('div');
  probe.style.background = 'var(--surface)';
  document.body.append(probe);
  const surface = getComputedStyle(probe).backgroundColor;
  probe.remove();
  const box = e => e.getBoundingClientRect();
  const isCard = e => {
    const s = getComputedStyle(e);
    return s.backgroundColor === surface && parseFloat(s.borderTopLeftRadius) > 0 && box(e).width > 300
      && !e.matches('[role=radiogroup], [role=radiogroup] *');
  };
  const title = [...document.querySelectorAll('h1')].find(seen);
  const inPage = document.querySelector('main').contains(title) && !title.closest('[class*=hero_]');
  let end = box(document.querySelector('header[aria-label="Top bar"]')).bottom;
  if (inPage) {
    const block = title.closest('[class*=title_]') ?? title.parentElement;
    end = box(block).bottom;
    // The line that says the page's month and counts its entries belongs to the title (2026-12-25).
    const period = document.querySelector('main [data-testid="summary"]');
    if (period) end = box(period.closest('[class*=filterbar]') ?? period).bottom;
  }
  const all = [...document.querySelectorAll('main *')].filter(e => seen(e) && box(e).height > 0 && box(e).top > end - 1);
  const top = list => list.length ? Math.min(...list.map(e => box(e).top)) - end : null;
  return {
    first: top(all.filter(e => isCard(e) || e.matches('button, [role=radiogroup], p, h2, h3'))),
    card: top(all.filter(isCard)),
  };
}"""


@pytest.fixture
def pages(api: Api, filled) -> dict[str, str]:
    api.post(
        "/transactions/",
        date=local_today().isoformat(),
        payee="Trip",
        tags=["goa"],
        postings=[leg({"id": filled["roots"]["Expenses"]}, "debit", "5"), leg(filled["checking"], "credit", "5")],
    )
    # A card and an envelope never used have no figure on their page (2026-12-27).
    spent = [leg(filled["food"], "debit", "7"), leg(filled["card"], "credit", "7")]
    api.post("/transactions/", date=local_today().isoformat(), payee="Lunch", postings=spent)
    api.post("/envelopes/moves", to_envelope_id=filled["groceries_envelope"]["id"], amount="20")
    # On a month's last day Coming up is an empty page: it looks no further than today.
    coming_up = {"coming-up": "/budget/coming-up"} if local_today() < month_end(local_today()) else {}
    return {
        **coming_up,
        "envelopes": "/envelopes",
        "accounts": "/accounts",
        "categories": "/categories",
        "tags": "/tags",
        "transactions": "/transactions",
        "to-sort": "/envelopes/to-sort",
        "contacts": "/contacts",
        "contact": f"/contacts/{filled['alice']['id']}",
        "account": f"/accounts/{filled['checking']['id']}",
        "card": f"/accounts/{filled['card']['id']}",
        "category": f"/categories/{filled['food']['id']}",
        "envelope": f"/envelopes/{filled['groceries_envelope']['id']}",
        "settings": "/settings",
        "data": "/profile/data",
        "assistants": "/profile/assistants",
    }


# What stands between the title and the first card on purpose: a switch, a list's own controls, a section's heading, or
# the figure of a page without a hero card (2026-12-29).
NOT_A_CARD_FIRST = {"categories", "transactions", "assistants", "category", "account", "card", "envelope"}


@pytest.mark.parametrize("width", [390, 1280])
def test_every_page_starts_the_same_distance_under_its_title(signed_in_page: Page, pages, width):
    page = signed_in_page
    page.set_viewport_size({"width": width, "height": 844})
    found = {}
    for name, path in pages.items():
        page.goto(path)
        expect(page.locator("h1").first).to_be_attached()
        page.wait_for_load_state("networkidle")
        found[name] = page.evaluate(GAPS)
        if out := os.environ.get("OUT"):
            Path(out).mkdir(exist_ok=True)
            page.screenshot(path=f"{out}/{name}-{width}.png", clip={"x": 0, "y": 0, "width": width, "height": 520})
    off = {n: g for n, g in found.items() if g["first"] is None or abs(g["first"] - 16) > 0.5}
    assert not off, f"these pages do not start 16px under their title: {off}"
    late = {n: g["card"] for n, g in found.items() if n not in NOT_A_CARD_FIRST and g["card"] != g["first"]}
    assert not late, f"something stands between the title and the first card: {late}"
