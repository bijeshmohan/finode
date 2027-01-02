"""Ways through the app that several pages make together: a month from the first account on, someone paid back and let
off, and everything that is closed or archived coming back."""

import re

import pytest
from playwright.sync_api import Page, expect

from finode.config import settings

from .conftest import Api, new_entry


def main(page: Page):
    return page.locator("main")


def choose(page: Page, field: str, label: str):
    """Opens a form's own picker by what it is called and takes a row in it."""
    main(page).get_by_role("button", name=re.compile(f"^{field}")).first.click()
    page.get_by_role("dialog").last.get_by_role("button", name=re.compile(re.escape(label))).first.click()


def save(page: Page):
    page.get_by_role("button", name=re.compile(r"^Save( |$)")).click()


def menu(page: Page, what: str, role: str = "button"):
    page.get_by_label("More actions").click()
    page.get_by_role(role, name=what, exact=True).click()


def test_a_first_month_from_no_account_to_a_filled_and_spent_envelope(signed_in_page: Page, api: Api):
    page = signed_in_page
    page.goto("/accounts/new")
    page.get_by_role("radio", name="Cash", exact=True).check(force=True)
    page.get_by_label("Name").fill("HDFC")
    page.get_by_label(re.compile("balance", re.IGNORECASE)).fill("10000")
    page.get_by_role("button", name="Add account").click()
    expect(page.get_by_role("heading", name="HDFC")).to_be_visible()
    page.goto("/envelopes/new")
    page.get_by_label("Name").fill("Food")
    page.get_by_role("button", name="Add envelope").click()
    main(page).get_by_role("link", name=re.compile("^Food")).click()
    page.get_by_role("button", name="Fill envelope", exact=True).click()
    sheet = page.get_by_role("dialog", name="Fill Food")
    sheet.get_by_label("Amount").fill("3000")
    sheet.get_by_role("button", name="Move money").click()
    expect(page.get_by_test_id("envelope-figure")).to_contain_text("3,000")
    page.goto("/categories/new?root=expense")
    page.get_by_label("Name").fill("Groceries")
    page.get_by_role("button", name="Choose an icon").click()
    page.get_by_role("dialog", name="Icon").get_by_role("button", name="shopping cart").click()
    page.get_by_role("button", name=re.compile("^Add")).last.click()
    page.wait_for_url(re.compile(r"/categories(\?|/(?!new)|$)"))
    page.goto("/")
    new_entry(page)
    page.get_by_label("Amount", exact=True).fill("1200")
    choose(page, "Account", "HDFC")
    choose(page, "Category", "Groceries")
    choose(page, "Envelope", "Food")
    save(page)
    page.goto("/envelopes")
    expect(main(page).get_by_role("link", name=re.compile("^Food"))).to_contain_text("1,800")
    page.goto("/accounts")
    expect(main(page).get_by_role("link", name=re.compile("^HDFC"))).to_contain_text("8,800")
    assert api.get("/views/to-sort")["entries"] == [], "nothing is left to sort"


