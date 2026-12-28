"""What the Contacts pages show and do: the list with each contact's quiet line, a contact's open amounts and activity with
what each is called, an entry's sheet, reversing an entry the way its kind is reversed, and adding a contact with an
opening balance all or nothing. The finode app's views (/api/views/contacts…) go through
here."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, cast
from uuid import UUID

from pydantic import ValidationError

from ...schemas.contact import ActivityRead, ContactCreate, ContactRead, ObligationRead
from ..contacts.contact import ContactService
from ..contacts.contact_summary import ContactSummaryService
from ..contacts.expense_sharing import ExpenseSharingService
from ..contacts.income_sharing import IncomeSharingService
from ..contacts.obligation import ObligationService
from ..contacts.settlement import SettlementService
from ..contacts.transfer import TransferService

# How an amount is written in the person's currency (formatting.money with their grouping).
Money = Callable[[Decimal], str]

SHOWS = {"all": "All", "owed": "Owe you", "owe": "You owe"}
SOURCE_NAMES = {"loan": "Loan", "borrowing": "Borrowed", "advance": "Advance", "opening": "Opening balance"}
# How many of a contact's entries their page lists.
ACTIVITY_SHOWN = 30


@dataclass
class ContactRow:
    contact: ContactRead
    sub: str


Show = Literal["all", "owed", "owe", "archived"]


@dataclass
class ContactsPage:
    show: Show
    rows: list[ContactRow]
    has_archived: bool
    owed_total: Decimal
    owe_total: Decimal
    # Whether there is anyone not archived.
    everyone: bool

    @property
    def label(self) -> str:
        """What the head says: which way more is owed (owed to you wins a tie), or that nothing is."""
        if not (self.owed_total or self.owe_total):
            return "Everything is settled"
        return "Owed to you" if self.owed_total >= self.owe_total else "You owe"


def contact_sub(p: ContactRead, money: Money) -> str:
    """The quiet line under a contact on the list."""
    if p.archived:
        return "Archived"
    if p.last_activity is None:
        return "Nothing yet"
    if p.net == 0 and not (p.receivable or p.payable or p.receivable_outside or p.payable_outside):
        return "Settled up"
    if p.net == 0:
        return f"Even · {money(p.receivable + p.receivable_outside)} each way"
    return f"Last {p.last_activity.strftime('%d %b').lstrip('0')}"


def contacts_page(contacts: ContactService, show: str, money: Money) -> ContactsPage:
    shown = cast(Show, show) if show in (*SHOWS, "archived") else "all"
    everyone = contacts.list(include_archived=True)
    live = [p for p in everyone if not p.archived]
    if shown == "archived":
        chosen = [p for p in everyone if p.archived]
    elif shown == "owed":
        chosen = [p for p in live if p.receivable > 0 or p.receivable_outside > 0]
    elif shown == "owe":
        chosen = [p for p in live if p.payable > 0 or p.payable_outside > 0]
    else:
        chosen = live
    return ContactsPage(
        show=shown,
        rows=[ContactRow(p, contact_sub(p, money)) for p in chosen],
        has_archived=any(p.archived for p in everyone),
        owed_total=sum((p.receivable + p.receivable_outside for p in live), Decimal(0)),
        owe_total=sum((p.payable + p.payable_outside for p in live), Decimal(0)),
        everyone=bool(live),
    )


def describe_obligation(o: ObligationRead) -> tuple[str, str]:
    """What an open amount is called, and who owes whom."""
    name = o.description or SOURCE_NAMES.get(o.source_type, "Shared expense")
    return name, "they owe you" if o.direction == "receivable" else "you owe them"


def entry_title(item: ActivityRead) -> str:
    """What an entry done with a contact is called on their page and in its sheet."""
    names = {
        "loan": "Loan",
        "borrowing": "Borrowed",
        "advance": "Advance",
        "gift": "Gift",
        "opening": "Opening balance",
        "netoff": "Evened out",
        "income": item.description or "Shared income",
        "expense": item.description or "Shared expense",
        "settlement": "Paid back" if item.direction == "received" else "You paid back",
        "forgiven": "Forgiven" if item.direction == "sent" else "Let off",
    }
    return names[item.purpose]


def entry_detail(item: ActivityRead) -> str | None:
    """What follows the day on an entry's line: whose share or part it is, or its note."""
    if item.purpose == "expense":
        return "their share"
    if item.purpose == "income":
        return "their part" if item.direction == "received" else "received for you"
    return item.description or None


@dataclass
class OpenRow:
    obligation: ObligationRead
    name: str
    who: str
    # Part of it has been paid back.
    partly: bool


