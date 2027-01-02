"""The React app's Transactions page in a browser: the details sheet, Delete, the Filter sheet, upcoming and the
rest of a long month
(ports of tests/e2e/test_transactions_page.py and test_side_panel.py)."""

import itertools
import re
from datetime import date, timedelta

import pytest
from playwright.sync_api import Browser, Page, expect

from ..books import leg
from .conftest import Api

TODAY = date.today()


def add(api: Api, books, payee, target, source, amount="100", **extra):
    return api.post(
        "/transactions/",
        payee=payee,
        postings=[leg(books[target], "debit", amount), leg(books[source], "credit", amount)],
        **extra,
    )


def row(page: Page, text: str):
    return page.get_by_role("button", name=re.compile(re.escape(text)))


def open_row(page: Page, text: str):
    """Tap a row on its title: its middle can be the related pill, which opens the other entry."""
    row(page, text).get_by_text(text, exact=True).click()


def sheet(page: Page):
    return page.get_by_role("dialog", name="Transaction details")


def press_delete(page: Page):
    """Delete waits in the sheet's "…" menu, which stays open when the question is answered no."""
    delete = sheet(page).get_by_role("button", name="Delete")
    if not delete.is_visible():
        sheet(page).get_by_label("More actions").click()
    delete.click()


def test_tapping_a_row_opens_the_details_sheet(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    add(api, books, "Swiggy", "food", "card", "597")
    page.goto("/transactions")
    row(page, "Swiggy").click()
    expect(sheet(page)).to_be_visible()
    expect(sheet(page)).to_contain_text("597")
    expect(sheet(page)).to_contain_text("₹597")
    expect(sheet(page).get_by_role("region", name="Account")).to_contain_text("Visa")


def test_the_sheet_closes_with_escape_and_with_a_tap_outside(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    add(api, books, "Swiggy", "food", "card")
    page.goto("/transactions")
    row(page, "Swiggy").click()
    expect(sheet(page).get_by_role("region", name="Account")).to_be_visible()
    page.keyboard.press("Escape")
    expect(sheet(page)).to_be_hidden()
    row(page, "Swiggy").click()
    expect(sheet(page).get_by_role("region", name="Account")).to_be_visible()
    page.wait_for_function("() => document.getAnimations().length === 0")
    page.mouse.click(20, 60)  # on the dimmed page behind it
    expect(sheet(page)).to_be_hidden()


def test_deleting_an_entry_asks_first_and_it_is_gone_for_good(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    add(api, books, "Swiggy", "food", "card")
    page.goto("/transactions")
    row(page, "Swiggy").click()
    asked = []
    page.once("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    press_delete(page)
    assert "cannot be undone" in asked[0]
    assert any(t["payee"] == "Swiggy" for t in api.get("/transactions/")), "dismissing deletes nothing"
    page.once("dialog", lambda d: d.accept())
    press_delete(page)
    expect(row(page, "Swiggy")).to_have_count(0)
    expect(page.get_by_role("status").filter(has_text="Transaction deleted")).to_be_visible()
    assert not any(t["payee"] == "Swiggy" for t in api.get("/transactions/"))


def pick(page: Page, label: str, choice: str):
    filters = page.get_by_role("dialog", name="Filter")
    filters.get_by_role("button", name=re.compile(f"^{label}")).click()
    page.get_by_role("dialog", name=label).get_by_role("button", name=re.compile(re.escape(choice))).first.click()


def test_the_filter_sheet_narrows_the_list_and_each_filter_can_be_removed(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    add(api, books, "Swiggy", "food", "card")
    add(api, books, "Landlord", "rent", "checking", "900")
    page.goto("/transactions")
    expect(page.get_by_test_id("summary")).to_contain_text("transactions")
    page.get_by_role("button", name="Filter", exact=True).click()
    pick(page, "Category", "Groceries")
    page.get_by_role("button", name="Show transactions").click()
    page.wait_for_url(re.compile(r"category="))
    expect(row(page, "Swiggy")).to_have_count(1)
    expect(row(page, "Landlord")).to_have_count(0)
    expect(page.get_by_test_id("summary")).to_contain_text("1 transaction")
    expect(page.get_by_role("button", name="Filter · 1")).to_be_visible()
    page.get_by_role("link", name="Remove the category filter").click()
    expect(row(page, "Landlord")).to_have_count(1)


def test_the_filter_lists_search_as_you_type(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    add(api, books, "Swiggy", "food", "card")
    add(api, books, "Landlord", "rent", "checking", "900")
    page.goto("/transactions")
    page.get_by_role("button", name="Filter", exact=True).click()
    page.get_by_role("button", name=re.compile("^Merchant")).click()
    page.get_by_label("Search merchant").fill("lan")
    expect(page.get_by_role("dialog").get_by_role("button", name="Swiggy")).to_have_count(0)
    page.get_by_role("dialog").get_by_role("button", name="Landlord").click()
    page.get_by_role("button", name="Show transactions").click()
    page.wait_for_url(re.compile(r"merchant=Landlord"))
    expect(row(page, "Landlord")).to_have_count(1)
    assert "account=" not in page.url, "a field left on Any is not sent"


def test_filtering_leaves_the_upcoming_row_closed_when_something_matches(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    add(api, books, "Lunch", "food", "checking", "120")
    ahead = TODAY + timedelta(days=1)
    if ahead.month != TODAY.month:
        pytest.skip("tomorrow is next month: nothing can be upcoming in this one")
    add(api, books, "Soon", "food", "checking", "90", date=str(ahead))
    page.goto("/transactions")
    upcoming = page.locator("details", has_text="1 upcoming")
    expect(upcoming).not_to_have_attribute("open", "")
    page.get_by_role("button", name="Filter", exact=True).click()
    pick(page, "Category", "Groceries")
    page.get_by_role("button", name="Show transactions").click()
    page.wait_for_url(re.compile(r"category="))
    expect(upcoming).not_to_have_attribute("open", "")
    expect(row(page, "Lunch")).to_be_visible()


def shops(api: Api, books, n: int, month: str = "2026-01"):
    for i in range(n):
        api.post(
            "/transactions/",
            payee=f"Shop {i:02d}",
            date=f"{month}-{i % 28 + 1:02d}",
            postings=[leg(books["food"], "debit", "10"), leg(books["checking"], "credit", "10")],
        )


def test_scrolling_down_loads_the_rest_of_the_month_in_place(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    shops(api, books, 30)
    page.goto("/transactions?month=2026-01")
    expect(page.get_by_role("button", name=re.compile(r"^Shop "))).to_have_count(25)
    page.get_by_role("button", name=re.compile(r"^Shop ")).last.scroll_into_view_if_needed()
    expect(page.get_by_role("button", name=re.compile(r"^Shop "))).to_have_count(30)
    expect(page.get_by_text("That is all of January · 30 transactions")).to_be_visible()
    assert page.url.endswith("month=2026-01"), "the address did not change"


def test_deleting_after_scrolling_down_leaves_no_duplicates(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    shops(api, books, 30)
    page.goto("/transactions?month=2026-01")
    page.get_by_role("button", name=re.compile(r"^Shop ")).last.scroll_into_view_if_needed()
    expect(page.get_by_role("button", name=re.compile(r"^Shop "))).to_have_count(30)
    row(page, "Shop 29").click()
    page.once("dialog", lambda d: d.accept())
    press_delete(page)
    expect(page.get_by_role("button", name=re.compile(r"^Shop "))).to_have_count(29)
    names = page.get_by_role("button", name=re.compile(r"^Shop ")).all_inner_texts()
    titles = [n.split("\n")[0] for n in names]
    assert len(titles) == len(set(titles)), "no entry twice"


def test_a_split_entry_with_everything_on_it_fits_a_phone_without_scrolling(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    page.set_viewport_size({"width": 390, "height": 844})
    first = add(api, books, "Big Bazaar", "food", "checking", "450")
    entry = api.post(
        "/transactions/",
        payee="Big Bazaar again",
        comment="Monthly stock-up, new bedsheets",
        tags=["family", "monthly"],
        related_id=first["id"],
        source="gmail",
        external_id="msg-1042",
        postings=[
            leg(books["food"], "debit", "600"),
            leg(books["rent"], "debit", "400"),
            leg(books["checking"], "credit", "1000"),
        ],
    )
    envelope = books["groceries_envelope"]["id"]
    api.put(f"/envelopes/entries/{entry['id']}", parts=[{"envelope_id": envelope, "amount": "700"}])
    page.goto("/transactions")
    open_row(page, "Big Bazaar again")
    slip = sheet(page)
    category = slip.get_by_role("region", name="Category")
    expect(category.get_by_role("button")).to_have_count(2)
    expect(category).to_contain_text("₹600")
    expect(slip.get_by_role("region", name="Envelope")).to_contain_text("Choose an envelope₹300")
    expect(slip.get_by_role("region", name="Related")).to_contain_text("Big Bazaar")
    expect(slip.get_by_role("region", name="Tags")).to_contain_text("monthly")
    expect(slip.get_by_role("region", name="Note")).to_contain_text("Monthly stock-up")
    expect(slip.get_by_role("region", name="Source")).to_have_count(0)
    fits = slip.evaluate("d => d.scrollHeight <= d.clientHeight && d.scrollWidth <= d.clientWidth")
    assert fits, "everything is seen without scrolling"
    for row_ in category.get_by_role("button").all():
        box = row_.bounding_box()
        assert box and box["height"] >= 44, "a row is a full tap target"
    slip.get_by_role("region", name="Related").get_by_role("button").click()
    expect(slip.get_by_role("heading", name="Big Bazaar", exact=True)).to_be_visible()


def test_lines_of_tags_stand_close_and_do_not_look_like_choose(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    page.set_viewport_size({"width": 390, "height": 844})
    api.post(
        "/transactions/",
        payee="Apple",
        tags=["from-email", "online", "subscription", "reimbursable"],
        postings=[leg(books["food"], "debit", "219"), leg(books["checking"], "credit", "219")],
    )
    page.goto("/transactions")
    open_row(page, "Apple")
    slip = sheet(page)
    row_ = slip.get_by_role("region", name="Tags")
    expect(row_.get_by_role("link")).to_have_count(4)
    chips = [chip.bounding_box() for chip in row_.locator("a span").all()]
    lines = sorted({round(box["y"]) for box in chips if box})
    assert len(lines) >= 2, f"the tags take more than one line: {chips}"
    height = chips[0]["height"] if chips[0] else 0
    for above, below in itertools.pairwise(lines):
        assert 6 <= below - above - height <= 10, f"about 8px between two lines of tags: {chips}"
    ground = "e => getComputedStyle(e).backgroundColor"
    choose = slip.get_by_role("region", name="Envelope").get_by_text("Choose")
    assert row_.locator("a span").first.evaluate(ground) != choose.evaluate(ground)
    row_.get_by_role("link", name="subscription").click()
    expect(page).to_have_url(re.compile(r"/transactions\?month=.*&tag=subscription"))


def test_a_long_payee_stays_on_one_line_beside_the_whole_figure(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    page.set_viewport_size({"width": 390, "height": 844})
    long = "Sri Venkateswara Super Market Koramangla"
    add(api, books, "Tea", "food", "checking", "20")
    add(api, books, long, "food", "checking", "124500.75")
    heights = []
    for name in ("Tea", long):
        page.goto("/transactions")
        open_row(page, name)
        title = sheet(page).get_by_role("heading", name=name)
        mark = sheet(page).locator("[data-kind=expense]").bounding_box()
        box = title.bounding_box()
        assert mark and box
        heights.append(box["height"])
        assert mark["y"] < box["y"] + box["height"] / 2 < mark["y"] + mark["height"], "on the mark's line"
    assert heights[0] == heights[1], "never a second line"
    assert title.evaluate("e => e.scrollWidth > e.clientWidth"), "cut short, with ..."
    figure = sheet(page).get_by_text("₹1,24,500.75").first
    # Measured in fractions of a pixel: scrollWidth and clientWidth are rounded, and each its own way.
    hidden = figure.evaluate(
        """e => {
          const text = document.createRange();
          text.selectNodeContents(e);
          const [ink, box] = [text.getBoundingClientRect(), e.getBoundingClientRect()];
          return Math.max(box.left - ink.left, ink.right - box.right);
        }"""
    )
    assert hidden < 1, "the figure is whole"
    fits = sheet(page).evaluate("d => d.scrollWidth <= d.clientWidth")
    assert fits, "nothing sticks out sideways"


def test_the_pill_opens_the_original_and_the_row_opens_its_own_sheet(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    first = add(api, books, "Amazon", "food", "card", "4998")
    api.post(
        "/transactions/",
        payee="Amazon refund",
        related_id=first["id"],
        postings=[leg(books["card"], "debit", "1000"), leg(books["food"], "credit", "1000")],
    )
    page.goto("/transactions")
    pill = page.get_by_role("link", name=re.compile("^Related to an entry of"))
    expect(pill).to_have_count(1)
    expect(pill).to_contain_text("4,998")
    pill.click()
    expect(sheet(page).get_by_role("heading", name="Amazon", exact=True)).to_be_visible()
    page.keyboard.press("Escape")
    expect(sheet(page)).to_be_hidden()
    open_row(page, "Amazon refund")
    expect(sheet(page).get_by_role("heading", name="Amazon refund")).to_be_visible()


@pytest.fixture
def wide_page(browser: Browser, server: str, signed_in_page: Page):
    context = browser.new_context(viewport={"width": 1400, "height": 900}, base_url=server, reduced_motion="reduce")
    context.add_cookies(signed_in_page.context.cookies())
    page = context.new_page()
    page.set_default_timeout(8000)
    yield page
    context.close()


def test_the_details_open_beside_the_list_and_another_row_replaces_them(wide_page: Page, books, api: Api):
    add(api, books, "Big Bazaar", "food", "checking", "120")
    add(api, books, "Landlord", "rent", "checking", "900")
    wide_page.goto("/transactions")
    row(wide_page, "Big Bazaar").click()
    panel = sheet(wide_page)
    expect(panel.get_by_role("heading", name="Big Bazaar")).to_be_visible()
    row(wide_page, "Landlord").click()  # the list is still usable beside the panel
    expect(panel.get_by_role("heading", name="Landlord")).to_be_visible()


def test_the_panel_closes_with_its_cross_and_with_escape(wide_page: Page, books, api: Api):
    add(api, books, "Big Bazaar", "food", "checking", "120")
    wide_page.goto("/transactions")
    row(wide_page, "Big Bazaar").click()
    sheet(wide_page).get_by_role("button", name="Close").click()
    expect(sheet(wide_page)).to_be_hidden()
    row(wide_page, "Big Bazaar").click()
    expect(sheet(wide_page)).to_be_visible()
    wide_page.keyboard.press("Escape")
    expect(sheet(wide_page)).to_be_hidden()


def test_a_phone_keeps_the_bottom_sheet(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    add(api, books, "Big Bazaar", "food", "checking", "120")
    page.goto("/transactions")
    row(page, "Big Bazaar").click()
    expect(sheet(page).get_by_role("button", name="Close")).to_have_count(0)
    box = sheet(page).bounding_box()
    assert box and box["y"] + box["height"] >= 844 - 2, "a phone's sheet sits on the bottom edge"


def test_a_day_across_the_page_end_is_shown_whole_and_once(signed_in_page: Page, books, api: Api):
    """January: the 31st down to the 9th one entry each, the 8th six entries (across a page of 25), then the 7th to the
    1st. The first page finishes the 8th; scrolling down brings the rest; nothing twice, nothing lost."""
    page = signed_in_page
    days = (
        [f"2026-01-{d:02d}" for d in range(31, 8, -1)]
        + ["2026-01-08"] * 6
        + [f"2026-01-{d:02d}" for d in range(7, 0, -1)]
    )
    for i, day in enumerate(days):
        api.post(
            "/transactions/",
            payee=f"Shop {i:02d}",
            date=day,
            postings=[leg(books["food"], "debit", "10"), leg(books["checking"], "credit", "10")],
        )
    page.goto("/transactions?month=2026-01")
    shops = page.get_by_role("button", name=re.compile(r"^Shop "))
    expect(shops).to_have_count(29)
    shops.last.scroll_into_view_if_needed()
    expect(shops).to_have_count(36)
    expect(page.get_by_text("That is all of January")).to_be_visible()
    titles = [t.split("\n")[0] for t in shops.all_inner_texts()]
    assert len(set(titles)) == 36
    # Deleting an entry that arrived later reads every page again: one fewer, none twice.
    shops.last.click()
    page.once("dialog", lambda dialog: dialog.accept())
    press_delete(page)
    expect(shops).to_have_count(35)
    titles = [t.split("\n")[0] for t in shops.all_inner_texts()]
    assert len(set(titles)) == 35


def test_back_after_closing_a_sheet_goes_where_it_went_before(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    add(api, books, "Swiggy", "food", "card")
    page.goto("/accounts")
    page.goto("/transactions")
    row(page, "Swiggy").click()
    expect(sheet(page)).to_be_visible()
    page.keyboard.press("Escape")
    expect(sheet(page)).to_be_hidden()
    page.go_back()
    expect(page).to_have_url(re.compile(r"/accounts$"))
