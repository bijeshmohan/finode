"""The category icons: the server's list (finode/category_icons.py) and the app's drawings
(frontend/src/components/category-icons.json) name the same icons in the same groups."""

import json
from pathlib import Path

import pytest

from finode.category_icons import CHOOSABLE, DEFAULT, GROUPS, SYSTEM, UNCATEGORISED, check_icon

ROOT = Path(__file__).resolve().parents[3]


def test_server_and_app_sets_are_the_same():
    app = json.loads((ROOT / "frontend/src/components/category-icons.json").read_text())
    assert [(g["name"], tuple(g["icons"])) for g in app["groups"]] == list(GROUPS)
    assert set(app["system"]) == SYSTEM
    assert set(app["paths"]) == CHOOSABLE | SYSTEM
    assert not CHOOSABLE & SYSTEM and DEFAULT in CHOOSABLE and UNCATEGORISED in SYSTEM


def test_check_icon():
    assert check_icon("tag") == "tag"
    # Some of the icons added on 2026-11-30, one per group.
    for added in ("wine", "car-taxi-front", "school", "gamepad-2", "church"):
        assert check_icon(added) == added
    assert check_icon("carrot") == "carrot" and check_icon("apple") == "apple"
    assert len(CHOOSABLE) == 107
    for bad in ("rocket", "layers", ""):
        with pytest.raises(ValueError, match=f"'{bad}' is not one of finode's category icons"):
            check_icon(bad)


def test_every_account_type_has_a_drawn_icon():
    from finode.services.account_types import TYPE_ICONS, TYPE_KEYS

    app = json.loads((ROOT / "frontend/src/components/category-icons.json").read_text())
    assert set(TYPE_ICONS) == set(TYPE_KEYS)
    assert TYPE_ICONS == {
        "assets.cash": "banknote",
        "liabilities.cards": "credit-card",
        "assets.investment": "trending-up",
        "liabilities.loan": "landmark",
    }
    assert set(TYPE_ICONS.values()) <= set(app["paths"])
    # The app's copy, for the one screen that shows a type without a view saying its icon (Settings' type order).
    assert app["types"] == TYPE_ICONS
    # A type's icon that is not in the picker is a system mark: never a category's own.
    assert {"banknote", "credit-card"} <= SYSTEM
