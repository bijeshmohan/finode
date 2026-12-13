"""The icons a category can have: a fixed set, in the groups the app's picker shows them in.

The drawings are the app's (frontend/src/components/category-icons.json, copied from Lucide); this is the list the
server checks names against. tests/guards/test_category_icon_set.py holds the two equal. The system marks lead rows that
are not one category (a transfer, several categories…) and are never a category's own."""

GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Food and home",
        (
            "shopping-cart",
            "utensils",
            "coffee",
            "pizza",
            "cooking-pot",
            "house",
            "sofa",
            "refrigerator",
            "zap",
            "droplets",
            "flame",
            "wifi",
            "wrench",
            "package",
            "shopping-basket",
            "store",
            "milk",
            "carrot",
            "apple",
            "croissant",
            "ice-cream-cone",
            "wine",
            "cigarette",
            "key-round",
            "building-2",
            "hand-platter",
            "spray-can",
            "washing-machine",
            "paint-roller",
            "sprout",
        ),
    ),
    (
        "Getting around",
        (
            "car",
            "fuel",
            "bus",
            "train-front",
            "bike",
            "plane",
            "hotel",
            "car-taxi-front",
            "tram-front",
            "square-parking",
            "route",
            "truck",
            "luggage",
            "ship",
        ),
    ),
    (
        "Health and family",
        (
            "heart-pulse",
            "pill",
            "stethoscope",
            "dumbbell",
            "baby",
            "paw-print",
            "scissors",
            "graduation-cap",
            "puzzle",
            "hospital",
            "syringe",
            "smile",
            "glasses",
            "flower-2",
            "school",
            "backpack",
            "toy-brick",
            "users",
        ),
    ),
    (
        "Fun and shopping",
        (
            "clapperboard",
            "ticket",
            "tv",
            "music",
            "book-open",
            "shirt",
            "footprints",
            "smartphone",
            "laptop",
            "gift",
            "calendar-clock",
            "shopping-bag",
            "gem",
            "watch",
            "gamepad-2",
            "headphones",
            "camera",
            "palette",
            "trophy",
            "tent",
            "party-popper",
            "cake",
            "newspaper",
        ),
    ),
    (
        "Money",
        (
            "receipt",
            "landmark",
            "scale",
            "shield-check",
            "trending-up",
            "piggy-bank",
            "hand-coins",
            "hand-heart",
            "heart-handshake",
            "wallet",
            "briefcase",
            "percent",
            "badge-percent",
            "chart-pie",
            "undo-2",
            "circle-ellipsis",
            "tag",
            "phone",
            "file-text",
            "coins",
            "handshake",
            "church",
        ),
    ),
)
CHOOSABLE: frozenset[str] = frozenset(name for _, names in GROUPS for name in names)

# What a category has when nobody chose one (existing categories, older files).
DEFAULT = "tag"
# The system marks.
UNCATEGORISED = "circle-dashed"  # the built-in Uncategorised, and a line with no category
SEVERAL = "layers"  # an entry spread over several categories
TRANSFER = "arrow-left-right"  # money between accounts when none has a type
PERSON = "user"  # a loan, a borrowing, a settlement with a person
OPENING = "flag"  # an opening balance or an adjustment
# The account types' own (services/account_types.TYPE_ICONS). Reserve's trending-up and Loan's landmark are also in
# the Money group a category may take (an SIP or an EMI category often does), as is wallet, an older type's.
CASH = "banknote"
CARD = "credit-card"
SYSTEM: frozenset[str] = frozenset({UNCATEGORISED, SEVERAL, TRANSFER, PERSON, OPENING, CASH, CARD})


# The tile colours a person may pick for a category (2026-12-13): the eight soft tints of the app's tokens
# (`--tint-<hue>`), none of them money-in green or negative red. A category with none takes its icon's colour
# (category-icons.json's `tints`).
TINTS: tuple[str, ...] = ("amber", "orange", "rose", "violet", "blue", "cyan", "olive", "slate")


def check_tint(name: str) -> str:
    """The name, when a category may take that colour."""
    if name not in TINTS:
        raise ValueError(f"'{name}' is not one of finode's category colours")
    return name


def check_icon(name: str) -> str:
    """The name, when a category may have it."""
    if name not in CHOOSABLE:
        raise ValueError(f"'{name}' is not one of finode's category icons")
    return name
