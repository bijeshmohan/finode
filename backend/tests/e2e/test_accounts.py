"""The React app's Accounts page and an account's page in a browser (ports of test_accounts_page.py,
test_account_info.py, test_card_bills.py and test_fixed_parents.py)."""

import re
from datetime import UTC, datetime, timedelta
from uuid import UUID

from playwright.sync_api import Locator, Page, expect

from finode.clock import local_today
from finode.models.account import Account
from finode.services.ledger import cards as card_dates

from ..books import leg
from .conftest import Api, new_entry
from .test_entry import type_payee


def cards(page: Page) -> list[str]:
    """The names on the account rows that are shown."""
    return page.locator("main section li a[href^='/accounts/']:not([href*='new'])").evaluate_all(
        "els => els.map(e => e.querySelector('[class*=title]').firstChild.textContent)"
    )


def kind(page: Page, name: str):
    return page.locator("main section").filter(has=page.get_by_role("heading", name=name, exact=True))


def nested(api: Api, books):
    """Three more Cash accounts beside the books' own and its card."""
    api.post("/accounts/", name="HDFC", type="assets.cash", balance="100")
    api.post("/accounts/", name="SBI", type="assets.cash", balance="50")
    api.post("/accounts/", name="Rainy", type="assets.cash")


def picker_sits_on_the_line_under_the_name(page: Page, picker: Locator, hero: Locator) -> None:
    """The month or the cycle is on the line that counts the entries, under the name and above the card (2026-12-25)."""
    count, pill, card = page.get_by_test_id("summary").bounding_box(), picker.bounding_box(), hero.bounding_box()
    name = page.locator("main h1").bounding_box()
    assert count and pill and card and name
    assert abs((count["y"] + count["height"] / 2) - (pill["y"] + pill["height"] / 2)) < 6, "one row: count and pill"
    assert name["y"] + name["height"] <= pill["y"] + 8 and pill["y"] + pill["height"] <= card["y"], "name, line, card"
    assert abs(card["x"] + card["width"] - (pill["x"] + pill["width"])) < 24, "the pill at the right"


