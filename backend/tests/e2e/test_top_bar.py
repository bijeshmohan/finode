"""The top bar's left side is the page's own (option B of https://claude.ai/artifact/3K1JhtWgR85CTmKz8bj2kw, the
owner's choice, 2026-12-01): a main page's title (Home's greeting), or the back link of a page opened
from another. The name finode stays only in the sidebar."""

import re

import pytest
from playwright.sync_api import Page, expect

from .conftest import Api

BAR_FITS = """() => {
  const bar = document.querySelector('header[aria-label="Top bar"]');
  const h1 = bar.querySelector('h1');
  const kids = [...bar.querySelectorAll('h1, a, button')].filter(e => e.offsetParent).map(e => e.getBoundingClientRect());
  const box = bar.getBoundingClientRect();
  return {
    clipped: h1 ? h1.scrollWidth > h1.clientWidth : false,
    inside: kids.every(k => k.left >= box.left - 1 && k.right <= box.right + 1),
    apart: kids.every((a, i) => kids.every((b, j) => i >= j || a.right <= b.left + 1 || b.right <= a.left + 1)),
  };
}"""


@pytest.mark.parametrize("width", [360, 390])
def test_a_main_pages_title_fits_in_the_bar(signed_in_page: Page, api: Api, books, width: int):
    page = signed_in_page
    api.patch("/profile/", first_name="Bijesh")
    page.set_viewport_size({"width": width, "height": 800})
    bar = page.get_by_role("banner", name="Top bar")
    for path, title in (
        ("/", re.compile(r"^Good (morning|afternoon|evening), Bijesh$")),
        ("/envelopes", "Envelopes"),
        ("/budget", "Budgets"),
        ("/accounts", "Accounts"),
        ("/categories", "Categories"),
        ("/transactions", "Transactions"),
        ("/settings", "Settings"),
    ):
        page.goto(path)
        expect(bar.get_by_role("heading", level=1, name=title)).to_be_visible()
        expect(bar).not_to_contain_text("finode")
        fits = page.evaluate(BAR_FITS)
        assert fits == {"clipped": False, "inside": True, "apart": True}, f"{path} at {width}px: {fits}"


def test_a_page_opened_from_another_has_its_way_back_in_the_bar_and_its_title_on_the_page(
    signed_in_page: Page, api: Api, books
):
    page = signed_in_page
    page.set_viewport_size({"width": 390, "height": 800})
    account = api.post("/accounts/", name="HDFC Savings", type="assets.cash", balance="5000")
    page.goto(f"/accounts/{account['id']}")
    bar = page.get_by_role("banner", name="Top bar")
    expect(page.locator("main h1")).to_have_text("HDFC Savings")
    back = bar.get_by_role("link", name="Accounts")
    expect(back).to_be_visible()
    assert page.locator("main").get_by_role("link", name="Accounts").count() == 0, "no second row for the way back"
    title, way_back = page.locator("main h1").bounding_box(), back.bounding_box()
    assert title and way_back and way_back["y"] + way_back["height"] <= title["y"]
    back.click()
    page.wait_for_url(re.compile(r"/accounts$"))


def test_on_a_wide_screen_the_bar_keeps_the_title_and_the_sidebar_the_name(signed_in_page: Page, books):
    page = signed_in_page
    page.set_viewport_size({"width": 1280, "height": 800})
    page.goto("/budget")
    bar = page.get_by_role("banner", name="Top bar")
    expect(bar.get_by_role("heading", level=1, name="Budgets")).to_be_visible()
    expect(bar.get_by_role("button", name="To do")).to_be_hidden()
    expect(page.get_by_role("complementary").get_by_role("link", name="finode")).to_be_visible()
    title, hero = bar.locator("h1").bounding_box(), page.get_by_text("Ready to assign", exact=True).bounding_box()
    assert title and hero and abs(title["x"] - hero["x"]) < 24, "the bar sits over the page's column"
