"""Offline, a failed save, a screen on its way and one that could not be read: say what is wrong and never lose what the
person typed."""

import re

from playwright.sync_api import Page, Route, expect

from ..books import leg
from .conftest import Api
from .test_entry import type_payee


def old_entry(api: Api, books: dict) -> dict:
    return api.post(
        "/transactions/",
        payee="Old",
        postings=[leg(books["food"], "debit", "40"), leg(books["checking"], "credit", "40")],
    )


def test_going_offline_shows_a_banner_and_coming_back_hides_it(signed_in_page: Page, books):
    page = signed_in_page
    page.goto("/")
    banner = page.get_by_role("status").filter(has_text="offline")
    expect(banner).to_have_count(0)
    page.context.set_offline(True)
    expect(banner).to_contain_text("You're offline")
    page.context.set_offline(False)
    expect(banner).to_have_count(0)


def test_a_save_that_cannot_reach_the_server_keeps_the_entry_and_says_so(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    entry = old_entry(api, books)
    page.goto(f"/transactions/{entry['id']}/edit")
    type_payee(page, "Changed")
    failing = {"on": True}
    page.route(
        re.compile(r".*/api/entries/"),
        lambda route: route.abort() if failing["on"] and route.request.method == "PUT" else route.continue_(),
    )
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_text("finode can't be reached. Check your connection.")).to_be_visible()
    expect(page.get_by_role("button", name="Payee: Changed")).to_be_visible()
    failing["on"] = False
    page.get_by_role("button", name="Save changes").click()
    page.wait_for_url(re.compile(r"/transactions$"))
    assert api.get(f"/transactions/{entry['id']}")["payee"] == "Changed"


def test_a_server_error_is_explained_without_clearing_the_form(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    entry = old_entry(api, books)
    page.goto(f"/transactions/{entry['id']}/edit")
    type_payee(page, "Changed")
    page.route(
        re.compile(r".*/api/entries/"),
        lambda route: route.fulfill(status=500, body="boom") if route.request.method == "PUT" else route.continue_(),
    )
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_text("Something went wrong. Please try again.")).to_be_visible()
    expect(page.get_by_role("button", name="Payee: Changed")).to_be_visible()
    assert api.get(f"/transactions/{entry['id']}")["payee"] == "Old"


def test_a_screen_on_its_way_shows_the_shapes_of_what_is_coming_then_the_screen(signed_in_page: Page, books):
    page = signed_in_page
    held: list[Route] = []

    def hold(route: Route) -> None:  # answered only once let go below
        held.append(route)

    page.route("**/api/views/accounts**", hold)
    page.goto("/accounts")
    expect(page.get_by_test_id("skeleton")).to_be_visible()
    expect(page.get_by_test_id("skeleton")).to_contain_text("Loading")
    for route in held:
        route.continue_()
    page.unroute("**/api/views/accounts**")
    expect(page.get_by_test_id("accounts-hero")).to_be_visible()
    expect(page.get_by_test_id("skeleton")).to_have_count(0)


def test_a_screen_that_cannot_be_read_says_so_calmly_and_tries_again(signed_in_page: Page, books):
    page = signed_in_page
    answer = '{"detail": "The server is busy. Try again in a minute."}'
    page.route(
        "**/api/views/envelopes**",
        lambda route: route.fulfill(status=503, body=answer, content_type="application/json"),
    )
    page.goto("/envelopes")
    expect(page.get_by_text("Couldn’t load this")).to_be_visible(timeout=15_000)
    expect(page.get_by_role("alert")).to_have_text("The server is busy. Try again in a minute.")
    expect(page.get_by_test_id("skeleton")).to_have_count(0)
    page.unroute("**/api/views/envelopes**")
    page.get_by_role("button", name="Try again").click()
    expect(page.get_by_text("Couldn’t load this")).to_have_count(0)
