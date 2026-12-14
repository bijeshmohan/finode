"""How a bottom sheet (components/Sheet) behaves under a finger and over a soft keyboard, on the tag sheet's Rename form.
These were the Budgets category sheet's tests until that sheet gave way to the category's own page (2026-11-30); what
they hold is the Sheet's, so they moved to another sheet with a form."""

import re

from playwright.sync_api import Page, expect

from ..books import leg
from .conftest import Api


def tagged(api: Api, books: dict, tag: str):
    api.post(
        "/transactions/",
        payee="Market",
        tags=[tag],
        postings=[leg(books["food"], "debit", "100"), leg(books["checking"], "credit", "100")],
    )


def tag_row(page: Page, name: str):
    return page.locator("main [data-list-card]").get_by_role("button", name=re.compile(f"^{name}"))


def sheet(page: Page, name: str):
    return page.get_by_role("dialog", name=name)


def open_rename(page: Page, name: str):
    """Open a tag's sheet and its Rename form: the field and the button that sends it."""
    tag_row(page, name).click()
    found = sheet(page, name)
    found.get_by_role("button", name="Rename").click()
    box = found.get_by_label("New name")
    expect(box).to_be_visible()
    return box, found.get_by_role("button", name="Rename").last


def test_the_button_works_on_the_first_tap_even_when_the_sheet_moves_under_the_finger(
    signed_in_page: Page, api: Api, books
):
    page = signed_in_page
    tagged(api, books, "alpha")
    page.goto("/tags")
    box, rename = open_rename(page, "alpha")
    box.fill("bravo")
    area = rename.bounding_box()
    assert area
    page.mouse.move(area["x"] + area["width"] / 2, area["y"] + area["height"] / 2)
    page.mouse.down()
    # Wait for the sheet to have moved (its transition starts on the next frame) before the finger lifts, so the
    # lift really lands off the button, as on a phone when the keyboard closes.
    page.evaluate(
        """() => new Promise(done => {
             document.querySelector('dialog[open]').style.transform = 'translateY(-160px)';
             requestAnimationFrame(() => requestAnimationFrame(done));
           })"""
    )
    page.mouse.up()
    expect(sheet(page, "alpha")).to_have_count(0)
    expect(tag_row(page, "bravo")).to_be_visible()


FAKE_KEYBOARD = """
const vv = new EventTarget();
Object.assign(vv, {width: innerWidth, height: innerHeight, offsetTop: 0, offsetLeft: 0, scale: 1});
Object.defineProperty(window, "visualViewport", {value: vv, configurable: true});
window.__keyboard = (px) => { vv.height = innerHeight - px; vv.dispatchEvent(new Event("resize")); };
"""


def with_keyboard(page: Page, size, keyboard, name: str):
    """A phone of `size` where a soft keyboard of `keyboard` px takes the bottom of the screen when a field has focus."""
    page.set_viewport_size(size)
    page.add_init_script(FAKE_KEYBOARD)
    page.goto("/tags")
    box, rename = open_rename(page, name)
    box.click()
    page.evaluate(f"window.__keyboard({keyboard})")
    page.wait_for_timeout(150)
    return box, rename


def test_the_button_is_above_the_keyboard_and_tappable_on_a_phone_and_a_small_phone(
    signed_in_page: Page, books, api: Api
):
    page = signed_in_page
    tagged(api, books, "alpha")
    for (size, keyboard), (now, then) in zip(
        (({"width": 390, "height": 844}, 340), ({"width": 320, "height": 568}, 290)),
        (("alpha", "bravo"), ("bravo", "charlie")),
        strict=True,
    ):
        box, rename = with_keyboard(page, size, keyboard, now)
        box.fill(then)
        # The tag sheet is taller than the small phone's room above the keyboard: its body scrolls, as a person would
        # scroll it, and the button must then sit above the keyboard, not under it.
        rename.evaluate("e => e.scrollIntoView({block: 'center'})")
        area = rename.bounding_box()
        assert area
        visible_bottom = size["height"] - keyboard
        assert area["y"] >= 0 and area["y"] + area["height"] <= visible_bottom, f"under the keyboard: {area}"
        x, y = area["x"] + area["width"] / 2, area["y"] + area["height"] / 2
        assert (
            page.evaluate("([x, y]) => document.elementFromPoint(x, y).closest('button')?.textContent.trim()", [x, y])
            == "Rename"
        )
        page.mouse.click(x, y)
        expect(sheet(page, now)).to_have_count(0)
        expect(tag_row(page, then)).to_be_visible()
        page.evaluate("window.__keyboard(0)")


def test_a_tap_beside_the_sheet_while_typing_only_puts_the_keyboard_away(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    tagged(api, books, "alpha")
    box, _ = with_keyboard(page, {"width": 390, "height": 844}, 340, "alpha")
    box.fill("typed")
    page.mouse.click(195, 20)  # the dim area above the sheet
    expect(sheet(page, "alpha")).to_be_visible()
    expect(box).not_to_be_focused()
    expect(box).to_have_value("typed"), "what was typed is kept"
    page.mouse.click(195, 20)
    expect(sheet(page, "alpha")).to_have_count(0)


def test_the_button_works_after_the_keyboard_is_put_away_with_its_own_button(signed_in_page: Page, books, api: Api):
    page = signed_in_page
    tagged(api, books, "alpha")
    box, rename = with_keyboard(page, {"width": 390, "height": 844}, 340, "alpha")
    box.fill("bravo")
    page.evaluate("document.activeElement.blur()")  # no viewport event, as on iOS
    page.wait_for_timeout(400)
    area = rename.bounding_box()
    assert area and area["y"] + area["height"] > 844 - 340, "the sheet is back down"
    rename.click()
    expect(sheet(page, "alpha")).to_have_count(0)


def test_tapping_a_field_in_a_sheet_focuses_it_and_does_not_close_the_sheet(
    signed_in_page: Page, books, api: Api, server: str
):
    """On a phone, focusing a field makes the sheet change shape and the release can land on the dim area, which used
    to close the sheet."""
    page = signed_in_page
    tagged(api, books, "alpha")
    phone = page.context.browser.new_context(
        base_url=server, has_touch=True, is_mobile=True, viewport={"width": 390, "height": 780}
    )
    phone.add_cookies(page.context.cookies())
    try:
        mobile = phone.new_page()
        mobile.set_default_timeout(8000)
        mobile.goto("/tags")
        tag_row(mobile, "alpha").tap()
        found = sheet(mobile, "alpha")
        found.get_by_role("button", name="Rename").tap()
        box = found.get_by_label("New name")
        expect(box).to_be_visible()
        mobile.wait_for_timeout(700)  # the sheet has finished sliding in
        box.tap()
        mobile.wait_for_timeout(300)
        expect(found).to_be_visible()
        expect(box).to_be_focused()
    finally:
        phone.close()
