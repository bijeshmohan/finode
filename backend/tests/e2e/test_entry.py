"""The React app's Add and Edit screen in a browser (ports of test_transaction_form.py, test_account_picker.py,
test_row_category.py and test_tags.py for what the Simple form does)."""

import re

import pytest
from playwright.sync_api import Page, expect

from finode.clock import local_today

from ..books import leg
from .conftest import Api, expect_kind, new_entry, pick_kind


def side(page: Page, title: str):
    return page.locator("main").get_by_role("button", name=re.compile(rf"^{title}\b"))


def choose(page: Page, title: str, label: str):
    side(page, title).click()
    page.get_by_role("dialog", name=title).get_by_role("button", name=re.compile(re.escape(label))).first.click()


def type_payee(page: Page, name: str):
    """Open the payee's field with a tap on its row and type it."""
    field = page.get_by_label("Payee", exact=True)
    if not field.count():
        page.locator("main").get_by_role("button", name=re.compile("^(Add a payee$|Payee: )")).click()
    field.fill(name)


def from_menu(page: Page, label: str):
    """Open a line of the "…" menu: what few entries need."""
    expect(page.get_by_role("button", name="More", exact=True)).to_be_visible()  # the form is there
    page.get_by_role("button", name="More", exact=True).click()
    page.get_by_role("group", name="More to add").get_by_role("button", name=label, exact=True).click()


def offered(page: Page, title: str) -> list[str]:
    side(page, title).click()
    sheet = page.get_by_role("dialog", name=title)
    found = sheet.get_by_role("heading", level=3).all_inner_texts()
    page.keyboard.press("Escape")
    expect(sheet).to_be_hidden()
    return found