@dataclass
class ActivityRow:
    item: ActivityRead
    title: str
    detail: str | None
    # Money that came to you: a settlement they paid or a gift they gave.
    income: bool


@dataclass
class ContactPage:
    contact: ContactRead
    open: list[OpenRow]
    activity: list[ActivityRow]
    more_activity: int

    @property
    def both_ways(self) -> bool:
        """Owed both ways at once (inside the budget only for a moment, until it evens out; across its edge for as long
        as both stand): each open row then says which way."""
        p = self.contact
        return bool((p.receivable or p.receivable_outside) and (p.payable or p.payable_outside))


def contact_page(
    contact_id: UUID, contacts: ContactService, obligations: ObligationService, summaries: ContactSummaryService
) -> ContactPage:
    """One contact's page. LookupError for someone who is not the person's."""
    contact = contacts.read(contact_id)
    if contact is None:
        raise LookupError("contact not found")
    rows = []
    for o in obligations.list(contact_id, open_only=True):
        name, who = describe_obligation(o)
        rows.append(OpenRow(o, name, who, o.settled_amount > 0))
    found = summaries.activity(contact_id, limit=ACTIVITY_SHOWN)
    return ContactPage(
        contact=contact,
        open=rows,
        activity=[
            ActivityRow(
                a,
                entry_title(a),
                entry_detail(a),
                a.direction == "received" and a.purpose in ("settlement", "gift"),
            )
            for a in found.items
        ],
        more_activity=found.total - len(found.items),
    )


@dataclass
class EntrySheet:
    item: ActivityRead
    title: str
    # The lines under the title, in order.
    notes: list[str]
    # An opening balance can be edited; everything but an evened-out entry can be reversed.
    can_edit: bool
    can_reverse: bool


def entry_notes(item: ActivityRead, name: str) -> list[str]:
    notes = []
    if item.description and item.purpose not in ("expense", "income"):
        notes.append(item.description)
    if item.purpose == "expense":
        notes.append(f"{name}'s share of the bill.")
    if item.purpose == "income":
        notes.append(
            f"{name}'s part of what came in: you hold it for them."
            if item.direction == "received"
            else f"What {name} received for you."
        )
    if item.purpose == "forgiven":
        notes.append(
            f"You let go of what {name} owed you: it counts as spending in its category."
            if item.direction == "sent"
            else f"{name} let you off what you owed: it counts as earning in its category."
        )
    if item.outside:
        notes.append("Outside the budget: it does not count in Unallocated.")
    if item.purpose == "netoff":
        notes.append(
            "What each owed the other was cleared against each other. It goes by itself if one of them is undone."
        )
    return notes


def entry_sheet(
    contact_id: UUID, transaction_id: UUID, contacts: ContactService, summaries: ContactSummaryService
) -> EntrySheet:
    """One entry of a contact's in its sheet. LookupError for a contact or an entry that is not theirs."""
    contact = contacts.read(contact_id)
    item = summaries.entry(contact_id, transaction_id) if contact is not None else None
    if contact is None or item is None:
        raise LookupError("entry not found")
    return EntrySheet(
        item=item,
        title=entry_title(item),
        notes=entry_notes(item, contact.name),
        can_edit=item.purpose == "opening",
        can_reverse=item.purpose != "netoff",
    )


def reverse(
    purpose: str,
    transaction_id: UUID,
    settlements: SettlementService,
    incomes: IncomeSharingService,
    expenses: ExpenseSharingService,
    transfers: TransferService,
) -> None:
    """Undo an entry done with a contact, for good, the way its kind is undone. ValueError (or the services' own
    conflict) when it cannot be: something was paid back against it."""
    if purpose in ("settlement", "forgiven"):
        settlements.reverse(transaction_id)
    elif purpose == "income":
        incomes.cancel(transaction_id)
    elif purpose == "expense":
        expense = expenses.of_entry(transaction_id)
        if expense is None:
            raise ValueError("shared expense not found!")
        expenses.cancel(expense.id)
    elif purpose == "netoff":
        raise ValueError("an evened-out entry goes by itself when one of the two is undone!")
    else:
        transfers.reverse(transaction_id)


def add_contact(contacts: ContactService, transfers: TransferService, data: ContactCreate) -> ContactRead:
    """Add a contact and, with `opening`, what they already owed: both or neither."""
    made = contacts.create(data)
    if data.opening is None:
        return made
    try:
        transfers.opening_balance(made.id, data.opening)
    except ValueError, ValidationError:
        contacts.delete(made.id)  # nothing else was done with them: they are removed again, not left half made
        raise
    found = contacts.read(made.id)
    return found if found is not None else made