def test_every_kind_is_a_list_under_its_heading(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    nested(api, books)
    page.goto("/accounts")
    expect(kind(page, "Cash")).not_to_contain_text("accounts")  # the list shows how many
    assert {"HDFC", "SBI", "Rainy", "Checking", "Cash"} <= set(cards(page))
    assert "Opening Balances" not in cards(page), "Equity is not listed"
    assert page.locator("main details").count() == 0, "nothing folds"
    expect(page.locator("main h2")).to_have_text(["Cash", "Credit", "Reserve", "Loan"])


def test_nothing_scrolls_sideways_however_many_accounts_a_kind_holds(signed_in_page: Page, api: Api, books):
    """The owner's choice (2026-11-24): every account shows in its kind's list, and nothing on the page scrolls
    sideways, on a phone or a desktop."""
    page = signed_in_page
    for number in range(8):
        api.post("/accounts/", name=f"Wallet {number}", type="assets.cash")
    for width in (390, 1280):
        page.set_viewport_size({"width": width, "height": 800})
        page.goto("/accounts")
        wallets = kind(page, "Cash")
        for number in range(8):
            expect(wallets.get_by_role("link", name=re.compile(f"^Wallet {number}"))).to_be_visible()
        assert not page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
        sideways = page.locator("main *").evaluate_all(
            "els => els.filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible'"
            " && getComputedStyle(e).overflowX !== 'hidden' && getComputedStyle(e).overflowX !== 'clip').length"
        )
        assert sideways == 0, f"{sideways} parts scroll sideways at {width}px"
        rows = wallets.locator("li a[href^='/accounts/']:not([href*='new'])")
        assert rows.evaluate_all("els => els.every(e => e.getBoundingClientRect().right <= innerWidth)")


def test_a_types_heading_reads_as_on_the_phones_and_the_accounts_take_the_stage(signed_in_page: Page, api: Api, books):
    """A type's heading as on the phones (the owner's choice, 2026-12-15, replacing option D's small grey label on a
    hairline): the type's icon at full size, its name as a heading in the text colour, at least as large as an
    account's name, and no line; the accounts are just names and balances, with no icon of their own."""
    page = signed_in_page
    nested(api, books)
    for width in (390, 1100):
        page.set_viewport_size({"width": width, "height": 900})
        page.goto("/accounts")
        expect(kind(page, "Cash")).to_be_visible()
        heading = kind(page, "Cash").get_by_role("heading", level=2)
        name = kind(page, "Cash").get_by_role("link", name=re.compile("HDFC")).locator("span span").first
        size = heading.evaluate("e => parseFloat(getComputedStyle(e).fontSize)")
        assert size > name.evaluate("e => parseFloat(getComputedStyle(e).fontSize)"), (
            "the heading is larger than a name"
        )
        text = page.evaluate(
            "() => { const p = document.createElement('p'); p.style.color = 'var(--text)'; document.body.append(p); const c = getComputedStyle(p).color; p.remove(); return c; }"
        )
        assert heading.evaluate("e => getComputedStyle(e).color") == text, "the heading is in the text colour"
        line = heading.evaluate(
            "h => getComputedStyle(h.closest('section').firstElementChild, '::after').borderTopStyle"
        )
        assert line in ("none", ""), "no line runs to the total"
        icon = kind(page, "Cash").locator("[data-icon-glyph] svg").first.bounding_box()
        assert icon and icon["width"] >= 23, f"the type's icon at full size: {icon}"
        assert page.locator("main section li [data-icon-tile], main section li [data-icon-glyph]").count() == 0
        assert page.locator("main section > div:has(> h2) [data-icon-glyph]").count() == 4, "each type's own icon"
        gaps = page.locator("main section").evaluate_all(
            "els => els.slice(1).map((e, i) => Math.round(e.getBoundingClientRect().top - els[i].getBoundingClientRect().bottom))"
        )
        assert gaps and min(gaps) >= 20, f"space between kinds: {gaps}"
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_a_row_opens_the_account(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    nested(api, books)
    page.goto("/accounts")
    kind(page, "Cash").get_by_role("link", name=re.compile("HDFC")).click()
    page.wait_for_url(re.compile(r"/accounts/[0-9a-f-]{36}$"))
    expect(page.get_by_role("heading", level=1, name="HDFC")).to_be_visible()


def test_every_open_account_shows_and_only_closed_ones_are_tucked_away(signed_in_page: Page, api: Api, books, session):
    page = signed_in_page
    old = api.post("/accounts/", name="Old Wallet", parent_id=books["roots"]["Assets"])
    closed = api.post("/accounts/", name="Old Card", parent_id=books["roots"]["Liabilities"])
    api.post(f"/accounts/{closed['id']}/close")
    table = Account.__table__
    session.exec(
        table.update().where(table.c.id == UUID(old["id"])).values(created=datetime.now(UTC) - timedelta(days=30))
    )
    session.commit()
    page.goto("/accounts")
    expect(page.get_by_role("link", name=re.compile("Old Wallet"))).to_be_visible()
    assert "Old Card" not in cards(page)
    page.get_by_role("button", name="Load more").click()
    expect(page.get_by_role("link", name=re.compile("Old Card"))).to_contain_text("closed")
    expect(page.get_by_role("button", name="Load more")).to_have_count(0)


def test_closing_an_account_from_its_page(signed_in_page: Page, books):
    page = signed_in_page
    page.goto(f"/accounts/{books['cash']['id']}")
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_label("More actions").click()
    page.get_by_role("button", name="Close account").click()
    page.wait_for_url(re.compile(r"/accounts$"))
    expect(page.get_by_text("Account closed")).to_be_visible()
    expect(page.get_by_role("link", name=re.compile("Checking"))).to_be_visible()
    assert "Cash" not in cards(page)
    page.get_by_role("button", name="Load more").click()
    expect(page.get_by_role("link", name=re.compile("^Cash closed"))).to_be_visible()


def test_the_rows_of_every_list_are_the_same_width(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    nested(api, books)
    page.goto("/accounts")
    expect(kind(page, "Cash")).to_be_visible()
    widths = page.locator("main section li a[href^='/accounts/']").evaluate_all(
        "els => els.map(e => Math.round(e.getBoundingClientRect().width))"
    )
    assert len(widths) >= 4 and len(set(widths)) == 1, widths


def test_edit_on_an_account_is_in_its_menu(signed_in_page: Page, books):
    page = signed_in_page
    page.goto(f"/accounts/{books['checking']['id']}")
    page.get_by_label("More actions").click()
    expect(page.get_by_role("link", name="Edit", exact=True)).to_have_attribute(
        "href", f"/accounts/{books['checking']['id']}/edit"
    )


def test_scrolling_down_loads_the_rest_in_place(signed_in_page: Page, api: Api, books):
    """A busy month: its entries come a chunk at a time (an account's page shows one month)."""
    page = signed_in_page
    last_month = local_today().replace(day=1) - timedelta(days=1)
    for i in range(70):
        api.post(
            "/transactions/",
            payee=f"Shop {i:02d}",
            date=str(last_month.replace(day=28 - i % 28)),
            postings=[leg(books["food"], "debit", "5"), leg(books["checking"], "credit", "5")],
        )
    page.goto(f"/accounts/{books['checking']['id']}?month={last_month.strftime('%Y-%m')}")
    rows = page.get_by_role("button", name=re.compile(r"^Shop \d\d"))
    expect(rows.first).to_be_visible()
    first = rows.count()
    assert 25 <= first <= 35, first
    expect(page.get_by_text("Shop 69")).to_have_count(0)
    rows.last.scroll_into_view_if_needed()
    expect(rows).not_to_have_count(first)
    rows.last.scroll_into_view_if_needed()
    expect(rows).to_have_count(70)
    titles = {t.split("\n")[0] for t in rows.all_inner_texts()}
    assert len(titles) == 70, "every entry once"


def test_going_back_from_an_account_lands_on_the_accounts_page(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    api.post("/accounts/", name="Visa Gold", type="liabilities.cards", balance="50")
    page.goto("/accounts")
    page.get_by_role("link", name=re.compile("Visa Gold")).click()
    page.wait_for_url(re.compile(r"/accounts/[0-9a-f-]{36}$"))
    expect(page.get_by_role("heading", level=1, name="Visa Gold")).to_be_visible()
    page.get_by_role("banner", name="Top bar").get_by_role("link", name="Accounts").click()
    page.wait_for_url(re.compile(r"/accounts$"))


def test_saving_an_entry_started_from_an_accounts_page_comes_back_to_it(signed_in_page: Page, books):
    page = signed_in_page
    account = books["checking"]["id"]
    page.goto(f"/accounts/{account}")
    expect(page.get_by_role("heading", level=1, name="Checking")).to_be_visible()
    new_entry(page)
    page.wait_for_url(re.compile(r"/transactions/new"))
    page.get_by_label("Amount", exact=True).fill("75")
    type_payee(page, "Corner deli")
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(re.compile(rf"/accounts/{account}$"))
    expect(page.get_by_role("button", name=re.compile("^Corner deli")).first).to_be_visible()


def test_editing_an_entry_from_an_accounts_page_comes_back_to_it(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    account = books["checking"]["id"]
    api.post(
        "/transactions/",
        payee="Corner shop",
        date=str(local_today()),
        postings=[leg(books["food"], "debit", "40"), leg(books["checking"], "credit", "40")],
    )
    page.goto(f"/accounts/{account}")
    page.get_by_role("button", name=re.compile("^Corner shop")).click()
    page.get_by_role("dialog").get_by_role("link", name="Edit", exact=True).click()
    page.wait_for_url(re.compile(r"/transactions/.+/edit\?back="))
    page.get_by_label("Amount", exact=True).fill("45")
    page.get_by_role("button", name="Save changes", exact=True).click()
    page.wait_for_url(re.compile(rf"/accounts/{account}$"))
    expect(page.get_by_role("dialog")).to_have_count(0)


def test_pin_in_the_menu_lists_the_account_in_a_pinned_row_at_the_top(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    nested(api, books)
    hdfc = next(a for a in api.get("/accounts/") if a["name"] == "HDFC")
    page.goto(f"/accounts/{hdfc['id']}")
    bar = page.get_by_role("banner", name="Top bar")
    bar.get_by_label("More actions").click()
    bar.get_by_role("button", name="Pin to top").click()
    expect(page.get_by_text("Pinned", exact=True)).to_be_visible()  # the toast
    page.goto("/accounts")
    expect(page.locator("main h2").first).to_have_text("Pinned")
    kind(page, "Pinned").get_by_role("link", name=re.compile("HDFC")).click()
    bar.get_by_label("More actions").click()
    bar.get_by_role("button", name="Unpin").click()
    expect(page.get_by_text("Unpinned", exact=True)).to_be_visible()
    page.goto("/accounts")
    expect(page.locator("main h2").first).not_to_have_text("Pinned")


def test_the_description_opens_from_the_i_and_gives_way_to_the_menu(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    checking = books["checking"]
    response = page.request.patch(
        f"/api/accounts/{checking['id']}", data={"details": "The salary account"}, headers=api.headers
    )
    assert response.ok, response.text()
    page.goto(f"/accounts/{checking['id']}")
    note = page.get_by_text("The salary account")
    expect(note).to_be_hidden()
    page.get_by_label("About Checking").click()
    expect(note).to_be_visible()
    page.get_by_label("More actions").click()
    expect(note).to_be_hidden()
    expect(page.get_by_role("button", name="Close account")).to_be_visible()
    # The menu opens under the top bar, over the name: closing it gives the "i" back.
    page.get_by_label("More actions").click()
    expect(page.get_by_role("button", name="Close account")).to_be_hidden()
    page.get_by_label("About Checking").click()
    expect(note).to_be_visible()


def test_no_description_means_no_i(signed_in_page: Page, books):
    page = signed_in_page
    page.goto(f"/accounts/{books['cash']['id']}")
    expect(page.get_by_role("heading", level=1, name="Cash")).to_be_visible()
    expect(page.get_by_label("About Cash")).to_have_count(0)


def test_pay_bill_opens_the_form_with_the_card_and_the_amount(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    card = api.post("/accounts/", name="Amex", parent_id=books["roots"]["Liabilities"], statement_day=1, due_day=20)
    api.post(
        "/transactions/",
        payee="Flights",
        date=str(local_today() - timedelta(days=75)),
        postings=[leg(books["food"], "debit", "1250"), leg(card, "credit", "1250")],
    )
    page.goto(f"/accounts/{card['id']}")
    expect(page.get_by_role("region", name="Balance and bill")).to_contain_text("1,250")
    page.get_by_role("link", name="Pay bill").click()
    page.wait_for_url(re.compile(r"/transactions/new"))
    expect(page.get_by_label("Amount", exact=True)).to_have_value("1,250")
    expect(page.get_by_role("button", name=re.compile("^To(?! do)"))).to_contain_text("Amex")


def test_an_empty_page_offers_the_types(signed_in_page: Page):
    """Before the first account each type says what it holds and opens the form on it (the owner's choice, 2026-12-25)."""
    page = signed_in_page
    page.goto("/accounts")
    rows = page.locator("main li")
    expect(rows).to_have_count(4)
    expect(rows.nth(0)).to_contain_text("Bank accounts, cash and wallets")
    expect(page.get_by_test_id("accounts-hero")).to_have_count(0)
    rows.nth(1).get_by_role("link").click()
    expect(page.get_by_role("radio", name="Credit")).to_have_attribute("aria-checked", "true")


def test_one_add_line_after_the_lists_and_none_in_them(signed_in_page: Page, api: Api, books):
    """An add line under every list was tapped by accident (2026-11-28), so there is one; since 2026-12-01 (the owner's
    choice) it is not by the title but after the last list. The form asks for the type."""
    page = signed_in_page
    nested(api, books)
    page.goto("/accounts")
    expect(page.locator("main h2").first).to_be_visible()
    assert page.locator("main section").get_by_role("link", name=re.compile("^Add")).count() == 0
    assert page.get_by_role("banner", name="Top bar").get_by_role("link", name=re.compile("^Add")).count() == 0
    add = page.locator("main").get_by_role("link", name="Add account")
    expect(add).to_have_count(1)
    last = page.locator("main section").last.bounding_box()
    box = add.bounding_box()
    assert last and box and box["y"] >= last["y"] + last["height"] - 1, "after the last list"
    assert box["height"] >= 44, f"a full tap target: {box}"
    add.click()
    page.wait_for_url(re.compile(r"/accounts/new$"))
    for name in ("Cash", "Credit", "Reserve", "Loan"):
        expect(page.get_by_role("radio", name=name)).to_have_attribute("aria-checked", "false")


# ---- the account form ----------------------------------------------------------------------------------


def chip(page: Page, name: str):
    return page.get_by_role("radiogroup", name="Kind of account").get_by_role("radio", name=name, exact=True)


def test_the_days_are_asked_only_for_credit(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/accounts/new")
    days = page.get_by_label("Statement day")
    expect(chip(page, "Credit")).to_be_visible()
    expect(days).to_have_count(0)
    chip(page, "Credit").click()
    expect(days).to_be_visible()
    chip(page, "Cash").click()
    expect(days).to_have_count(0)
    chip(page, "Credit").click()
    page.get_by_label("Name").fill("Amex")
    page.get_by_label("Statement day").fill("10")
    page.get_by_label("Payment due day").fill("28")
    page.get_by_role("button", name="Add account").click()
    page.wait_for_url(re.compile(r"/accounts/[0-9a-f-]{36}$"))
    expect(page.get_by_role("region", name="Balance and bill")).to_contain_text("Statement on")


def test_a_new_account_without_a_kind_is_told_to_choose_one(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/accounts/new")
    page.get_by_label("Name").fill("Nowhere")
    page.get_by_role("button", name="Add account").click()
    expect(page.get_by_role("alert")).to_contain_text("kind")


# The gap between a figure's "+" and its amount, in px: the "+" text node's right edge to the amount's left edge.
PLUS_GAP = """row => {
  const figure = row.querySelector('[class*=figure]');
  const walker = document.createTreeWalker(figure, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) if (walker.currentNode.textContent.trim()) nodes.push(walker.currentNode);
  const plus = nodes.findIndex(n => n.textContent.trim().startsWith('+'));
  const rect = n => { const r = document.createRange(); r.selectNodeContents(n); return r.getBoundingClientRect(); };
  return rect(nodes[plus + 1]).left - rect(nodes[plus]).right;
}"""


def test_a_small_amount_in_keeps_its_plus_beside_it_over_a_wider_balance(signed_in_page: Page, api: Api, books):
    """A small amount coming in over a much wider running balance: its "+" stays next to the amount, not at the
    balance's left edge (the owner's report, 2026-11-29)."""
    page = signed_in_page
    api.post(
        "/transactions/",
        date=local_today().isoformat(),
        payee="Refund",
        postings=[leg(books["checking"], "debit", "4"), leg(books["salary"], "credit", "4")],
    )
    page.goto(f"/accounts/{books['checking']['id']}")
    row = page.get_by_role("button", name=re.compile("Refund"))
    expect(row).to_contain_text("4")
    assert row.evaluate(PLUS_GAP) < 2, "the +₹ sits right beside the amount"


def test_a_cards_page_shows_one_billing_cycle_picked_in_its_hero(signed_in_page: Page, api: Api, books):
    """The owner's choice (2026-11-29, option B): the cycle selector sits in the hero card's top row, as the month pill
    does elsewhere; the card and the list follow it."""
    page = signed_in_page
    today = local_today()
    day = 15 if today.day != 15 else 16  # never today: today's own entry would close with today's statement
    card = api.post("/accounts/", name="Regalia", parent_id=books["roots"]["Liabilities"], statement_day=day, due_day=5)
    this_end = card_dates.next_statement(day, today)
    last_end = card_dates.last_statement(day, today)
    for payee, on, amount in (("Older", card_dates.cycle_start(day, last_end), "300"), ("Newer", today, "40")):
        api.post(
            "/transactions/",
            payee=payee,
            date=on.isoformat(),
            postings=[leg(books["food"], "debit", amount), leg(card, "credit", amount)],
        )
    page.goto(f"/accounts/{card['id']}")
    hero = page.get_by_role("region", name="Balance and bill")
    expect(hero).to_contain_text("Statement on")
    expect(hero).to_contain_text("40")
    expect(page.get_by_role("button", name=re.compile("Newer"))).to_be_visible()
    expect(page.get_by_role("button", name=re.compile("Older"))).to_have_count(0)
    picker = page.get_by_role("button", name=re.compile("choose a cycle"))
    picker_sits_on_the_line_under_the_name(page, picker, hero)
    expect(hero.get_by_role("button", name=re.compile("previous|next", re.I))).to_have_count(0)

    picker.click()
    page.get_by_role("dialog", name="Choose a cycle").get_by_role("button", name=re.compile("Statement")).first.click()
    page.wait_for_url(re.compile(rf"\?cycle={last_end.isoformat()}$"))
    expect(hero).to_contain_text(f"Statement of {last_end.day} {last_end.strftime('%b')}")
    expect(hero).to_contain_text("300")
    expect(page.get_by_role("button", name=re.compile("Older"))).to_be_visible()
    expect(page.get_by_role("button", name=re.compile("Newer"))).to_have_count(0)
    expect(hero.get_by_role("link", name="Pay bill")).to_be_visible()

    picker.click()
    page.get_by_role("dialog", name="Choose a cycle").get_by_role("button", name=re.compile("Today")).click()
    page.wait_for_url(re.compile(rf"/accounts/{card['id']}$"))
    expect(hero).to_contain_text("Statement on")
    assert this_end > today


def test_a_bank_accounts_page_shows_one_month_picked_in_its_hero(signed_in_page: Page, api: Api, books):
    """The owner's choice (2026-11-29, option A): the month pill sits in the hero card's top row, as on every page; the card
    shows the balance at the month's end with the money in and out, and the list holds only that month."""
    page = signed_in_page
    today = local_today()
    last_month = (today.replace(day=1) - timedelta(days=1)).replace(day=10)
    for payee, on, amount in (("Earlier", last_month, "300"), ("Newer", today, "40")):
        api.post(
            "/transactions/",
            payee=payee,
            date=on.isoformat(),
            postings=[leg(books["food"], "debit", amount), leg(books["checking"], "credit", amount)],
        )
    page.goto(f"/accounts/{books['checking']['id']}")
    hero = page.get_by_role("region", name="Balance")
    expect(hero).to_contain_text("Today ·")
    expect(hero).to_contain_text("Money out40")
    expect(page.get_by_role("button", name=re.compile("Newer"))).to_be_visible()
    expect(page.get_by_role("button", name=re.compile("Earlier"))).to_have_count(0)
    picker = page.get_by_role("button", name=re.compile("choose a month"))
    picker_sits_on_the_line_under_the_name(page, picker, hero)

    picker.click()
    sheet = page.get_by_role("dialog", name="Choose a month")
    sheet.get_by_role("button", name=str(last_month.year), exact=True).click()
    sheet.get_by_role("button", name=last_month.strftime("%B %Y"), exact=True).click()
    page.wait_for_url(re.compile(rf"\?month={last_month.strftime('%Y-%m')}$"))
    expect(hero).to_contain_text("Money out300")
    expect(page.get_by_role("button", name=re.compile("Earlier"))).to_be_visible()
    expect(page.get_by_role("button", name=re.compile("Newer"))).to_have_count(0)

    picker.click()
    page.get_by_role("dialog", name="Choose a month").get_by_role("button", name="Back to this month").click()
    page.wait_for_url(re.compile(rf"/accounts/{books['checking']['id']}$"))
    expect(hero).to_contain_text("Today ·")
