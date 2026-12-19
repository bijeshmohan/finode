"""A page opened from another starts at its top, and going back returns to where you were. Without this a page kept
the last page's scroll: on iOS Safari a shorter page then showed as a blank screen until you scrolled up."""

from playwright.sync_api import Page, expect

from ..books import leg
from .conftest import Api


def _long_lists(page: Page, api: Api) -> None:
    page.set_viewport_size({"width": 390, "height": 700})
    for i in range(40):
        # Envelopes (spending) and Categories (income only since 2026-12-19) each get a long list.
        api.post("/categories/", name=f"Env {i:02}", kind="spending", icon="tag")
        api.post("/categories/", name=f"Cat {i:02}", kind="earning", icon="tag")
    page.goto("/categories")
    expect(page.get_by_text("Cat 39")).to_be_visible()


def test_a_page_opened_from_a_scrolled_page_starts_at_its_top(signed_in_page: Page, api: Api):
    page = signed_in_page
    _long_lists(page, api)
    tabs = page.get_by_role("navigation", name="Tab bar")
    tabs.get_by_role("link", name="Envelopes").click()
    # Envelopes itself, not Categories still on screen (it is as long).
    expect(page.get_by_role("banner", name="Top bar").get_by_role("heading", name="Envelopes")).to_be_visible()
    expect(page.get_by_text("Env 39")).to_be_attached()
    page.wait_for_function("document.documentElement.scrollHeight > 2500")
    page.evaluate("window.scrollTo(0, 1500)")
    page.wait_for_function("window.scrollY > 1000")
    tabs.get_by_role("link", name="Categories").click()
    expect(page.get_by_role("banner", name="Top bar").get_by_role("heading", name="Categories")).to_be_visible()
    page.wait_for_timeout(300)
    assert page.evaluate("window.scrollY") == 0


def test_going_back_returns_to_where_you_were(signed_in_page: Page, api: Api):
    page = signed_in_page
    _long_lists(page, api)
    page.evaluate("window.scrollTo(0, 900)")
    page.wait_for_function("window.scrollY > 800")
    page.get_by_role("banner", name="Top bar").get_by_role("link", name="Settings").click()
    expect(page.get_by_role("banner", name="Top bar").get_by_role("heading", name="Settings")).to_be_visible()
    page.go_back()
    expect(page.get_by_text("Cat 39")).to_be_attached()
    page.wait_for_function("window.scrollY > 800")


def test_opening_and_closing_an_entry_keeps_your_place_in_the_list(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    page.set_viewport_size({"width": 390, "height": 700})
    for i in range(40):
        api.post(
            "/transactions/",
            payee=f"Shop {i:02}",
            postings=[leg(books["food"], "debit", "10"), leg(books["checking"], "credit", "10")],
        )
    page.goto("/transactions")
    expect(page.get_by_text("Shop 39", exact=True)).to_be_visible()
    page.wait_for_function("document.documentElement.scrollHeight > 2000")
    page.evaluate("window.scrollTo(0, 1200)")
    page.wait_for_function("window.scrollY > 1000")
    target = page.get_by_text("Shop 10", exact=True)
    target.evaluate("e => e.scrollIntoView({ block: 'center' })")
    page.wait_for_timeout(200)
    place = page.evaluate("window.scrollY")
    assert place > 500
    target.click()
    details = page.get_by_role("dialog", name="Transaction details")
    expect(details).to_be_visible()
    page.wait_for_timeout(300)
    assert page.evaluate("window.scrollY") == place, "the list stays put behind the sheet"
    page.keyboard.press("Escape")
    expect(details).to_be_hidden()
    page.wait_for_timeout(300)
    assert page.evaluate("window.scrollY") == place, "and is where you left it once the sheet closes"
