"""The React app in a real browser: the built app and the API on one address (see tests/e2e/server.py)."""

import re

from playwright.sync_api import Page, expect

from .conftest import Api


def test_signed_out_lands_on_sign_in(page: Page):
    page.goto("/accounts")
    expect(page).to_have_url(re.compile(r"/sign-in\?next=%2Faccounts$"))


def test_signed_in_opens_on_envelopes_with_the_tabs_in_the_owners_order(signed_in_page: Page):
    """Home is put off for the first release (the owner's choice, 2026-12-23)."""
    page = signed_in_page
    page.goto("/")
    page.wait_for_url(re.compile(r"/envelopes$"))
    expect(page.get_by_role("banner").get_by_role("heading", name="Envelopes")).to_be_visible()
    tabs = page.get_by_role("navigation", name="Tab bar")
    expect(tabs.get_by_role("link")).to_have_text(["Envelopes", "Accounts", "Categories", "Tags"])
    boxes = [tabs.get_by_role("link", name=n).bounding_box() for n in ("Envelopes", "Accounts", "Categories", "Tags")]
    plus = tabs.get_by_role("button", name="New transaction").bounding_box()
    assert plus and all(boxes)
    lefts = [b["x"] for b in boxes if b]
    assert lefts[0] < lefts[1] < plus["x"] < lefts[2] < lefts[3], "two tabs on each side of the +"


def test_all_transactions_open_from_accounts(signed_in_page: Page, books):
    """Transactions has no tab: on a phone Accounts leads to it."""
    page = signed_in_page
    page.goto("/accounts")
    page.locator("main").get_by_role("link", name="All transactions").click()
    page.wait_for_url(re.compile(r"/transactions$"))
    expect(page.get_by_role("banner").get_by_role("heading", name="Transactions")).to_be_visible()


def test_an_unknown_address_is_answered_by_the_app(signed_in_page: Page):
    signed_in_page.goto("/no-such-page")
    expect(signed_in_page.get_by_role("heading", name="Page not found")).to_be_visible()


STATUS_BAR = """[...document.querySelectorAll('meta[name="theme-color"]')]
    .find((m) => !m.media || matchMedia(m.media).matches)?.content ?? null"""


def test_the_phones_status_bar_follows_the_device_as_the_web_pages_do(page: Page):
    """The bar above the page (theme-color) is the page's own colour in light and in dark."""
    for scheme, colour in (("light", "#f4f5f2"), ("dark", "#0e0f11")):
        page.emulate_media(color_scheme=scheme)
        page.goto("/sign-in")
        assert page.evaluate(STATUS_BAR) == colour, scheme


def test_a_page_is_centred_beside_the_sidebar(signed_in_page: Page, books):
    page = signed_in_page
    page.set_viewport_size({"width": 1280, "height": 800})
    page.goto("/envelopes")
    expect(page.get_by_test_id("unallocated-figure")).to_be_visible()
    column = page.evaluate("""() => {
      const main = document.querySelector('main').getBoundingClientRect();
      const side = document.querySelector('aside').getBoundingClientRect();
      return [main.left - side.right, innerWidth - main.right];
    }""")
    assert abs(column[0] - column[1]) <= 2, f"equal space on both sides of the column: {column}"


# The computed colour of --muted, to compare a muted element against.
MUTED = """() => { const s = document.createElement('span'); s.style.color = 'var(--muted)'; document.body.append(s);
  const c = getComputedStyle(s).color; s.remove(); return c; }"""
SIGN = """(el) => {
  const own = getComputedStyle(el), around = getComputedStyle(el.parentElement);
  return {ratio: parseFloat(own.fontSize) / parseFloat(around.fontSize), color: own.color, raised: own.verticalAlign};
}"""


def test_the_rupee_sign_sits_apart_from_the_figure(signed_in_page: Page, api: Api, books):
    """Smaller (0.62 of the digits), muted and raised in front of the digits."""
    page = signed_in_page
    api.post("/envelopes/moves", to_envelope_id=books["groceries_envelope"]["id"], amount="20")
    page.goto(f"/envelopes/{books['groceries_envelope']['id']}")
    sign = page.get_by_test_id("envelope-figure").get_by_text("₹", exact=True).first
    measured = sign.evaluate(SIGN)
    assert abs(measured["ratio"] - 0.62) < 0.03, measured
    assert measured["color"] == page.evaluate(MUTED), measured
    assert measured["raised"] not in ("baseline", "0px"), measured