def test_a_contact_is_changed_archived_and_restored(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    who = api.post("/contacts/", name="Alice")
    page.goto(f"/contacts/{who['id']}")
    menu(page, "Edit", "link")
    page.get_by_label("Name").fill("Alice R")
    page.get_by_role("button", name=re.compile("^Save")).click()
    expect(main(page).get_by_role("heading", level=1)).to_contain_text("Alice R")
    menu(page, "Archive")
    page.goto("/contacts?show=archived")
    main(page).get_by_role("link", name=re.compile("^Alice R")).click()
    menu(page, "Restore Alice R")
    page.goto("/contacts")
    expect(main(page).get_by_role("link", name=re.compile("^Alice R"))).to_be_visible()


def test_letting_someone_off_counts_as_spending_and_leaves_nothing_owed(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    who = api.post("/contacts/", name="Alice", opening={"direction": "receivable", "amount": "500"})
    page.goto(f"/contacts/{who['id']}")
    menu(page, "Forgive Alice", "link")
    choose(page, "Category", "Groceries")
    page.get_by_label("Note (optional)").fill("Birthday")
    page.get_by_role("button", name="Forgive", exact=True).click()
    page.wait_for_url(re.compile(rf"/contacts/{who['id']}$"))
    expect(main(page)).to_contain_text("All settled up")
    page.goto(f"/categories/{books['food']['id']}")
    expect(main(page)).to_contain_text("500")


def test_a_closed_account_and_a_deleted_category_come_back(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(f"/accounts/{books['cash']['id']}")
    menu(page, "Close account")
    page.wait_for_url(re.compile(r"/accounts$"))
    page.goto(f"/accounts/{books['cash']['id']}")
    menu(page, "Reopen account")
    expect(page.get_by_text("Account reopened")).to_be_visible()

    api.post(
        "/entries",
        kind="expense",
        date=api.get("/auth/session")["today"],
        rows=[
            {"choice": books["checking"]["id"], "side": "credit", "amount": "40"},
            {"choice": books["rent"]["id"], "side": "debit", "amount": "40"},
        ],
    )
    page.goto(f"/categories/{books['rent']['id']}")
    menu(page, "Delete category")
    page.wait_for_url(re.compile(r"/categories"))
    page.goto(f"/categories/{books['rent']['id']}")
    menu(page, "Restore category")
    expect(page.get_by_text("Category restored")).to_be_visible()
    page.goto("/categories?kind=expense")
    expect(main(page).get_by_role("link", name=re.compile("^Rent"))).to_be_visible()


def test_money_moves_between_envelopes_and_says_when_one_would_be_short(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    groceries, rent = books["groceries_envelope"], books["rent_envelope"]
    page.goto("/envelopes")
    page.get_by_role("button", name="Fill envelopes").click()
    sheet = page.get_by_role("dialog", name="Fill envelopes")
    sheet.get_by_label("Groceries").fill("300")
    sheet.get_by_role("button", name=re.compile("^Fill")).last.click()
    expect(page.get_by_text("Envelopes filled")).to_be_visible()
    page.goto(f"/envelopes/{groceries['id']}")
    page.get_by_role("button", name="Move", exact=True).click()
    sheet = page.get_by_role("dialog", name=re.compile("^Move from Groceries"))
    sheet.get_by_role("button", name=re.compile("^To: ")).click()
    page.get_by_role("dialog", name="To", exact=True).get_by_role("button", name=re.compile("^Rent")).click()
    sheet.get_by_label("Amount").fill("400")
    sheet.get_by_role("button", name="Move money").click()
    expect(sheet.get_by_role("alert")).to_contain_text("it will be short")
    sheet.get_by_role("button", name="Move anyway").click()
    expect(page.get_by_test_id("envelope-figure")).to_contain_text("100")
    page.goto(f"/envelopes/{rent['id']}")
    expect(page.get_by_test_id("envelope-figure")).to_contain_text("400")


def test_a_persons_name_and_their_order_of_the_types_are_kept(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    page.goto("/settings")
    page.get_by_text("Your profile").click()
    page.get_by_label("First name").fill("Asha")
    page.get_by_label("Last name").fill("Rao")
    page.get_by_role("button", name=re.compile("^Save")).first.click()
    expect(page.get_by_text("Asha Rao")).to_be_visible()
    page.get_by_text("Order of account types").first.click()
    page.get_by_role("button", name="Move Credit up").click()
    expect(page.get_by_role("list", name="Order of account types").get_by_role("listitem").first).to_contain_text(
        "Credit"
    )
    page.goto("/accounts")
    expect(main(page).get_by_role("heading", level=2).first).to_contain_text("Credit")


@pytest.mark.parametrize(
    ("address", "title"),
    [
        ("/help", "Help"),
        ("/privacy", "Privacy policy"),
        ("/delete-account", "Delete your account"),
        ("/login", "Sign in"),
        ("/signup", "Sign up"),
    ],
)
def test_the_pages_for_anyone_open_without_signing_in(
    page: Page, monkeypatch: pytest.MonkeyPatch, address: str, title: str
):
    # Where sign-up is closed its page leads to signing in, as soon as the server has said so.
    for name, value in (("open_signup", True), ("supabase_url", "http://x.test"), ("supabase_anon_key", "x")):
        monkeypatch.setattr(settings, name, value)
    page.goto(address)
    expect(page).to_have_title(re.compile(title, re.IGNORECASE))
    expect(page.get_by_role("heading", level=1)).to_be_visible()
    if address == "/signup":
        expect(page.get_by_label("Email")).to_be_visible()  # the form itself: the title alone is there before it
        expect(page).to_have_title(re.compile(title, re.IGNORECASE))
