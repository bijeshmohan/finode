"""Finding categories by the names people (and assistants) use for them."""

import difflib
import re
from uuid import UUID

from ..schemas.category import CategoryRead

SEPARATORS = re.compile(r"\s*(?::|›|>|/)\s*")
ROOT_ALIASES = {
    "asset": "assets",
    "liability": "liabilities",
    "expense": "expenses",
    "revenue": "income",
    "revenues": "income",
    "incomes": "income",
}


def split_root(text: str) -> tuple[str | None, str]:
    """A category named like a journal account (Expenses:Food, Income:Salary): its kind and the name below that root.
    No kind when no such root is in front."""
    parts = [s for s in SEPARATORS.split(text) if s]
    if len(parts) > 1:
        root = ROOT_ALIASES.get(parts[0].casefold(), parts[0].casefold())
        if root in ("expenses", "income"):
            return ("expense" if root == "expenses" else "income"), ":".join(parts[1:])
    return None, text


def category_path(category: CategoryRead) -> str:
    return ("Expenses:" if category.kind == "expense" else "Income:") + category.name


class CategoryIndex:
    def __init__(self, categories: list[CategoryRead]):
        self.categories = {c.id: c for c in categories}

    def find(self, text: str, *, kind: str | None = None, open_only: bool = False) -> CategoryRead:
        """The one category `text` names: its id or its name ("Groceries", or "Expenses:Groceries").
        A name may be used once under each root, so a root in front decides which one is meant. Raises ValueError
        naming the choices when it is not one."""
        text = (text or "").strip()
        if not text:
            raise ValueError("a category is required: give its name, for example Groceries!")
        try:
            by_id = self.categories.get(UUID(text))
        except ValueError:
            by_id = None
        candidates = list(self.categories.values())
        if by_id is not None:
            return self._check(by_id, kind, open_only)
        named_kind, name = split_root(text)
        meant = named_kind or kind
        wanted = [s.casefold() for s in SEPARATORS.split(name) if s]

        def folded(category: CategoryRead) -> list[str]:
            return [s.casefold() for s in category.name.split(":")]

        exact = [c for c in candidates if folded(c) == wanted]
        matches = exact or [c for c in candidates if folded(c)[-len(wanted) :] == wanted]
        if len(matches) > 1 and meant is not None:
            matches = [c for c in matches if c.kind == meant] or matches
        if len(matches) > 1:
            matches = [c for c in matches if c.closed_on is None] or matches
        if len(matches) == 1:
            return self._check(self._check(matches[0], named_kind, open_only), kind, open_only)
        if matches:
            listed = ", ".join(sorted(category_path(c) for c in matches))
            raise ValueError(f"'{text}' matches {len(matches)} categories: {listed}. Use the full path!")
        paths = [c.name for c in candidates]
        close = difflib.get_close_matches(name, paths, n=3, cutoff=0.5)
        hint = f" Did you mean {', '.join(close)}?" if close else ""
        raise ValueError(f"no category matches '{text}'.{hint} Call list_categories to see them all.")

    @staticmethod
    def _check(category: CategoryRead, kind: str | None, open_only: bool) -> CategoryRead:
        if kind is not None and category.kind != kind:
            article = "an" if category.kind == "income" else "a"
            raise ValueError(f"'{category.name}' is {article} {category.kind} category, not a {kind} one!")
        if open_only and category.closed_on is not None:
            raise ValueError(f"'{category.name}' is closed: the user can reopen it in finode to use it!")
        return category