def test_the_kind_buttons_narrow_the_pickers(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/transactions/new")
    # The category and the envelope can be said while recording, and need not be (2026-12-24).
    assert offered(page, "Account") == ["Cash", "Credit"]
    assert offered(page, "Category") == ["Expense categories"]
    expect(side(page, "Envelope")).to_contain_text("Optional")
    pick_kind(page, "Income")
    assert offered(page, "Account") == ["Cash", "Credit"]
    assert offered(page, "Category") == ["Income categories"]
    expect(side(page, "Envelope")).to_contain_text("Unallocated")
    pick_kind(page, "Transfer")
    assert offered(page, "From") == ["Cash", "Credit"]
    from_menu(page, "Offer every account")
    expect_kind(page, "")
    assert len(offered(page, "From")) == 5, "no kind offers every account"


def test_the_plus_opens_an_expense(signed_in_page: Page, books, api: Api):
    """The + asks nothing (the owner's choice, 2027-01-02), and no account is chosen or offered ahead of the list."""
    page = signed_in_page
    page.goto("/")
    new_entry(page)
    page.wait_for_url(re.compile(r"/transactions/new$"))
    switch = page.get_by_role("radiogroup", name="Kind")
    expect(switch.get_by_role("radio")).to_have_text(["Income", "Expense", "Transfer"])
    expect_kind(page, "Expense")
    expect(page.get_by_label("Amount", exact=True)).to_be_focused()
    page.keyboard.type("250")
    expect(side(page, "Account")).to_contain_text("Choose")
    choose(page, "Account", "Visa")
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(re.compile(r"/transactions(\?|$)"))
    [entry] = [t for t in api.get("/transactions/") if t["postings"][0]["amount"] == "250.00"]
    assert {(p["side"], p["account_id"]) for p in entry["postings"]} == {
        ("credit", books["card"]["id"]),
        ("debit", books["roots"]["Expenses"]),
    }


def test_a_choice_survives_a_kind_that_still_offers_it(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/transactions/new")
    choose(page, "Account", "Checking")
    pick_kind(page, "Transfer")
    expect(side(page, "From")).to_contain_text("Checking")
    pick_kind(page, "Expense")
    expect(side(page, "Account")).to_contain_text("Checking")


def test_saving_an_expense(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    page.goto("/transactions/new")
    page.get_by_label("Amount", exact=True).fill("250")
    choose(page, "Account", "Checking")
    type_payee(page, "DMart")
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(re.compile(r"/transactions(\?|$)"))
    expect(page.get_by_role("button", name=re.compile("^DMart"))).to_be_visible()
    [entry] = [t for t in api.get("/transactions/") if t["payee"] == "DMart"]
    assert {(p["side"], p["amount"]) for p in entry["postings"]} == {("debit", "250.00"), ("credit", "250.00")}


def test_a_sip_into_an_investment_is_a_plain_transfer(signed_in_page: Page, books, api: Api):
    """Money from the budget into a Reserve crosses the budget's edge: a transfer that needs no category (2026-12-19;
    its envelopes tell the budget). Recording asks nothing about it and nothing waits to be categorised."""
    page = signed_in_page
    fund = api.post("/accounts/", name="Index fund", type="assets.investment")
    page.goto("/transactions/new")
    pick_kind(page, "Transfer")
    page.get_by_label("Amount", exact=True).fill("500")
    choose(page, "From", "Checking")
    choose(page, "To", "Index fund")
    expect(side(page, "What for")).to_have_count(0)
    type_payee(page, "Monthly SIP")
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(re.compile(r"/transactions(\?|$)"))
    [entry] = [t for t in api.get("/transactions/") if t["payee"] == "Monthly SIP"]
    into = next(p for p in entry["postings"] if p["account_id"] == fund["id"])
    assert into["category_id"] is None


def test_swapping_from_and_to_keeps_a_transfer_and_an_expense_has_no_swap(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/transactions/new")
    page.get_by_role("button", name="More", exact=True).click()
    expect(page.get_by_role("button", name="Swap From and To")).to_have_count(0)
    page.keyboard.press("Escape")
    pick_kind(page, "Transfer")
    choose(page, "From", "Checking")
    choose(page, "To", "Cash")
    from_menu(page, "Swap From and To")
    expect(side(page, "From")).to_contain_text("Cash")
    expect(side(page, "To")).to_contain_text("Checking")
    expect_kind(page, "Transfer")


def test_editing_keeps_what_was_recorded(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    entry = api.post(
        "/transactions/",
        payee="Old",
        postings=[leg(books["food"], "debit", "40"), leg(books["checking"], "credit", "40")],
    )
    page.goto(f"/transactions/{entry['id']}/edit")
    expect_kind(page, "Expense")
    expect(page.get_by_label("Amount", exact=True)).to_have_value("40")
    page.get_by_label("Amount", exact=True).fill("55")
    page.get_by_role("button", name="Save changes").click()
    page.wait_for_url(re.compile(r"/transactions(\?|$)"))
    assert {p["amount"] for p in api.get(f"/transactions/{entry['id']}")["postings"]} == {"55.00"}


def test_deleting_from_the_edit_screen_goes_back_to_the_list(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    entry = api.post(
        "/transactions/",
        payee="Gone",
        postings=[leg(books["food"], "debit", "40"), leg(books["checking"], "credit", "40")],
    )
    page.goto(f"/transactions/{entry['id']}/edit")
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Delete transaction").click()
    page.wait_for_url(re.compile(r"/transactions(\?|$)"))
    expect(page.get_by_text("Transaction deleted")).to_be_visible()
    expect(page.get_by_text("transaction not found")).to_have_count(0)


def history(api: Api, books, payee="Swiggy", source="card", target="food"):
    api.post(
        "/transactions/",
        payee=payee,
        postings=[leg(books[target], "debit", "100"), leg(books[source], "credit", "100")],
    )


def chips(page: Page):
    return page.get_by_role("group", name="People you pay").get_by_role("button")


def test_a_payee_chip_fills_the_payee_only_and_closes_the_field(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    history(api, books)
    page.goto("/transactions/new")
    expect(chips(page)).to_have_count(0)
    type_payee(page, "sw")
    chips(page).filter(has_text="Swiggy").click()
    expect(page.get_by_role("button", name="Payee: Swiggy")).to_be_visible()
    expect(page.get_by_label("Payee", exact=True)).to_have_count(0)
    expect(page.get_by_role("button", name="Add a payee")).to_have_count(0)
    expect(chips(page)).to_have_count(0)
    expect(side(page, "Account")).to_contain_text("Choose")


def test_the_chips_narrow_as_you_type(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    history(api, books, "Swiggy")
    history(api, books, "DMart", "checking")
    page.goto("/transactions/new")
    type_payee(page, "dm")
    expect(chips(page)).to_have_count(1)
    expect(chips(page)).to_have_text("DMart")
    type_payee(page, "")
    expect(chips(page)).to_have_count(0)


def test_the_amount_is_focused_at_once_and_the_phones_own_pad_types_it(signed_in_page: Page, books, browser, server):
    """No keypad of finode's own (2026-12-25): the field asks the phone for its number pad."""
    phone = browser.new_context(viewport={"width": 390, "height": 844}, base_url=server, has_touch=True, is_mobile=True)
    try:
        phone.add_cookies(signed_in_page.context.cookies())
        mobile = phone.new_page()
        for page in (signed_in_page, mobile):
            page.goto("/transactions/new")
            expect(page.get_by_label("Amount", exact=True)).to_be_focused()
            expect(page.get_by_label("Amount", exact=True)).to_have_attribute("inputmode", "decimal")
    finally:
        phone.close()


def test_an_amount_cannot_be_typed_with_two_decimal_points_or_letters(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/transactions/new")
    amount = page.get_by_label("Amount", exact=True)
    amount.press_sequentially("12a.3.45")
    expect(amount).to_have_value("12.34")


def test_the_amount_is_grouped_as_it_is_typed_and_the_cursor_stays(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    page.goto("/transactions/new")
    amount = page.get_by_label("Amount", exact=True)
    amount.press_sequentially("1234567")
    expect(amount).to_have_value(re.compile(r"^(12,34,567|1,234,567)$"))
    assert amount.evaluate("e => e.selectionStart") == len(amount.input_value())


def test_add_related_opens_the_form_linked_and_saves_the_link(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    first = api.post(
        "/transactions/",
        payee="Amazon",
        postings=[leg(books["food"], "debit", "4998"), leg(books["card"], "credit", "4998")],
    )
    page.goto(f"/transactions/new?related={first['id']}")
    expect(page.get_by_role("button", name=re.compile("^Related to Amazon"))).to_be_visible()
    page.get_by_label("Amount", exact=True).fill("1000")
    from_menu(page, "Offer every account")
    choose(page, "From", "Groceries")
    choose(page, "To", "Visa")
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(re.compile(r"/transactions(\?|$)"))
    assert any(t.get("related_id") == first["id"] for t in api.get("/transactions/"))


def test_the_menu_relates_an_entry_and_its_line_removes_it(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    history(api, books, "Amazon")
    page.goto("/transactions/new")
    from_menu(page, "Related entry")
    page.get_by_label("Search transactions").fill("ama")
    page.get_by_role("dialog", name="Related to…").get_by_role("button", name=re.compile("Amazon")).click()
    line = page.get_by_role("button", name=re.compile("^Related to Amazon"))
    line.click()
    page.get_by_role("dialog", name="Related entry").get_by_role("button", name="Remove the link").click()
    expect(line).to_have_count(0)


def test_the_date_names_the_day(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/transactions/new")
    expect(page.get_by_label("Date").locator("xpath=..")).to_contain_text(re.compile(r"^Today$"))


def test_an_account_is_chosen_in_a_sheet_and_the_other_side_is_greyed(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/transactions/new")
    pick_kind(page, "Transfer")
    choose(page, "From", "Checking")
    side(page, "To").click()
    sheet = page.get_by_role("dialog", name="To")
    expect(sheet.get_by_role("button", name=re.compile("Checking"))).to_be_disabled()
    expect(sheet.get_by_role("button", name=re.compile("Cash"))).to_be_enabled()


def test_the_chosen_account_is_bold(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/transactions/new")
    choose(page, "Account", "Checking")
    side(page, "Account").click()
    chosen = page.get_by_role("dialog", name="Account").get_by_role("button", name=re.compile("Checking"))
    expect(chosen).to_have_attribute("aria-pressed", "true")
    assert int(chosen.evaluate("e => getComputedStyle(e).fontWeight")) >= 600


def test_pressing_an_option_keeps_the_search_focused_so_the_sheet_does_not_move(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/transactions/new")
    side(page, "Account").click()
    search = page.get_by_role("dialog", name="Account").get_by_label("Search or add new")
    search.click()
    option = page.get_by_role("dialog", name="Account").get_by_role("button", name=re.compile("Checking"))
    box = option.bounding_box()
    assert box
    page.mouse.move(box["x"] + 5, box["y"] + 5)
    page.mouse.down()
    expect(search).to_be_focused()
    page.mouse.up()


def test_choosing_tags_and_making_a_new_one(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    page.goto("/transactions/new")
    page.get_by_label("Amount", exact=True).fill("12")
    choose(page, "Account", "Checking")
    page.get_by_label("Note", exact=True).fill("lunch #work")
    page.keyboard.press("Enter")
    expect(page.get_by_label("Note", exact=True)).to_have_value("lunch #work")
    page.get_by_role("button", name="Add tags").click()
    page.get_by_role("button", name="Find or add a tag").click()
    page.get_by_label("Find or create a tag").fill("2026 goa")
    expect(page.get_by_text("A tag starts with a letter")).to_be_visible()
    page.get_by_label("Find or create a tag").fill("Goa Trip")
    page.get_by_role("button", name="Create goa-trip").click()
    page.get_by_role("button", name="Close the search").click()
    expect(page.get_by_role("button", name="goa-trip", exact=True)).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(re.compile(r"/transactions(\?|$)"))
    newest = api.get("/transactions/")[0]
    assert newest["tags"] == ["goa-trip"] and newest["comment"] == "lunch #work"


def test_editing_an_entry_shows_its_tags_and_saves_the_changes(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    entry = api.post(
        "/transactions/",
        payee="Cafe",
        tags=["work"],
        postings=[leg(books["food"], "debit", "40"), leg(books["checking"], "credit", "40")],
    )
    page.goto(f"/transactions/{entry['id']}/edit")
    page.get_by_role("button", name="Tags: work").click()
    tag = page.get_by_role("group", name="Tags").get_by_role("button", name="work")
    expect(tag).to_have_attribute("aria-pressed", "true")
    tag.click()
    expect(tag).to_have_attribute("aria-pressed", "false")
    page.get_by_role("button", name="Save changes").click()
    page.wait_for_url(re.compile(r"/transactions(\?|$)"))
    assert api.get(f"/transactions/{entry['id']}")["tags"] == []


def test_repeat_and_edit_from_the_sheet(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    api.post(
        "/transactions/",
        payee="DMart",
        postings=[leg(books["food"], "debit", "1286"), leg(books["checking"], "credit", "1286")],
    )
    page.goto("/transactions")
    page.get_by_role("button", name=re.compile("^DMart")).click()
    page.get_by_role("dialog", name="Transaction details").get_by_label("More actions").click()
    page.get_by_role("dialog", name="Transaction details").get_by_role("link", name="Repeat").click()
    page.wait_for_url(re.compile(r"/transactions/new\?repeat="))
    expect(page.get_by_label("Amount", exact=True)).to_have_value("1,286")
    expect(page.get_by_role("button", name="Payee: DMart")).to_be_visible()
    expect(side(page, "Account")).to_contain_text("Checking")
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(re.compile(r"/transactions(\?|$)"))
    assert len([t for t in api.get("/transactions/") if t["payee"] == "DMart"]) == 2
    page.get_by_role("button", name=re.compile("^DMart")).first.click()
    page.get_by_role("dialog", name="Transaction details").get_by_role("link", name="Edit", exact=True).click()
    page.wait_for_url(re.compile(r"/edit\?back="))
    expect(page.get_by_role("button", name="Payee: DMart")).to_be_visible()


def test_a_new_account_can_be_made_from_the_sheet(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    page.goto("/transactions/new")
    side(page, "Account").click()
    page.get_by_role("dialog", name="Account").get_by_role("button", name="＋ New account").click()
    sheet = page.get_by_role("dialog", name="New account")
    expect(sheet).to_be_visible()
    sheet.get_by_label("Name").fill("Kotak")
    sheet.get_by_role("button", name="Add account").click()
    expect(sheet).to_have_count(0)
    expect(side(page, "Account")).to_contain_text("Kotak")
    assert any(a["name"] == "Kotak" for a in api.get("/accounts/"))


def _an_expense(api: Api, books) -> str:
    """An entry to edit, with its category."""
    entry = api.post(
        "/transactions/",
        payee="Edit me",
        postings=[leg(books["food"], "debit", "40"), leg(books["checking"], "credit", "40")],
    )
    return f"/transactions/{entry['id']}/edit"


def test_adding_a_category_from_the_picker(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    page.goto(_an_expense(api, books))
    side(page, "Category").click()
    page.get_by_role("dialog", name="Category").get_by_role("button", name="＋ New category").click()
    sheet = page.get_by_role("dialog", name="New category")
    sheet.get_by_label("Name").fill("Coffee")
    sheet.get_by_role("button", name=re.compile("Choose an icon")).click()
    page.get_by_role("dialog", name="Icon").get_by_role("button", name="coffee").click()
    expect(sheet).to_be_visible()  # choosing an icon closes only the icon sheet
    sheet.get_by_role("button", name="Add category").click()
    expect(sheet).to_have_count(0)
    expect(side(page, "Category")).to_contain_text("Coffee")
    assert any(c["name"] == "Coffee" and c["icon"] == "coffee" for c in api.get("/categories/"))


def test_the_amount_is_a_bare_figure_with_the_rupee_sign_against_it(signed_in_page: Page, books):
    """No box and no ring around the Add screen's amount; the sign muted and right against the digits."""
    app = signed_in_page
    app.goto("/transactions/new")
    field = app.get_by_label("Amount", exact=True)
    field.focus()
    field.fill("250")
    look = field.evaluate(
        "e => { const s = getComputedStyle(e); return [s.borderTopWidth, s.outlineStyle, s.boxShadow]; }"
    )
    assert look == ["0px", "none", "none"], look
    sign = app.locator("main").get_by_text("₹", exact=True).first
    # The sign is muted, raised and smaller than the digits.
    size = "e => parseFloat(getComputedStyle(e).fontSize)"
    assert sign.evaluate(size) < field.evaluate(size), "smaller than the digits"
    # Reduced motion cuts every transition to 0.01ms, not to nothing: a new width is there a frame later (base.css). Both
    # are measured in the same moment, once it is.
    gap, width = field.evaluate(
        """async (e, sign) => {
            await Promise.all(document.getAnimations().map((a) => a.finished));
            const box = e.getBoundingClientRect();
            return [box.x - sign.getBoundingClientRect().right, box.width];
        }""",
        sign.element_handle(),
    )
    assert 0 <= gap <= 16, "the sign sits against the digits"
    assert width < 200, "the field is as wide as what is typed"


def tile(page: Page, title: str):
    return side(page, title).locator("svg").first


def test_an_empty_row_is_words_only_and_a_chosen_one_has_its_icon(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/transactions/new")
    expect(side(page, "Account")).to_contain_text("Choose")
    expect(side(page, "Account").locator("svg")).to_have_count(0)
    choose(page, "Account", "Checking")
    expect(tile(page, "Account")).to_have_attribute("data-icon", "banknote")
    choose(page, "Category", "Groceries")
    expect(tile(page, "Category")).to_have_attribute("data-icon", re.compile("."))


def test_a_category_and_an_envelope_are_chosen_while_recording(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    food = api.post("/envelopes/", name="Eating")
    api.post("/envelopes/moves", to_envelope_id=food["id"], amount="1000")
    page.goto("/transactions/new")
    page.get_by_label("Amount", exact=True).fill("300")
    choose(page, "Account", "Checking")
    choose(page, "Category", "Groceries")
    choose(page, "Envelope", "Eating")
    expect(side(page, "Envelope")).to_contain_text(re.compile("Eating .*700 left"))
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(re.compile(r"/transactions(\?|$)"))
    [entry] = api.get("/transactions/")[:1]
    assert [(p["name"], float(p["amount"])) for p in api.get(f"/envelopes/entries/{entry['id']}")["parts"]] == [
        ("Eating", 300)
    ]
    assert [p["name"] for p in api.get(f"/transactions/{entry['id']}/categories")["parts"]] == ["Groceries"]


def test_the_page_fits_a_phone_without_scrolling_with_several_rows(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/transactions/new")
    page.get_by_label("Amount", exact=True).fill("1000")
    choose(page, "Account", "Checking")
    choose_several(page, "Category", "Groceries", "Rent")
    for box in (page.locator("main"), page.get_by_test_id("entry-card")):
        assert box.evaluate("e => e.scrollWidth <= e.clientWidth"), "nothing scrolls sideways"


def choose_several(page: Page, title: str, *labels: str):
    """Select in the picker, tick these, Done."""
    side(page, title).first.click()
    sheet = page.locator("dialog[open]")
    sheet.get_by_role("button", name="Select", exact=True).click()
    for label in labels:
        option = sheet.get_by_role("button", name=re.compile(re.escape(label))).first
        if option.get_attribute("aria-pressed") != "true":
            option.click()
    sheet.get_by_role("button", name="Done").click()
    expect(sheet).to_have_count(0)


@pytest.mark.parametrize("place", ["account", "category", "envelope", "tag"])
def test_the_plus_fills_in_the_page_it_is_tapped_on_and_comes_back_to_it(
    signed_in_page: Page, books, api: Api, place: str
):
    page = signed_in_page
    envelope = api.post("/envelopes/", name="Eating out")
    api.post(
        "/transactions/",
        payee="Market",
        date=str(local_today()),
        tags=["goa-trip"],
        postings=[leg(books["food"], "debit", "10"), leg(books["checking"], "credit", "10")],
    )
    address, heading, row = {
        "account": (f"/accounts/{books['checking']['id']}", "Checking", ("Account", "Checking")),
        "category": (f"/categories/{books['food']['id']}", "Groceries", ("Category", "Groceries")),
        "envelope": (f"/envelopes/{envelope['id']}", "Eating out", ("Envelope", "Eating out")),
        "tag": (
            f"/transactions?month={local_today():%Y-%m}&tag=goa-trip",
            "Transactions",
            ("Tags: goa-trip", "goa-trip"),
        ),
    }[place]
    page.goto(address)
    expect(page.get_by_role("heading", level=1, name=heading)).to_be_visible()
    if place == "tag":
        expect(page.get_by_role("link", name="Remove the tag filter")).to_be_visible()
    new_entry(page)
    expect(side(page, row[0])).to_contain_text(row[1])
    page.get_by_label("Amount", exact=True).fill("75")
    if place != "account":
        choose(page, "Account", "Checking")
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(f"**{address}")
    saved = api.get("/transactions/")[0]
    assert saved["tags"] == (["goa-trip"] if place == "tag" else [])
