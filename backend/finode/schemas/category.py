"""What the API takes and returns for categories, and what deleting or merging one did."""

from datetime import date as Date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from ..category_icons import check_icon, check_tint
from .account import MergeResult, clean_name

CategoryKindName = Literal["expense", "income"]


# What older clients send for the kinds (before 2026-12-19's naming rule: Income and Expense categories).
LEGACY_KINDS = {"spending": "expense", "earning": "income"}


class CategoryCreate(BaseModel):
    name: str = Field(max_length=40)
    kind: CategoryKindName

    @field_validator("kind", mode="before")
    @classmethod
    def _legacy_kind(cls, value: object) -> object:
        return LEGACY_KINDS.get(value, value) if isinstance(value, str) else value

    # One of finode's category icons (finode/category_icons.py): a new category always names one.
    icon: str
    # A colour from finode's tints (category_icons.TINTS); left out, the category takes its icon's colour.
    tint: str | None = None
    details: str | None = Field(default=None, max_length=200)

    @field_validator("tint")
    @classmethod
    def _known_tint(cls, value: str | None) -> str | None:
        return None if value is None else check_tint(value)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return clean_name(value)

    @field_validator("icon")
    @classmethod
    def _known_icon(cls, value: str) -> str:
        return check_icon(value)


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=40)
    details: str | None = Field(default=None, max_length=200)
    icon: str | None = None
    # A colour from finode's tints; null (sent) goes back to the icon's colour, left out keeps it.
    tint: str | None = None

    @field_validator("tint")
    @classmethod
    def _known_tint(cls, value: str | None) -> str | None:
        return None if value is None else check_tint(value)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        return None if value is None else clean_name(value)

    @field_validator("icon")
    @classmethod
    def _known_icon(cls, value: str | None) -> str | None:
        return None if value is None else check_icon(value)


class CategoryRead(BaseModel):
    id: UUID
    name: str
    kind: CategoryKindName
    icon: str
    # The colour the person picked, or null: its icon's colour.
    tint: str | None = None
    details: str | None = None
    closed_on: Date | None = None
    # "uncategorised.expense" / "uncategorised.income" on the built-in ones.
    system_key: str | None = None


class CategoryDeleteResult(BaseModel):
    # "deleted" (unused: gone for good) or "closed" (it has history: kept, no longer offered).
    outcome: Literal["deleted", "closed"]
    category: CategoryRead


class CategoryMergeResult(MergeResult):
    """What folding one category into another did (or, for a dry run, would do)."""

    # Always 0 since envelopes are apart from categories (2026-12-19); kept for older clients.
    plan_months_moved: int
