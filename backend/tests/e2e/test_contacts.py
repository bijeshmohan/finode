"""The React app's Contacts pages in a browser (ports of test_contacts.py's Contacts-page tests): a contact's short-hands to
the Add screen, undoing an entry, the figures, what evens out by itself, and the rows and head beside the other pages'."""

import re

from playwright.sync_api import Page, expect

from .conftest import Api, pick_kind


def alice_of(api: Api, name: str = "Alice") -> dict:
    return api.post("/contacts/", name=name)


def lend(api: Api, books: dict, who: dict, amount: str = "500") -> dict:
    return api.post(
        f"/contacts/{who['id']}/transfers",
        direction="sent",
        purpose="loan",
        amount=amount,
        account_id=books["checking"]["id"],
    )


def side(page: Page, title: str):
    return page.locator("main").get_by_role("button", name=re.compile(f"^{title}"))


def choose(page: Page, title: str, label: str):
    side(page, title).click()
    page.get_by_role("dialog", name=title).get_by_role("button", name=re.compile(re.escape(label))).first.click()


def figure(page: Page):
    return page.get_by_test_id("contact-figure")


def note(page: Page):
    """The line under the rows saying what a transfer with a contact does."""
    return page.get_by_test_id("contact-note")


def test_with_everyone_archived_they_can_still_be_reached(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    who = alice_of(api)
    api.post(
        f"/contacts/{who['id']}/transfers",
        direction="sent",
        purpose="gift",
        amount="500",
        account_id=books["checking"]["id"],
    )
    api.delete(f"/contacts/{who['id']}")
    page.goto("/contacts")
    expect(page.get_by_role("heading", name="Everyone is archived")).to_be_visible()
    page.get_by_role("link", name="Show archived").click()
    page.locator("main").get_by_role("link", name=re.compile("^Alice")).click()
    expect(page.locator("main h1")).to_contain_text("Alice")


def test_lend_from_a_contacts_page(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    who = alice_of(api)
    family = api.post("/envelopes/", name="Family")
    page.goto(f"/contacts/{who['id']}")
    expect(page.locator("main h1")).to_have_text("Alice")
    expect(page.get_by_role("heading", name="Nothing with Alice yet")).to_be_visible()
    page.get_by_role("link", name="Lend", exact=True).click()
    page.wait_for_url("**/transactions/new**")
    page.get_by_label("Amount", exact=True).fill("500")
    expect(side(page, "Into")).to_contain_text("Alice")  # the short-hand filled the contact in
    choose(page, "From", "Checking")
    # Lent from their page, it starts outside the budget (the owner's rule, 2026-12-30).
    expect(page.get_by_role("switch", name="Inside budget")).not_to_be_checked()
    choose(page, "Envelope", "Family")
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(f"**/contacts/{who['id']}")
    expect(page.get_by_text("Alice owes you", exact=True)).to_be_visible()
    expect(figure(page)).to_contain_text("500")
    checking = next(a for a in api.get("/accounts/") if a["name"] == "Checking")
    assert float(checking["balance"]) == 4500
    now = api.get(f"/contacts/{who['id']}")
    assert (float(now["receivable"]), float(now["receivable_outside"])) == (0, 500)
    held = next(e for e in api.get("/views/envelopes")["short"] if e["envelope_id"] == family["id"])
    assert float(held["balance"]) == -500


def test_borrow_from_a_contacts_page_can_be_put_inside_the_budget(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    who = alice_of(api)
    page.goto(f"/contacts/{who['id']}")
    page.get_by_role("link", name="Borrow", exact=True).click()
    page.wait_for_url("**/transactions/new**")
    page.get_by_label("Amount", exact=True).fill("500")
    choose(page, "Into", "Checking")
    inside = page.get_by_role("switch", name="Inside budget")
    expect(inside).not_to_be_checked()
    expect(side(page, "Envelope")).to_contain_text("Unallocated")
    inside.click()
    expect(inside).to_be_checked()
    expect(side(page, "Envelope")).to_have_count(0)
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(f"**/contacts/{who['id']}")
    expect(page.get_by_text("You owe Alice", exact=True)).to_be_visible()
    now = api.get(f"/contacts/{who['id']}")
    assert (float(now["payable"]), float(now["payable_outside"])) == (500, 0)


def test_settle_opens_the_add_screen_with_what_is_owed(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    who = alice_of(api)
    lend(api, books, who)
    page.goto(f"/contacts/{who['id']}")
    page.get_by_role("link", name="Settle", exact=True).click()
    page.wait_for_url("**/transactions/new**")
    expect(page.get_by_label("Amount", exact=True)).to_have_value("500")
    expect(side(page, "From")).to_contain_text("Alice")  # they pay you back
    expect(note(page)).to_have_text("Alice pays back in full.")
    page.get_by_label("Amount", exact=True).fill("200")
    expect(note(page)).to_have_text("Alice pays back 200 of the 500 owed to you.")
    page.get_by_label("Amount", exact=True).fill("800")
    expect(note(page)).to_contain_text("The other 300 is borrowed")
    choose(page, "Into", "Checking")
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(f"**/contacts/{who['id']}")
    expect(page.get_by_text("You owe Alice")).to_be_visible()
    expect(figure(page)).to_contain_text("300")


def test_lending_from_the_add_screen_with_a_transfer(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    who = alice_of(api)
    page.goto("/transactions/new")
    page.get_by_label("Amount", exact=True).fill("300")
    pick_kind(page, "Transfer")
    # The note is hidden, but its live region is already in the page, so a screen reader reads it out when it appears.
    expect(note(page)).to_be_hidden()
    expect(note(page)).to_have_attribute("aria-live", "polite")
    choose(page, "From", "Checking")
    choose(page, "Into", "Alice")
    expect(note(page)).to_be_hidden()  # a new loan: nothing is paid back
    expect(page.get_by_role("switch", name="Inside budget")).to_be_checked()
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()
    page.wait_for_url(re.compile(r"/transactions$"))
    assert float(api.get(f"/contacts/{who['id']}")["receivable"]) == 300


def test_an_expense_edited_into_a_loan_says_so(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    who = alice_of(api)
    entry = api.post(
        "/transactions/",
        payee="Cab",
        postings=[
            {"category_id": books["food"]["id"], "side": "debit", "amount": "300"},
            {"account_id": books["checking"]["id"], "side": "credit", "amount": "300"},
        ],
    )
    page.goto(f"/transactions/{entry['id']}/edit")
    pick_kind(page, "Transfer")
    choose(page, "Into", "Alice")
    expect(note(page)).to_be_hidden()  # a new loan: nothing is paid back
    expect(page.get_by_role("switch", name="Inside budget")).to_be_checked()
    page.get_by_role("button", name="Save changes").click()
    page.wait_for_url(lambda url: "/edit" not in url)
    assert float(api.get(f"/contacts/{who['id']}")["receivable"]) == 300


def test_reversing_an_entry_asks_first(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    who = alice_of(api)
    lend(api, books, who)
    page.goto(f"/contacts/{who['id']}")
    expect(figure(page)).to_contain_text("500")
    page.locator("main").get_by_role("button", name=re.compile("^Loan")).first.click()
    sheet = page.get_by_role("dialog", name="Loan")
    expect(sheet).to_be_visible()
    page.once("dialog", lambda dialog: dialog.dismiss())
    sheet.get_by_role("button", name="Reverse").click()
    expect(figure(page)).to_contain_text("500")  # declined: still there
    page.once("dialog", lambda dialog: dialog.accept())
    sheet.get_by_role("button", name="Reverse").click()
    expect(sheet).to_have_count(0)
    expect(page.get_by_role("heading", name="Nothing with Alice yet")).to_be_visible()
    expect(page.get_by_text("Reversed. It is as if it never happened.")).to_be_visible()
    assert api.get(f"/accounts/{books['checking']['id']}")["balance"] == "5000.00", "the money lent came back"


def test_a_reverse_refused_stays_in_the_sheet(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    who = alice_of(api)
    lend(api, books, who, amount="50")
    api.post(
        f"/contacts/{who['id']}/settlements",
        direction="received",
        amount="20",
        account_id=books["checking"]["id"],
    )
    page.goto(f"/contacts/{who['id']}")
    page.locator("main").get_by_role("button", name=re.compile("^Loan")).first.click()
    sheet = page.get_by_role("dialog", name="Loan")
    page.once("dialog", lambda dialog: dialog.accept())
    sheet.get_by_role("button", name="Reverse").click()
    expect(sheet.get_by_role("alert")).to_contain_text("settle")
    expect(sheet).to_be_visible()


def test_the_figures_carry_the_rupee_sign_and_the_short_hands_sit_on_one_row(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    who = alice_of(api)
    lend(api, books, who)
    api.patch(f"/categories/{books['food']['id']}", details="The market and the shop")  # two lines, as a contact's
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/contacts")
    expect(page.get_by_test_id("contacts-figure")).to_contain_text("₹")
    page.goto(f"/contacts/{who['id']}")
    expect(figure(page)).to_contain_text("₹")
    links = [page.get_by_role("link", name=n, exact=True) for n in ("Expense", "Lend", "Borrow", "Settle")]
    tops = {round(link.bounding_box()["y"]) for link in links}
    assert len(tops) == 1, "Expense, Lend, Borrow and Settle are on one row"
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "no sideways scrolling"


def test_what_two_contacts_owe_each_other_evens_out_by_itself(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    who = alice_of(api)
    checking = books["checking"]["id"]
    lend(api, books, who, amount="23000")
    api.post(
        f"/contacts/{who['id']}/transfers",
        direction="received",
        purpose="borrowing",
        amount="23000",
        account_id=checking,
    )
    page.goto("/contacts")
    row = page.locator("main").get_by_role("link", name=re.compile("^Alice"))
    expect(row).not_to_contain_text("each way")
    row.click()
    expect(page.get_by_text("All settled up")).to_be_visible()
    expect(page.locator("main")).to_contain_text("Evened out")


def test_the_rows_match_the_other_pages(signed_in_page: Page, api: Api, books):
    """The Contacts rows are the Categories rows."""
    page = signed_in_page
    who = alice_of(api)
    lend(api, books, who)
    api.post(
        "/transactions/",
        postings=[
            {
                "account_id": books["roots"]["Expenses"],
                "category_id": books["food"]["id"],
                "side": "debit",
                "amount": "40",
            },
            {"account_id": books["checking"]["id"], "side": "credit", "amount": "40"},
        ],
    )
    # A category row is a name alone (2026-12-24), as tall as a contact's two lines.
    api.post("/categories/", name="Freelance", kind="income", icon="tag")
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/contacts")
    contact_row = page.locator("main").get_by_role("link", name=re.compile("^Alice")).bounding_box()
    page.goto("/categories")
    category_row = page.locator("main").get_by_role("link", name=re.compile("^Freelance")).bounding_box()
    assert contact_row and category_row and abs(contact_row["height"] - category_row["height"]) <= 2


def test_add_a_contact_from_the_empty_list(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/contacts")
    page.get_by_role("link", name="Add contact").click()
    page.get_by_label("Name").fill("Alice")
    page.get_by_role("button", name="Add contact").click()
    page.wait_for_url(re.compile(r"/contacts/[0-9a-f-]{36}$"))
    expect(page.locator("main h1")).to_have_text("Alice")
    expect(page.get_by_role("heading", name="Nothing with Alice yet")).to_be_visible()
    expect(page.get_by_text("Contact added")).to_be_visible()


def test_a_new_contact_can_start_with_an_opening_balance(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    page.goto("/contacts/new")
    page.get_by_label("Name").fill("Alice")
    page.get_by_role("button", name="Already owes you, or is owed?").click()
    page.get_by_label("Amount").fill("4000")
    page.get_by_role("button", name="Add contact").click()
    page.wait_for_url(re.compile(r"/contacts/[0-9a-f-]{36}$"))
    expect(page.get_by_text("Alice owes you")).to_be_visible()
    expect(figure(page)).to_contain_text("4,000")
    expect(page.locator("main")).to_contain_text("Opening balance")
    page.get_by_label("More actions").click()
    page.get_by_role("link", name="Add an opening balance").click()
    page.get_by_text("You owe Alice").click()
    page.get_by_label("Amount").fill("1000")
    page.get_by_role("button", name="Add opening balance").click()
    page.wait_for_url(re.compile(r"/contacts/[0-9a-f-]{36}$"))
    expect(figure(page)).to_contain_text("3,000")
    assert float(next(a for a in api.get("/accounts/") if a["name"] == "Checking")["balance"]) == 5000


def test_a_bad_opening_amount_leaves_nobody_behind(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    page.goto("/contacts/new")
    page.get_by_label("Name").fill("Alice")
    page.get_by_role("button", name="Already owes you, or is owed?").click()
    page.get_by_label("Since").fill("1800-01-01")  # before the first day finode takes
    page.get_by_label("Amount").fill("40")
    page.get_by_role("button", name="Add contact").click()
    expect(page.get_by_role("alert")).to_be_visible()
    expect(page).to_have_url(re.compile(r"/contacts/new$"))
    assert api.get("/contacts/") == []


def test_an_opening_balance_can_be_edited_from_its_sheet(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    who = alice_of(api)
    entry = api.post(f"/contacts/{who['id']}/opening-balance", direction="receivable", amount="4000", date="2026-01-01")
    page.goto(f"/contacts/{who['id']}")
    page.locator("main").get_by_role("button", name=re.compile("^Opening balance")).first.click()
    page.get_by_role("dialog", name="Opening balance").get_by_role("link", name="Edit").click()
    page.wait_for_url(f"**/opening/{entry['id']}/edit")
    expect(page.get_by_label("Amount")).to_have_value("4,000.00")
    page.get_by_label("Amount").fill("2500")
    page.get_by_role("button", name="Save changes").click()
    page.wait_for_url(f"**/contacts/{who['id']}")
    expect(figure(page)).to_contain_text("2,500")


def test_removing_someone_never_dealt_with_deletes_them_and_back_does_not_return(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    page.goto("/contacts")
    who = alice_of(api, "Bob")
    page.goto(f"/contacts/{who['id']}")
    expect(page.locator("main h1")).to_have_text("Bob")
    page.get_by_label("More actions").click()
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Remove").click()
    page.wait_for_url(re.compile(r"/contacts$"))
    expect(page.get_by_text("Contact removed")).to_be_visible()
    assert api.get("/contacts/?include_archived=true") == []
    page.go_back()
    expect(page.locator("main h1")).not_to_have_text("Bob")
