"""Sorting an entry in a browser (2026-12-20, docs/developer/reference/budget.md): the To sort card on
Envelopes, the To sort list, and an entry's two parts, categories and envelopes, each split from its details."""

import re

from playwright.sync_api import Page, expect

from ..books import leg
from .conftest import Api


def test_an_entry_is_sorted_from_to_sort(signed_in_page: Page, api: Api, books):
    page = signed_in_page
    api.post("/envelopes/fill", fills={books["groceries_envelope"]["id"]: "2000"})
    api.post(
        "/transactions/",
        payee="Big Bazaar",
        postings=[leg({"id": books["roots"]["Expenses"]}, "debit", "1000"), leg(books["checking"], "credit", "1000")],
    )
    page.goto("/envelopes")
    page.get_by_role("link", name=re.compile("^1 entry to sort")).click()
    page.wait_for_url(re.compile(r"/envelopes/to-sort$"))
    row = page.locator("main").get_by_role("button", name=re.compile("^Big Bazaar"))
    expect(row).to_contain_text("Envelope · ₹1,000")
    expect(row).to_contain_text("Category · ₹1,000")
    row.click()

    sheet = page.get_by_role("dialog")
    categories = sheet.get_by_role("region", name="Category")
    expect(categories).to_contain_text("Choose")
    categories.get_by_role("button", name=re.compile("^Choose a category")).click()
    sheet.get_by_role("group", name="Choose a category").get_by_role("button", name="Groceries").click()
    sheet.get_by_label("Amount for Groceries").fill("600")
    expect(sheet.get_by_role("status")).to_have_text("₹400 with no category yet")
    sheet.get_by_role("button", name="Save").click()
    expect(categories).to_contain_text("Groceries")
    expect(categories).to_contain_text("₹400")

    envelopes = sheet.get_by_role("region", name="Envelope")
    envelopes.get_by_role("button", name=re.compile("^Choose an envelope")).click()
    sheet.get_by_role("group", name="Choose an envelope").get_by_role("button", name="Groceries").click()
    expect(sheet.get_by_role("status")).to_have_text("All ₹1,000 is in envelopes")
    sheet.get_by_role("button", name="Save").click()
    expect(envelopes).to_contain_text("Groceries")
    expect(envelopes).not_to_contain_text("Choose")
    split = api.get(f"/transactions/{page.url.split('open=')[1]}/categories")
    assert (split["left"], split["parts"][0]["amount"]) == ("400.00", "600.00")


def test_with_no_envelopes_the_first_is_made_from_the_entry(signed_in_page: Page, api: Api):
    page = signed_in_page
    roots = {a["name"]: a["id"] for a in api.get("/accounts/") if a["parent_id"] is None}
    bank = api.post("/accounts/", name="Checking", parent_id=roots["Assets"], balance="5000")
    lines = [leg({"id": roots["Expenses"]}, "debit", "3000"), leg(bank, "credit", "3000")]
    entry = api.post("/transactions/", payee="Big Bazaar", postings=lines)
    page.goto("/transactions")
    page.locator("main").get_by_role("button", name=re.compile("^Big Bazaar")).click()
    sheet = page.get_by_role("dialog").first
    sheet.get_by_role("region", name="Envelope").get_by_role("button", name=re.compile("^Choose an envelope")).click()
    expect(sheet.get_by_role("heading", name="No envelopes yet")).to_be_visible()
    expect(sheet).to_contain_text("Make one for what this was spent on, and the ₹3,000 comes out of it.")
    sheet.get_by_role("button", name="New envelope").click()
    form = page.get_by_role("dialog", name="New envelope")
    form.get_by_label("Name").fill("Groceries")
    form.get_by_role("button", name="Add envelope").click()
    expect(sheet.get_by_role("status")).to_have_text("All ₹3,000 is in envelopes")
    sheet.get_by_role("button", name="Save").click()
    expect(sheet.get_by_role("region", name="Envelope")).to_contain_text("Groceries")
    split = api.get(f"/views/transactions/{entry['id']}")["envelopes"]
    assert [(p["name"], p["amount"]) for p in split["parts"]] == [("Groceries", "3000.00")]


def test_the_categories_page_switches_between_income_and_expense(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/categories")
    switch = page.get_by_role("radiogroup", name="Kind of category")
    expect(switch.get_by_role("radio", name="Income")).to_have_attribute("aria-checked", "true")
    expect(page.get_by_role("region", name="Income").get_by_role("link", name=re.compile("^Salary"))).to_be_visible()
    switch.get_by_role("radio", name="Expense").click()
    expense = page.get_by_role("region", name="Expense")
    expect(expense.get_by_role("link", name=re.compile("^Groceries"))).to_be_visible()
