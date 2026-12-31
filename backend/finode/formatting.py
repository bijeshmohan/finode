"""How an amount is written for a person: grouped the way their currency is written (lakhs and crores for rupees,
thousands otherwise), with at least two decimals and a true minus sign. The views use it for the few sentences the
server words itself (a hint such as "of 2,50,000.00"); the app formats every other amount itself (lib/money.ts), and
shared/examples/format_cases.json holds the two to the same answers."""

from decimal import Decimal

from .models.utils import normalize_amount


def grouping_for(code: str | None) -> str:
    """Rupees are written in lakhs and crores; every other currency in thousands."""
    return "indian" if code == "INR" else "western"


def group_digits(digits: str, style: str) -> str:
    """Put commas into a run of digits: 1,234,567 (western) or 12,34,567 (indian)."""
    if style == "indian" and len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        pairs: list[str] = []
        while len(head) > 2:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        return ",".join(([head] if head else []) + pairs + [tail])
    return f"{int(digits):,}" if digits.isdigit() else digits


def money(value: Decimal | str | None, style: str) -> str:
    """Grouped digits, and decimals only when the amount has a fraction, then at least two (1,870.50, but 2,340: the
    owner's choice, 2026-12-12); coins and fund units keep their extra places."""
    if value is None:
        return ""
    text = format(normalize_amount(Decimal(value)), "f")
    sign = ""
    if text.startswith("-"):
        # A true minus sign lines up with "+" and reads better than a hyphen.
        sign, text = "−", text[1:]
    whole, _, fraction = text.partition(".")
    decimals = f".{fraction}" if fraction.strip("0") else ""
    return f"{sign}{group_digits(whole, style)}{decimals}"


# The only currency whose sign the apps draw in front; the others are written with their code.
SYMBOLS = {"INR": "₹"}
# A narrow space between a minus and the ₹, which never breaks a line (lib/money.ts, `SIGN_GAP`).
SIGN_GAP = "\u202f"


def with_currency(text: str, code: str) -> str:
    """The currency beside an amount, as the apps write it: ₹1,200, −5 USD."""
    symbol = SYMBOLS.get(code)
    if symbol is None:
        return f"{text} {code}"
    return f"−{SIGN_GAP}{symbol}{text[1:]}" if text.startswith("−") else symbol + text
