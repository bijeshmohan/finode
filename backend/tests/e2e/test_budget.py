"""The React app's Budgets page in a browser, and a category's page where a row leads to set its amount and move money
(ports of test_budget_page.py, and the head and month pill comparisons step 5 left for Budgets). How a sheet behaves
under a finger and over a keyboard is in test_sheets.py."""

import re
from datetime import date, timedelta

from playwright.sync_api import Page, expect

from ..books import leg
from .conftest import Api

THIS_MONTH = date.today().replace(day=1)
LAST_MONTH = (THIS_MONTH - timedelta(days=1)).replace(day=1)


def ready(page: Page):
    return page.get_by_test_id("ready-figure")


def category(page: Page, name: str):
    return page.locator("main").get_by_role("link", name=re.compile(f"^{name}"))


def assigned(page: Page):
    return page.get_by_label(re.compile("^Assigned in "))


def open_category(page: Page, name: str) -> None:
    """Tap a Budgets row: the category's page for the month."""
    category(page, name).first.click()
    page.wait_for_url(re.compile(r"/categories/[0-9a-f-]{36}\?month="))
    expect(assigned(page)).to_be_visible()


def back_to_budgets(page: Page) -> None:
    page.get_by_role("banner", name="Top bar").get_by_role("link", name="Budgets").click()
    page.wait_for_url(re.compile(r"/budget\?month="))


def assign_on_its_page(page: Page, name: str, amount: str) -> None:
    """Tap a category, type what to assign on its page, save and come back to Budgets."""
    open_category(page, name)
    assigned(page).fill(amount)
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_text("Budget saved")).to_be_visible()
    back_to_budgets(page)


