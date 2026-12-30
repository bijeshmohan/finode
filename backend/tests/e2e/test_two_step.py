"""Two-step sign-in in a browser, from turning it on to signing in with it, against the stand-in for Supabase."""

from collections.abc import Generator

import pytest
from playwright.sync_api import Page, expect

from finode.config import settings

from ..auth.supabase import CODE, EMAIL, PASSWORD, FakeSupabase
from .conftest import _serve
from .server import app_and_api


@pytest.fixture
def server(session, monkeypatch: pytest.MonkeyPatch) -> Generator[str]:
    """In place of the usual one, whose sign-in knows no second step."""
    FakeSupabase().install(monkeypatch)
    monkeypatch.setattr(settings, "cookie_secure", False)
    served = _serve(app_and_api(), session)
    yield next(served)
    next(served, None)


def sign_in(page: Page) -> None:
    page.goto("/sign-in?next=/settings")
    page.get_by_label("Email").fill(EMAIL)
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in").click()


def test_from_turning_it_on_to_signing_in_with_a_code(page: Page):
    sign_in(page)
    page.get_by_role("link", name="Two-step sign-in").click()
    scan = page.get_by_role("img", name="The code to scan").bounding_box()
    assert scan and scan["width"] == scan["height"] > 120
    code = page.get_by_label("The code it shows")
    # A tap on a box is a tap in the field.
    code.click()
    page.keyboard.type("111111")
    page.keyboard.press("Enter")
    expect(page.get_by_role("alert")).to_be_visible()
    code.click()
    page.keyboard.type(CODE)
    page.get_by_role("button", name="Turn on").click()
    expect(page.get_by_text("Two-step sign-in is on")).to_be_visible()
    expect(page.get_by_role("link", name="Two-step sign-in")).to_contain_text("On")

    page.get_by_role("button", name="Sign out", exact=True).click()
    expect(page.get_by_text("Sign in to your ledger.")).to_be_visible()
    sign_in(page)
    expect(page.get_by_text("Open your authenticator app and type the code for finode.")).to_be_visible()
    # Not signed in yet: the rest of finode still asks for it.
    assert page.request.get("/api/auth/session").status == 401
    page.keyboard.type(CODE)
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", level=1, name="Settings")).to_be_visible()