def test_assigning_changes_ready_to_assign_without_a_reload(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/budget")
    expect(ready(page)).to_have_text("₹5,000")
    assign_on_its_page(page, "Groceries", "1200")
    expect(ready(page)).to_have_text("₹3,800")
    open_category(page, "Groceries")
    expect(assigned(page)).to_have_value("1,200.00")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "no sideways scrolling"


def test_copying_last_months_amounts(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    api.put(f"/budget/categories/{books['food']['id']}", month=LAST_MONTH.isoformat(), amount="300")
    api.put(f"/budget/categories/{books['rent']['id']}", month=LAST_MONTH.isoformat(), amount="900")
    page.goto("/budget")
    button = page.get_by_role("button", name=re.compile("^Copy last month's amounts"))
    expect(button).to_contain_text("1,200")
    button.click()
    expect(button).to_have_count(0)
    open_category(page, "Rent")
    expect(assigned(page)).to_have_value("900.00")


def test_a_card_the_budget_includes_is_in_the_sum(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    api.post(
        "/transactions/",
        postings=[leg(books["food"], "debit", "120"), leg(books["card"], "credit", "120")],
    )
    page.goto("/budget")
    page.get_by_label("How what is ready to assign is worked out").click()
    panel = page.get_by_role("region", name="How this is worked out")
    expect(panel).to_contain_text("Set aside for card bills")
    expect(panel).to_contain_text("120")
    assign_on_its_page(page, "Rent", "500")
    expect(ready(page)).to_have_text("₹4,500")
    page.get_by_label("How what is ready to assign is worked out").click()
    expect(panel).to_contain_text("380"), "the sum follows"


def test_rows_read_what_is_left_then_spent_of_what_there_was_with_a_bar_and_no_hairline(
    signed_in_page: Page, api: Api, books
):
    """A Budgets row is its name and what is left ("₹710 left"), then its bar beside "spent of what there was" (2026-12-12,
    the owner's choice from the design audit; it was "spent / what there was", 2026-11-30). The bars part the rows, so
    no hairline between them; the tile sits in the middle of the row."""
    page = signed_in_page
    api.put(f"/budget/categories/{books['rent']['id']}", amount="900")
    api.put(f"/budget/categories/{books['food']['id']}", amount="1000")
    api.post("/transactions/", postings=[leg(books["food"], "debit", "290"), leg(books["checking"], "credit", "290")])
    for width in (390, 1100):
        page.set_viewport_size({"width": width, "height": 800})
        page.goto("/budget")
        expect(category(page, "Groceries")).to_contain_text("710 left")
        expect(category(page, "Groceries")).to_contain_text("290 of 1,000")
        expect(category(page, "Rent")).to_contain_text("900 left")
        expect(category(page, "Rent")).to_contain_text("0 of 900")
        expect(page.locator("main")).not_to_contain_text("spent")
        rows = page.locator("main a:has([data-icon-tile])")
        found = rows.evaluate_all(
            """els => els.map(e => { const r = e.getBoundingClientRect();
                 const t = e.querySelector('[data-icon-tile]').getBoundingClientRect();
                 const bar = e.querySelector('[aria-hidden] > i')?.parentElement.getBoundingClientRect();
                 const name = e.children[1].getBoundingClientRect();
                 const of = e.lastElementChild.getBoundingClientRect();
                 const line = getComputedStyle(e, '::before');
                 return { middle: Math.abs((t.top + t.height / 2) - (r.top + r.height / 2)),
                          bar: bar && [Math.round(bar.left - name.left), Math.round(r.right - of.right),
                                       bar.right <= of.left],
                          hairline: line.content !== 'none' && line.display !== 'none' && line.borderTopStyle === 'solid' };
               })"""
        )
        assert len(found) >= 2, found
        for row in found:
            assert row["middle"] < 2, f"at {width}px: tile centred, {row}"
            assert row["bar"] == [0, 0, True], f"at {width}px: the bar runs from the name to spent-of, {row}"
            assert not row["hairline"], f"at {width}px: the bars part the rows, {row}"


def test_names_and_amounts_line_up(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    delivery = api.post("/categories/", name="Delivery", kind="spending", icon="tag")
    api.put(f"/budget/categories/{books['rent']['id']}", amount="900")
    api.put(f"/budget/categories/{delivery['id']}", amount="100")
    page.goto("/budget")
    expect(category(page, "Rent")).to_be_visible()
    rows = page.locator("main a:has(> [data-icon-tile])")
    lefts = rows.evaluate_all("els => els.map(e => Math.round(e.firstElementChild.getBoundingClientRect().left))")
    # The figures ("spent / what there was", each its own width) end at one edge; the names start at one.
    rights = rows.evaluate_all("els => els.map(e => Math.round(e.children[2].getBoundingClientRect().right))")
    assert len(lefts) >= 2 and len(set(lefts)) == 1, lefts
    assert len(set(rights)) == 1, rights


def test_the_i_opens_the_sum_behind_ready_to_assign(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/budget")
    panel = page.get_by_role("region", name="How this is worked out")
    expect(panel).to_have_count(0)
    page.get_by_label("How what is ready to assign is worked out").click()
    expect(panel).to_contain_text("₹5,000")
    page.get_by_label("How what is ready to assign is worked out").click()
    expect(panel).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_a_categorys_page_reads_as_its_row_and_fits_a_phone(signed_in_page: Page, api: Api, books):
    """What a Budgets row says, its page says in its card (option A of https://claude.ai/artifact/MeLHp64iAQwr8aXPwteqxx,
    the owner's choice, 2026-11-30): what is left, the bar, what was spent of what there was; Save spans the page."""
    page = signed_in_page
    api.put(f"/budget/categories/{books['food']['id']}", amount="1000")
    api.post("/transactions/", postings=[leg(books["food"], "debit", "290"), leg(books["checking"], "credit", "290")])
    for width in (320, 390, 1100):
        page.set_viewport_size({"width": width, "height": 800})
        page.goto("/budget")
        open_category(page, "Groceries")
        expect(page.get_by_text(re.compile("^Left in "))).to_be_visible()
        expect(page.get_by_text("₹710", exact=True)).to_be_visible()
        expect(page.get_by_test_id("budget-spent")).to_have_text("290 spent of 1,000")
        bar = page.get_by_test_id("budget-bar").locator("i").evaluate("e => e.style.width")
        assert bar == "29%", bar
        save = page.get_by_role("button", name="Save").bounding_box()
        field = assigned(page).bounding_box()
        assert save and field and abs(save["width"] - field["width"]) < 40, (save, field)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), width
        expect(page.get_by_role("heading", name="Transactions")).to_be_visible()


def test_a_later_months_budget_is_set_from_its_page(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    later = (THIS_MONTH + timedelta(days=40)).replace(day=1).strftime("%Y-%m")
    page.goto(f"/budget?month={later}")
    assign_on_its_page(page, "Rent", "700")
    assert page.url.endswith(f"/budget?month={later}"), page.url
    expect(category(page, "Rent")).to_contain_text("700")


def test_the_month_pill_sits_on_the_same_line_in_home_and_budgets_heroes(signed_in_page: Page, api: Api, books):
    """Both keep it at the hero's top right (the owner's choice, 2026-12-01)."""
    page = signed_in_page
    api.post(
        "/transactions/",
        postings=[leg(books["food"], "debit", "40"), leg(books["checking"], "credit", "40")],
    )
    for width in (390, 1280):
        page.set_viewport_size({"width": width, "height": 800})
        tops, ends = {}, {}
        for path in ("/", "/budget"):
            page.goto(path)
            pill = page.get_by_role("button", name=re.compile("choose a month"))
            expect(pill).to_have_count(1)
            box = pill.bounding_box()
            assert box
            tops[path], ends[path] = round(box["y"]), round(box["x"] + box["width"])
        assert max(tops.values()) - min(tops.values()) <= 2, (width, tops)
        assert len(set(ends.values())) == 1, (width, ends)


def test_the_head_is_the_same_on_accounts_categories_and_budgets(signed_in_page: Page, books):
    page = signed_in_page
    spots = {}
    # Categories has no hero (the owner's choice, 2026-11-30): only its title lines up.
    for path, label in (
        ("/accounts", "Net worth"),
        ("/categories", None),
        ("/budget", "Ready to assign"),
    ):
        page.goto(path)
        expect(page.get_by_role("banner", name="Top bar").locator("h1")).to_be_visible()
        title = page.get_by_role("banner", name="Top bar").locator("h1").bounding_box()
        # The hero card's own top: the first box with a border around the label.
        top = (
            page.get_by_text(label, exact=True).evaluate(
                "e => { while (e && getComputedStyle(e).borderTopWidth === '0px') e = e.parentElement;"
                " return {y: e.getBoundingClientRect().top} }"
            )
            if label
            else {"y": 0}
        )
        assert title and top
        spots[path] = (round(title["y"]), round(top["y"]))
    assert len({s[0] for s in spots.values()}) == 1, f"the titles line up: {spots}"
    # The titles sit in the top bar (option B, 2026-12-01) and Budgets' month in its hero: the heroes line up.
    assert spots["/accounts"][1] == spots["/budget"][1], f"the heroes line up: {spots}"


def test_move_money_picks_in_our_sheet_with_what_each_has_left(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    api.put(f"/budget/categories/{books['food']['id']}", amount="300")
    api.put(f"/budget/categories/{books['rent']['id']}", amount="50")
    page.goto("/budget/move")
    page.get_by_label("Amount").fill("120")
    page.get_by_role("button", name=re.compile("^From")).click()
    picker = page.get_by_role("dialog", name="From")
    expect(picker.get_by_role("button", name=re.compile("Groceries"))).to_contain_text("300 left")
    picker.get_by_role("button", name=re.compile("Groceries")).click()
    expect(page.get_by_role("button", name=re.compile("^From"))).to_have_text("Groceries")
    page.get_by_role("button", name=re.compile("^To(?! do)")).click()
    page.get_by_role("dialog", name="To").get_by_role("button", name=re.compile("Rent")).click()
    page.get_by_role("button", name="Move money").click()
    page.wait_for_url(re.compile(r"/budget\?month="))
    expect(category(page, "Rent")).to_contain_text("170")
    expect(category(page, "Groceries")).to_contain_text("180")


def test_move_money_without_both_categories_says_so(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/budget/move")
    page.get_by_label("Amount").fill("10")
    page.get_by_role("button", name="Move money").click()
    expect(page.get_by_role("alert")).to_contain_text("Choose the category")


def test_moving_from_a_categorys_page_starts_from_it_and_comes_back(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    api.put(f"/budget/categories/{books['rent']['id']}", amount="300")
    page.goto("/budget")
    open_category(page, "Rent")
    here = page.url
    page.get_by_role("link", name="Move money").click()
    page.wait_for_url(re.compile(r"/budget/move\?"))
    expect(page.get_by_role("button", name=re.compile("^From"))).to_have_text("Rent")
    page.get_by_label("Amount").fill("100")
    page.get_by_role("button", name=re.compile("^To(?! do)")).click()
    page.get_by_role("dialog", name="To").get_by_role("button", name=re.compile("Groceries")).click()
    page.get_by_role("button", name="Move money").click()
    page.wait_for_url(here)
    expect(page.get_by_test_id("budget-spent")).to_have_text("0 spent of 200")
    back_to_budgets(page)
    expect(category(page, "Groceries")).to_contain_text("0 of 100")
