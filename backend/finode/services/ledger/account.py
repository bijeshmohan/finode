"""Accounts: each under its type's parent (root › type › account) with its type, the rules (no posting to roots but Expenses and
Income), balances derived from postings, closing, reopening, deleting, merging, pinning and the account register."""

import builtins
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from ...clock import local_today
from ...config import settings
from ...currencies import Currency
from ...currencies import find as find_currency
from ...limits import ensure_room
from ...models import Account
from ...models.account import OPENING_BALANCES_ACCOUNT_NAME
from ...models.transaction import Posting, PostingSide
from ...repositories import AccountRepository, CategoryRepository, ProfileRepository, TransactionRepository
from ...repositories.login_gone import LoginGoneError
from ...schemas import AccountCreate, AccountRead, AccountUpdate, RegisterEntry
from ...schemas.account import (
    AccountBase,
    AccountFields,
    AccountKey,
    AccountType,
    BalanceCheck,
    BillRounding,
    CardBill,
    CardCycle,
    CycleChoice,
    MergeResult,
)
from ...schemas.transaction import PostingBase, PostingCreate, TransactionCreate
from . import cards
from .account_types import (
    CONTACT_PARENT_KEYS,
    CONTACT_PARENTS,
    CONTACTS_NAME,
    TYPE_KEYS,
    TYPE_NAMES,
    TYPE_ROOTS,
    type_icon,
    type_key,
    type_order,
)
from .row_icon import row_icon, row_tint
from .simple import label_simple

# How many entries an account's page reads at a time, the next ones as it scrolls (a day is never split, so a chunk can
# run a little over).
REGISTER_PAGE = 30
# How many billing cycles a card's bars go back (ten years of monthly statements), and the fewest once it has a line: as
# many as the apps show at a time (2026-12-29).
MAX_CYCLE_CHOICES = 120
LEAST_CYCLE_CHOICES = 6
ROOT_ACCOUNT_NAMES = ("Assets", "Expenses", "Equity", "Income", "Liabilities")
DEBIT_ROOT_NAMES = frozenset({"Assets", "Expenses"})
# Spending and income post to the Expenses and Income roots themselves (the line carries the category).
# Assets and liabilities are real holdings and stay leaf-only.
GROUP_POSTING_ROOT_NAMES = frozenset({"Income", "Expenses"})


@dataclass
class RegisterPage:
    """One chunk of an account's activity (see `AccountService.register_page`)."""

    entries: list  # newest first, up to today
    upcoming: list  # dated after today, soonest first
    total: int  # how many entries up to today there are in all
    next_offset: int
    has_more: bool
    # With a span: the balance before it, and what came in and went out within it (up to today).
    opening: Decimal = Decimal("0.00")
    money_in: Decimal = Decimal("0.00")
    money_out: Decimal = Decimal("0.00")
    # With a span that has no entries: the nearest day that has one (`nearest`).
    nearest: date | None = None
    # By month (`by_posting=False`): what each entry up to today changed, with its day, oldest first.
    changes: list[tuple[date, Decimal]] = field(default_factory=list)


def nearest(days: Iterable[date], first: date, last: date) -> date | None:
    """Of the days that have an entry, the one nearest to a stretch that has none: the latest before `first`, or else
    the earliest after `last`. None when there is no day at all, or the stretch has one."""
    known = set(days)
    if any(first <= day <= last for day in known):
        return None
    return max((d for d in known if d < first), default=None) or min(known, default=None)


@dataclass(frozen=True)
class Dated:
    """When a balance was set on a phone, which may be sent days later, and the ids the phone gave the entry that sets it
    and, when it had none yet, the Opening Balances account."""

    on: date
    entry_id: UUID
    opening_id: UUID | None = None


class AccountInUseError(ValueError): ...


class SystemAccountError(ValueError): ...


class RootAccountError(SystemAccountError): ...


class AccountService:
    def __init__(self, ar: AccountRepository, tr: TransactionRepository, pr: ProfileRepository):
        self.ar = ar
        self.tr = tr
        self.pr = pr
        self._currency: Currency | None = None

    def reset_defaults(self) -> None:
        """Forget what was looked up before a setting changed."""
        self._currency = None

    def currency(self) -> Currency:
        """The currency the whole ledger is kept in."""
        if self._currency is None:
            self._currency = find_currency(self.pr.currency())
            if self._currency is None:
                raise RuntimeError("the profile names a currency finode does not know")
        return self._currency

    def type_order(self) -> builtins.list[str]:
        """The four types in the person's order (the starting order until they change it)."""
        profile = self.pr.read()
        return type_order(profile.account_type_order if profile is not None else None)

    def check_places(self, amount: Decimal) -> None:
        """An amount may have no more decimals than the currency has (rupees 2, yen 0)."""
        currency = self.currency()
        exponent = amount.normalize().as_tuple().exponent
        places = max(0, -exponent) if isinstance(exponent, int) else 0
        if places > currency.decimals:
            raise ValueError(
                f"{currency.code} amounts can have at most {currency.decimals} "
                f"decimal place{'' if currency.decimals == 1 else 's'}!"
            )

    @staticmethod
    def _is_root(account: Account) -> bool:
        return account.parent_id is None and account.name in ROOT_ACCOUNT_NAMES

    @staticmethod
    def is_type_parent(account: Account | AccountRead) -> bool:
        """A type's own parent account (Assets › Cash, Liabilities › Credit) or the Contacts under it: finode makes it
        and keeps it."""
        return account.system_key is not None

    @staticmethod
    def type_parent(all_accounts: Sequence[Account], key: str) -> Account:
        """The parent account of type `key` (made with the roots, see `_ensure_roots`)."""
        return next(a for a in all_accounts if a.system_key == key)

    @staticmethod
    def is_opening_balances(account: Account | AccountRead, all_accounts: Sequence[Account | AccountRead]) -> bool:
        if account.name != OPENING_BALANCES_ACCOUNT_NAME or account.parent_id is None:
            return False
        parent = next((a for a in all_accounts if a.id == account.parent_id), None)
        return parent is not None and parent.name == "Equity" and parent.parent_id is None

    def _refuse_contact(self, account: Account, what: str) -> None:
        """A person's accounts (Assets:Cash:Contacts:X, the same under the other types) belong to a contact: they
        follow the contact, never the accounts screens."""
        if account.id in self.ar.contact_account_ids():
            raise SystemAccountError(
                f"'{account.name}' belongs to a contact and can't be {what} here: change the contact!"
            )

    def rename_contact_account(self, account_id: UUID, name: str) -> None:
        """Give one of the accounts named after a person their new name (the contact's service calls this; the caller commits).
        Names are unique among contacts, so no other account is checked."""
        if self.ar.read(account_id) is None:
            raise ValueError("account not found!")
        self.ar.update(account_id, AccountUpdate(name=name))

    def delete_contact_account(self, account_id: UUID) -> None:
        """Remove the account of a contact that never had money move (the caller commits)."""
        if self.tr.postings_for_account(account_id):
            raise AccountInUseError("account has postings")
        self.ar.delete(account_id)

    def ensure_roots(self) -> builtins.list[Account]:
        return self._ensure_roots()

    def _ensure_roots(self) -> builtins.list[Account]:
        """Return all accounts, lazily provisioning the user's book and its system roots.

        Only the first request of a new user writes. A unique index on the book's
        owner and a partial one on root names make concurrent provisioning safe: the loser rolls back and
        re-reads the roots created by the winner.
        """
        all_accounts = self.ar.list()
        roots = {a.name: a for a in all_accounts if a.parent_id is None}
        missing = [name for name in ROOT_ACCOUNT_NAMES if name not in roots]
        if missing:
            try:
                book_id = self.ar.book_id()  # a new person's book is made here
                for name in missing:
                    self.ar.db.add(
                        Account(
                            name=name,
                            details=f"System root account for {name}",
                            parent_id=None,
                            user_id=self.ar.uid,
                            book_id=book_id,
                        )
                    )
                self.ar.db.commit()
            except IntegrityError:
                self.ar.db.rollback()
            all_accounts = self.ar.list()
            roots = {a.name: a for a in all_accounts if a.parent_id is None}
            if not roots:  # nobody won a race: the database takes no rows for this person any more
                raise LoginGoneError
        # Each type's own parent account, under its root (a unique partial index on the key keeps it to one).
        have = {a.system_key for a in all_accounts if a.system_key is not None}
        wanted = [key for key in TYPE_KEYS if key not in have]
        if not wanted:
            return all_accounts
        book_id = roots["Assets"].book_id
        for key in wanted:
            self.ar.db.add(
                Account(
                    name=TYPE_NAMES[key],
                    details=f"Your {TYPE_NAMES[key]} accounts",
                    parent_id=roots[TYPE_ROOTS[key]].id,
                    system_key=key,
                    user_id=self.ar.uid,
                    book_id=book_id,
                )
            )
        try:
            self.ar.db.commit()
        except IntegrityError:
            self.ar.db.rollback()
        return self.ar.list()

    def label_simple(self, postings: builtins.list[PostingCreate], category_id: UUID) -> None:
        """Put a category on a plain from-here-to-there entry, on the side `simple.label_simple` picks."""
        label_simple({a.id: a for a in self.ar.list()}, postings, category_id)

    def _get_root_name(self, account: Account, accounts_by_id: dict[UUID, Account]) -> str:
        return self.root_name(account, accounts_by_id)

    @staticmethod
    def root_name(account: Account, accounts_by_id: dict[UUID, Account]) -> str:
        current = account
        visited = set()
        while current.parent_id is not None:
            if current.id in visited:
                break
            visited.add(current.id)
            parent = accounts_by_id.get(current.parent_id)
            if not parent:
                break
            current = parent
        return current.name

    def _normal_side(self, account: Account, accounts_by_id: dict[UUID, Account]) -> PostingSide:
        root_name = self._get_root_name(account, accounts_by_id)
        if root_name in DEBIT_ROOT_NAMES:
            return PostingSide.DEBIT
        return PostingSide.CREDIT

    def _opposite_side(self, side: PostingSide) -> PostingSide:
        if side == PostingSide.DEBIT:
            return PostingSide.CREDIT
        return PostingSide.DEBIT

    def _get_descendants(
        self,
        parent_id: UUID,
        accounts_by_parent: dict[UUID, builtins.list[Account]],
    ) -> builtins.list[UUID]:
        descendants = []
        to_visit = [parent_id]
        while to_visit:
            current = to_visit.pop()
            children = accounts_by_parent.get(current, [])
            for child in children:
                descendants.append(child.id)
                to_visit.append(child.id)
        return descendants

    def subtree_ids(
        self,
        account_id: UUID,
        all_accounts: builtins.list[Account] | None = None,
    ) -> builtins.list[UUID]:
        if all_accounts is None:
            all_accounts = self._ensure_roots()
        accounts_by_parent: dict[UUID, list[Account]] = {}
        for acc in all_accounts:
            if acc.parent_id is not None:
                accounts_by_parent.setdefault(acc.parent_id, []).append(acc)
        return [account_id, *self._get_descendants(account_id, accounts_by_parent)]

    def _postings_by_account(
        self, all_accounts: builtins.list[Account], as_of: date | None
    ) -> dict[UUID, builtins.list[Posting]]:
        """Every posting up to `as_of`, grouped by account, in one query: what a list of balances is computed from."""
        grouped: dict[UUID, list[Posting]] = {}
        for posting in self.tr.postings_for_accounts([a.id for a in all_accounts], date_to=as_of or local_today()):
            grouped.setdefault(posting.account_id, []).append(posting)
        return grouped

    def balances(self, account_ids: Sequence[UUID], as_of: date | None = None) -> dict[UUID, Decimal]:
        """The balances of a few accounts that hold entries (no accounts inside them), from one query."""
        all_accounts = self._ensure_roots()
        wanted = [a for a in all_accounts if a.id in set(account_ids)]
        postings = self._postings_by_account(wanted, as_of)
        return {a.id: self._balance_for(a, all_accounts, as_of, postings) for a in wanted}

    def _balance_for(
        self,
        account: Account,
        all_accounts: builtins.list[Account] | None = None,
        as_of: date | None = None,
        postings: dict[UUID, builtins.list[Posting]] | None = None,
    ) -> Decimal:
        """The account's balance: postings dated up to `as_of` (today by default, so entries dated in the future
        do not count yet) on the account and everything inside it."""
        if all_accounts is None:
            all_accounts = self._ensure_roots()
        as_of = as_of or local_today()

        accounts_by_id = {acc.id: acc for acc in all_accounts}
        accounts_by_parent: dict[UUID, list[Account]] = {}
        for acc in all_accounts:
            if acc.parent_id is not None:
                accounts_by_parent.setdefault(acc.parent_id, []).append(acc)

        target_ids = [account.id, *self._get_descendants(account.id, accounts_by_parent)]
        normal_side = self._normal_side(account, accounts_by_id)
        rows = (
            self.tr.postings_for_accounts(target_ids, date_to=as_of)
            if postings is None
            else (p for account_id in target_ids for p in postings.get(account_id, ()))
        )
        balance = Decimal("0.00")
        for posting in rows:
            balance += posting.amount if posting.side == normal_side else -posting.amount
        return balance

    def _to_read(
        self,
        account: Account,
        all_accounts: builtins.list[Account] | None = None,
        as_of: date | None = None,
        postings: dict[UUID, builtins.list[Posting]] | None = None,
    ) -> AccountRead:
        balance = self._balance_for(account, all_accounts, as_of, postings)
        return AccountRead(
            id=account.id,
            name=account.name,
            details=account.details,
            parent_id=account.parent_id,
            balance=balance,
            type=cast(AccountType | None, type_key(account)),
            system_key=cast(
                AccountKey | None,
                account.system_key if account.system_key in (*TYPE_KEYS, *CONTACT_PARENT_KEYS) else None,
            ),
            closed_on=account.closed_on,
            statement_day=account.statement_day,
            due_day=account.due_day,
            bill_rounding=cast(BillRounding, account.bill_rounding),
            contact_account=account.contact_id is not None,
            created=account.created,
            updated=account.updated,
        )

    def opening_balances_account(self, account_id: UUID | None = None) -> Account:
        """Opening Balances, made when the books have none yet (under `account_id`: what a phone already calls it)."""
        return self._opening_balances_account(account_id)

    def find_opening_balances(self) -> UUID | None:
        """The Opening Balances account, made with the first balance that needs it."""
        all_accounts = self._ensure_roots()
        return next((a.id for a in all_accounts if self.is_opening_balances(a, all_accounts)), None)

    def _opening_balances_account(self, account_id: UUID | None = None) -> Account:
        all_accounts = self._ensure_roots()
        equity_root = next(a for a in all_accounts if a.name == "Equity" and a.parent_id is None)
        account = self.ar.read_by_name(OPENING_BALANCES_ACCOUNT_NAME, equity_root.id)
        if account:
            return account
        return self.ar.create(
            AccountBase(
                name=OPENING_BALANCES_ACCOUNT_NAME,
                details="System account for opening balance adjustments",
                parent_id=equity_root.id,
            ),
            account_id=account_id,
        )

    def _post_balance_adjustment(
        self,
        account: Account,
        amount: Decimal,
        payee: str,
        comment: str,
        all_accounts: builtins.list[Account],
        dated: Dated | None = None,
    ) -> None:
        """Post `amount` on the account against Opening Balances, today unless `dated` says otherwise."""
        if amount == 0:
            return

        opening_account = self._opening_balances_account(dated.opening_id if dated else None)
        accounts_by_id = {acc.id: acc for acc in all_accounts}
        accounts_by_id[opening_account.id] = opening_account

        account_side = self._normal_side(account, accounts_by_id)
        opening_side = self._opposite_side(account_side)
        adjustment = abs(amount)
        if amount < 0:
            account_side, opening_side = opening_side, account_side

        self.check_places(adjustment)
        self.tr.create(
            TransactionCreate(
                date=dated.on if dated else local_today(),
                payee=payee,
                comment=comment,
                postings=[
                    PostingCreate(account_id=account.id, side=account_side, amount=adjustment),
                    PostingCreate(account_id=opening_account.id, side=opening_side, amount=adjustment),
                ],
            ),
            transaction_id=dated.entry_id if dated else None,
        )

    # ---- closing ---------------------------------------------------------------------------------

    def _subtree(self, account_id: UUID, all_accounts: builtins.list[Account]) -> builtins.list[Account]:
        children: dict[UUID, list[Account]] = {}
        for a in all_accounts:
            if a.parent_id is not None:
                children.setdefault(a.parent_id, []).append(a)
        found, queue = [], [next(a for a in all_accounts if a.id == account_id)]
        while queue:
            current = queue.pop()
            found.append(current)
            queue.extend(children.get(current.id, []))
        return found

    def close(self, account_id: UUID, today: date | None = None) -> AccountRead:
        """Close an account, and everything inside it: nothing more can be posted to it and it leaves the
        pickers and the accounts list, but its history stays. Refused while anything inside still holds a
        balance (now or in a future-dated entry)."""
        today = today or local_today()
        all_accounts = self._ensure_roots()
        account = next((a for a in all_accounts if a.id == account_id), None)
        if account is None:
            raise ValueError("account not found!")
        if self._is_root(account):
            raise RootAccountError("cannot close system root accounts!")
        if self.is_opening_balances(account, all_accounts) or self.is_type_parent(account):
            raise SystemAccountError(f"cannot close system account '{account.name}'!")
        self._refuse_contact(account, "closed")
        subtree = self._subtree(account_id, all_accounts)
        for when in (today, date(2999, 12, 31)):
            postings = self._postings_by_account(subtree, when)  # one read for everything inside, not one each
            for member in subtree:
                balance = self._balance_for(member, all_accounts, when, postings)
                if balance != 0:
                    raise ValueError(
                        f"'{member.name}' still holds {balance:f}: move or spend it first, then close "
                        f"{'it' if member.id == account_id else account.name}!"
                    )
        self.ar.set_closed([m.id for m in subtree if m.closed_on is None], today)
        self.ar.db.commit()
        return self._to_read(self._read(account_id), self._ensure_roots())

    @staticmethod
    def order_key(account: Account | AccountRead, order: Sequence[str] = TYPE_KEYS) -> tuple:
        """How accounts are listed: by type, in the person's order (a type's parent in its type's place), then by name;
        untyped ones last."""
        kind = account.type or account.system_key or ""
        return (order.index(kind) if kind in order else len(order), account.name.lower())

    def reopen(self, account_id: UUID) -> AccountRead:
        """Reopen an account with everything inside it, and the groups above it (an open account sits in open groups)."""
        all_accounts = self._ensure_roots()
        by_id = {a.id: a for a in all_accounts}
        if account_id not in by_id:
            raise ValueError("account not found!")
        ids = [m.id for m in self._subtree(account_id, all_accounts)]
        current = by_id[account_id]
        while current.parent_id is not None:
            current = by_id[current.parent_id]
            ids.append(current.id)
        self.ar.set_closed([i for i in ids if by_id[i].closed_on is not None], None)
        self.ar.db.commit()
        return self._to_read(self._read(account_id), self._ensure_roots())

    def _check_name_free(
        self, name: str, parent_id: UUID | None, all_accounts: builtins.list[Account], exclude: UUID | None = None
    ) -> None:
        """Two accounts under one root may not read the same (capitals aside), whatever their types or parents: a
        person names an account by its name alone (HDFC) as well as by its path (Assets:Cash:HDFC), so the name must
        tell accounts apart. A type's own parent and a root are not counted. A person's accounts stand apart: they are
        named after the person (whose names are unique among contacts) and never by a name alone."""
        by_id = {a.id: a for a in all_accounts}
        parent = by_id.get(parent_id) if parent_id is not None else None
        if parent is None:
            return
        root = self.root_name(parent, by_id)
        wanted = name.casefold()
        if parent.system_key in TYPE_KEYS and wanted == CONTACTS_NAME.casefold():
            raise ValueError(f"'{CONTACTS_NAME}' is where finode keeps your contacts' accounts: pick another name!")
        for other in all_accounts:
            if (
                other.id != exclude
                and other.parent_id is not None
                and other.system_key is None
                and other.contact_id is None
                and other.name.casefold() == wanted
                and self.root_name(other, by_id) == root
            ):
                raise ValueError(f"{root} already has an account called '{other.name}'!")

    def same(self, account: AccountCreate) -> UUID | None:
        """The person's open account of the same type and name (capitals aside), if there is one."""
        wanted = account.name.casefold()
        for other in self.ar.list():
            open_ = other.closed_on is None and other.contact_id is None and other.system_key is None
            if open_ and other.type == account.type and other.name.casefold() == wanted:
                return other.id
        return None

    @staticmethod
    def _check_bill_days(type_: str | None, statement_day: int | None, due_day: int | None) -> None:
        """A statement day and a due day belong to a Credit account (a card's bill), not to a Loan or anything else."""
        if statement_day is None and due_day is None:
            return
        if type_ != "liabilities.cards":
            raise ValueError("statement and due days belong to a Credit account!")

    def create(
        self,
        account: AccountCreate,
        *,
        commit: bool = True,
        account_id: UUID | None = None,
        dated: Dated | None = None,
    ) -> AccountRead:
        """Add an account of a type (`account.type`), under that type's parent. Cash and Credit are part of the budget,
        Reserve and Loan are not (the type decides; it never changes). `account_id` and `dated` are what a phone already
        gave it."""
        all_accounts = self._ensure_roots()
        parent = self.type_parent(all_accounts, account.type)
        fields = account.model_dump(include=set(AccountFields.model_fields))
        return self._create(
            AccountBase(**fields, parent_id=parent.id, type=account.type),
            account.balance,
            all_accounts,
            commit,
            account_id=account_id,
            dated=dated,
        )

    def create_contact_accounts(self, contact_id: UUID, name: str) -> dict[str, UUID]:
        """A person's accounts, by type (the caller commits): one of each, named after them, under that type's Contacts
        (made with the first person)."""
        all_accounts = self._ensure_roots()
        made: dict[str, UUID] = {}
        for key, parent_key in CONTACT_PARENTS.items():
            parent = next((a for a in all_accounts if a.system_key == parent_key), None)
            if parent is None:
                parent = self.ar.create(
                    AccountBase(
                        name=CONTACTS_NAME,
                        details="What your contacts owe you"
                        if TYPE_ROOTS[key] == "Assets"
                        else "What you owe your contacts",
                        parent_id=self.type_parent(all_accounts, key).id,
                        system_key=cast(AccountKey, parent_key),
                    )
                )
            account = AccountBase(name=name, parent_id=parent.id, type=cast(AccountType, key))
            made[key] = self.ar.create(account, contact_id=contact_id).id
        return made

    def _create(
        self,
        account: AccountBase,
        balance: Decimal,
        all_accounts: builtins.list[Account],
        commit: bool,
        key: str | None = None,
        account_id: UUID | None = None,
        dated: Dated | None = None,
    ) -> AccountRead:
        """`key`: a type key no account a person adds carries (none today)."""
        parent = next(a for a in all_accounts if a.id == account.parent_id)
        # Contacts' accounts are not counted: contacts have a limit of their own.
        contacts = self.ar.contact_account_ids()
        ensure_room(len([a for a in all_accounts if a.id not in contacts]), settings.max_accounts, "accounts")
        if parent.closed_on is not None:
            raise ValueError(f"'{parent.name}' is closed: reopen it to add accounts to it!")
        self._check_name_free(account.name, account.parent_id, all_accounts)
        self._check_bill_days(account.type, account.statement_day, account.due_day)
        created = self.ar.create(account, account_id=account_id)
        if key is not None:
            created.type = key
            self.ar.db.add(created)
            self.ar.db.flush()
        all_accounts_with_created = [*all_accounts, created]

        try:
            self._post_balance_adjustment(
                created,
                balance,
                "Opening balance",
                "Initial account balance",
                all_accounts_with_created,
                dated,
            )
        except ValueError:
            self.ar.db.rollback()
            raise
        if commit:
            self.ar.db.commit()
        return self._to_read(created, self._ensure_roots())  # one fresh list: a commit makes every loaded row stale

    def read(self, account_id: UUID, as_of: date | None = None) -> AccountRead | None:
        all_accounts = self._ensure_roots()
        account = next((a for a in all_accounts if a.id == account_id), None)
        if not account:
            return None
        return self._to_read(account, all_accounts, as_of)

    def list(self, root_name: str | None = None, as_of: date | None = None) -> builtins.list[AccountRead]:
        all_accounts = self._ensure_roots()
        accounts_by_id = {acc.id: acc for acc in all_accounts}

        # A category is an account under Expenses or Income (2026-12-19), but the apps still read categories from
        # /api/categories: the account list leaves them out until they read them here.
        roots = {a.id for a in all_accounts if a.parent_id is None and a.name in GROUP_POSTING_ROOT_NAMES}
        filtered = [a for a in all_accounts if a.parent_id not in roots]
        if root_name is not None:
            filtered = [a for a in filtered if self._get_root_name(a, accounts_by_id) == root_name]
        postings = self._postings_by_account(all_accounts, as_of)  # one query for every balance
        return [self._to_read(account, all_accounts, as_of, postings) for account in filtered]

    def register(self, account_id: UUID, own_only: bool = False) -> builtins.list[RegisterEntry] | None:
        """Return the account's activity oldest first with a running balance.

        Postings on sub-accounts count towards the account, matching how its
        balance is derived, unless `own_only` asks for what was posted to the account itself. Each entry's change is signed by the account's
        normal side, so it adds up to the account balance.
        """
        all_accounts = self._ensure_roots()
        account = next((a for a in all_accounts if a.id == account_id), None)
        if not account:
            return None

        accounts_by_id = {acc.id: acc for acc in all_accounts}
        target_ids = {account_id} if own_only else self.subtree_ids(account_id, all_accounts)
        normal_side = self._normal_side(account, accounts_by_id)

        changes: dict[UUID, Decimal] = {}
        rows = self.tr.postings_for_accounts(list(target_ids))
        loaded = self.tr.read_many(list({p.transaction_id for p in rows}))  # one query for every transaction it needs
        for posting in rows:
            signed = posting.amount if posting.side == normal_side else -posting.amount
            changes[posting.transaction_id] = changes.get(posting.transaction_id, Decimal("0.00")) + signed

        transactions = [loaded[transaction_id] for transaction_id in changes if transaction_id in loaded]
        transactions.sort(key=lambda t: (t.date, t.created))
        postings_of = self.tr.postings_for_transactions(list(changes))
        related = self.tr.related_refs([t.related_id for t in transactions])
        icon_of = self._icon_of(all_accounts, accounts_by_id)

        entries = []
        balance = Decimal("0.00")
        for transaction in transactions:
            balance += changes[transaction.id]
            counter_accounts = []
            own = [p for p in postings_of.get(transaction.id, []) if p.account_id in target_ids]
            for posting in postings_of.get(transaction.id, []):
                if posting.account_id in target_ids:
                    continue
                name = self._counter_name(posting, accounts_by_id)
                if name not in counter_accounts:
                    counter_accounts.append(name)
            entries.append(
                RegisterEntry(
                    transaction_id=transaction.id,
                    date=transaction.date,
                    payee=transaction.payee,
                    comment=transaction.comment,
                    counter_accounts=counter_accounts,
                    change=changes[transaction.id],
                    balance=balance,
                    related=related.get(transaction.related_id) if transaction.related_id else None,
                    posted_on=next((p.posted_on for p in own if p.posted_on), None),
                    icon=(mark := icon_of(postings_of.get(transaction.id, [])))[0],
                    tint=mark[1],
                    categorised=self._categorised(postings_of.get(transaction.id, []), accounts_by_id),
                )
            )
        return entries

    def _categorised(self, postings: Sequence[Posting], accounts_by_id: dict[UUID, Account]) -> bool:
        """Whether a line of the entry is spending or earning: its row's icon then shows the category."""
        return any(
            self._get_root_name(accounts_by_id[p.account_id], accounts_by_id) in GROUP_POSTING_ROOT_NAMES
            for p in postings
        )

    def _icon_of(
        self, all_accounts: builtins.list[Account], accounts_by_id: dict[UUID, Account]
    ) -> Callable[[Sequence[Posting]], tuple[str, str | None]]:
        """What an entry's row leads with (services/ledger/row_icon.py): its icon and the colour picked for its category, from
        what is already loaded: no query per row."""
        roots = {a.id: self._get_root_name(a, accounts_by_id) for a in all_accounts}
        categories = CategoryRepository(self.ar.db, self.ar.uid).list()
        icons = {c.id: c.icon for c in categories}
        tints = {c.id: c.tint for c in categories if c.tint}
        contacts = self.ar.contact_account_ids()
        opening = next((a.id for a in all_accounts if self.is_opening_balances(a, all_accounts)), None)
        types = {a.id: icon for a in all_accounts if (icon := type_icon(a))}
        return lambda postings: (
            row_icon(
                postings,
                [p.account_id for p in postings if p.side == PostingSide.DEBIT],
                roots,
                icons,
                contacts,
                opening,
                types,
            ),
            row_tint(postings, roots, tints),
        )

    def _counter_name(self, posting: Posting | PostingBase, accounts_by_id: dict[UUID, Account]) -> str:
        """What the other side of an entry is called in an account's list: a line on Expenses or Income is named for
        its category (Groceries), not for the account every expense and income is posted to."""
        account = accounts_by_id[posting.account_id]
        if account.parent_id is None and account.name in GROUP_POSTING_ROOT_NAMES:
            category = next(
                (c for c in CategoryRepository(self.ar.db, self.ar.uid).list() if c.id == posting.category_id), None
            )
            return category.name if category is not None else "Uncategorised"
        return account.name

    def merge(self, source_id: UUID, target_id: UUID, dry_run: bool = False) -> MergeResult:
        """Make one account part of another: every entry and shared bill of `source` becomes the
        target's, and `source` is deleted. All or nothing. The source must be a plain account
        (no sub-accounts) under the same top-level account as the target, which must be open and able to take
        postings. Refused when an entry has both accounts on opposite sides (it would pay an account from
        itself) or when only one of them is part of the budget (that would change Unallocated)."""
        all_accounts = self._ensure_roots()
        by_id = {a.id: a for a in all_accounts}
        source, target = by_id.get(source_id), by_id.get(target_id)
        if source is None or target is None:
            raise ValueError("account not found!")
        if source_id == target_id:
            raise ValueError("an account cannot be merged into itself!")
        for account in (source, target):
            if self._is_root(account):
                raise RootAccountError("cannot merge a top-level account!")
            if self.is_opening_balances(account, all_accounts) or self.is_type_parent(account):
                raise SystemAccountError(f"cannot merge system account '{account.name}'!")
        self._refuse_contact(source, "merged")
        self._refuse_contact(target, "merged")
        if self._get_root_name(source, by_id) != self._get_root_name(target, by_id):
            raise ValueError("cannot merge accounts of different kinds (an asset into a liability, say)!")
        if source.type != target.type:
            raise ValueError("only two accounts of the same type can be merged!")
        if target.closed_on is not None:
            raise ValueError(f"'{target.name}' is closed: reopen it first!")
        both = self.tr.opposite_sides(source_id, target_id)
        if both:
            raise ValueError(
                f"{both} entries move money between '{source.name}' and '{target.name}': edit or delete them first, "
                "or they would pay an account from itself!"
            )
        balance = self._to_read(source, all_accounts).balance
        transaction_ids = self.tr.transactions_touching(source_id)
        result = MergeResult(
            dry_run=dry_run,
            merged=not dry_run,
            source=self._path(source, by_id),
            into=self._path(target, by_id),
            balance_moved=balance,
            entries_moved=len(transaction_ids),
        )
        if dry_run:
            return result
        try:
            self.tr.repoint_account(source_id, target_id, self.ar.origin)
            self.delete(source_id)  # commits
        except Exception:
            self.ar.db.rollback()
            raise
        return result

    def check_balance(
        self, account_id: UUID, statement_balance: Decimal, as_of: date | None = None, days: int = 14
    ) -> BalanceCheck | None:
        """Set a statement's balance against the books on the same day and list the entries that could explain a
        difference. Nothing is changed. Balances read as the app shows them (a card's is what is owed)."""
        day = as_of or local_today()
        account = self.read(account_id, day)
        if account is None:
            return None
        by_id = {a.id: a for a in self._ensure_roots()}
        window = day - timedelta(days=days)
        entries = [e for e in (self.register(account_id) or []) if window <= e.date <= day]
        difference = statement_balance - account.balance
        return BalanceCheck(
            account_id=account_id,
            path=self._path(by_id[account_id], by_id),
            as_of=day,
            book_balance=account.balance,
            statement_balance=statement_balance,
            difference=difference,
            matches=difference == 0,
            recent=entries,
            same_size_as_difference=[e for e in entries if difference != 0 and abs(e.change) == abs(difference)],
        )

    def bill(self, account_id: UUID, today: date | None = None) -> CardBill | None:
        """The bill of a liability account with a statement day and a due day: what was owed when the latest statement
        closed, less the payments and refunds since. None for an account that does not exist; ValueError when the days
        are not set."""
        day = today or local_today()
        account = next((a for a in self._ensure_roots() if a.id == account_id), None)
        if account is None:
            return None
        if account.statement_day is None or account.due_day is None:
            raise ValueError(f"'{account.name}' has no statement day and due day: set them first!")
        return self._bill_of(account, self.tr.posting_facts([account_id]), day)

    def _bill_of(self, account: Account, facts: Sequence[Any], day: date) -> CardBill:
        """One account's bill from its posting facts (the days are set)."""
        statement_day, due_day = cast(int, account.statement_day), cast(int, account.due_day)
        statement = cards.last_statement(statement_day, day)
        owed = paid = spent = total = Decimal("0.00")
        for fact in facts:
            # A line counts by the day the account posts it (an entry's own date when none was given).
            posted = fact.posted_on or fact.date
            if posted > day:
                continue
            credit = fact.side == PostingSide.CREDIT
            value = fact.amount if credit else -fact.amount
            total += value
            if posted <= statement:
                owed += value
            elif credit:
                spent += fact.amount
            else:
                paid += fact.amount
        owed = max(owed, Decimal("0.00"))
        billed = cards.round_bill(owed, account.bill_rounding)
        due = cards.due_date(statement, statement_day, due_day)
        return CardBill(
            account_id=account.id,
            statement_day=statement_day,
            due_day=due_day,
            statement_date=statement,
            due_date=due,
            next_statement_date=cards.next_statement(statement_day, day),
            days_to_due=(due - day).days,
            statement_balance=owed,
            statement_due=billed,
            rounded_by=billed - owed,
            paid_since=paid,
            spent_since=spent,
            bill=max(billed - paid, Decimal("0.00")),
            owed_total=max(total, Decimal("0.00")),
        )

    def bill_and_cycle(self, account_id: UUID, day: date, end: date | None = None) -> tuple[CardBill, CardCycle] | None:
        """A card's bill and one of its billing cycles (the one whose statement falls on or after `end`; the current
        one when `end` is None or later), from one read of its lines. None for an account that does not exist or has no
        statement and due days."""
        account = next((a for a in self._ensure_roots() if a.id == account_id), None)
        if account is None or account.statement_day is None or account.due_day is None:
            return None
        facts = self.tr.posting_facts([account.id])
        statement_day = cast(int, account.statement_day)
        # The cycle still open: the one after the latest statement (on a statement day, that day's statement is closed).
        current = cards.next_statement(statement_day, day)
        last = min(cards.cycle_end(statement_day, end), current) if end else current
        start = cards.cycle_start(statement_day, last)
        owed = spent = paid = Decimal("0.00")
        first: date | None = None
        for fact in facts:
            posted = fact.posted_on or fact.date
            if posted > day:
                continue
            first = posted if first is None else min(first, posted)
            credit = fact.side == PostingSide.CREDIT
            if posted <= last:
                owed += fact.amount if credit else -fact.amount
            if start <= posted <= last:
                if credit:
                    spent += fact.amount
                else:
                    paid += fact.amount
        bill = self._bill_of(account, facts, day)
        closed = last != current
        cycles = self._cycle_choices(statement_day, facts, day, current, first)
        cycle = CardCycle(
            start=start,
            end=last,
            current=not closed,
            latest_statement=last == bill.statement_date,
            spent=spent,
            paid=paid,
            statement_balance=max(owed, Decimal("0.00")) if closed else None,
            due_date=cards.due_date(last, statement_day, cast(int, account.due_day)) if closed else None,
            previous=start - timedelta(days=1) if first is not None and first < start else None,
            next=cards.cycle_end(statement_day, last + timedelta(days=1)) if closed else None,
            cycles=cycles,
        )
        return bill, cycle

    @staticmethod
    def _cycle_choices(
        statement_day: int, facts: Sequence[Any], day: date, current: date, first: date | None
    ) -> builtins.list[CycleChoice]:
        """Every billing cycle from the current one back to the one holding the card's first line (at least
        `LEAST_CYCLE_CHOICES` once it has one, at most `MAX_CYCLE_CHOICES`), newest first, with what was spent in each and what each statement billed."""
        spent: dict[date, Decimal] = {}
        moved: dict[date, Decimal] = {}
        for fact in facts:
            posted = fact.posted_on or fact.date
            if posted > day:
                continue
            end = cards.cycle_end(statement_day, posted)
            credit = fact.side == PostingSide.CREDIT
            moved[end] = moved.get(end, Decimal("0.00")) + (fact.amount if credit else -fact.amount)
            if credit:
                spent[end] = spent.get(end, Decimal("0.00")) + fact.amount
        ends = [current]
        while first is not None and len(ends) < MAX_CYCLE_CHOICES:
            start = cards.cycle_start(statement_day, ends[-1])
            if first >= start and len(ends) >= LEAST_CYCLE_CHOICES:
                break
            ends.append(start - timedelta(days=1))
        # What was owed at each statement: everything up to it, the cycles older than the list's last included.
        owed = sum((v for end, v in moved.items() if end < ends[-1]), Decimal("0.00"))
        choices: builtins.list[CycleChoice] = []
        for end in reversed(ends):
            owed += moved.get(end, Decimal("0.00"))
            choices.append(
                CycleChoice(
                    start=cards.cycle_start(statement_day, end),
                    end=end,
                    current=end == current,
                    spent=spent.get(end, Decimal("0.00")),
                    statement_balance=None if end == current else max(owed, Decimal("0.00")),
                )
            )
        return choices[::-1]

    def _bills(self, accounts: Sequence[Account], day: date) -> dict[UUID, CardBill]:
        """The bill of each open account that has its statement and due days, from one read of their lines (none when
        no account has its days)."""
        with_days = [
            a for a in accounts if a.statement_day is not None and a.due_day is not None and a.closed_on is None
        ]
        facts: dict[UUID, list[Any]] = {a.id: [] for a in with_days}
        for fact in self.tr.posting_facts(list(facts)):
            facts[fact.account_id].append(fact)
        return {a.id: self._bill_of(a, facts[a.id], day) for a in with_days}

    def bills_due(self, today: date | None = None) -> builtins.list[tuple[str, CardBill]]:
        """The bills of `bills_to_pay` that are due within `cards.DUE_SOON_DAYS` days or already overdue."""
        return [(path, bill) for path, bill in self.bills_to_pay(today) if bill.days_to_due <= cards.DUE_SOON_DAYS]

    def bills_to_pay(self, today: date | None = None) -> builtins.list[tuple[str, CardBill]]:
        """The open liability accounts with something left to pay, as (name, bill), the most overdue first. One query
        however many cards, none while no account has its days set."""
        day = today or local_today()
        accounts = self._ensure_roots()
        by_id = {a.id: a for a in accounts}
        liabilities = [a for a in accounts if self._get_root_name(a, by_id) == "Liabilities"]
        found = [
            (self._path(by_id[account_id], by_id), bill)
            for account_id, bill in self._bills(liabilities, day).items()
            if bill.bill > 0
        ]
        return sorted(found, key=lambda pair: (pair[1].days_to_due, pair[0]))

    def register_page(
        self,
        account_id: UUID,
        today: date,
        offset: int = 0,
        limit: int = REGISTER_PAGE,
        span: tuple[date, date] | None = None,
        by_posting: bool = True,
    ) -> RegisterPage | None:
        """An account's activity for its page without reading all of it: the newest `limit` entries up to today (then
        whatever finishes the last day, so a day is never split between two chunks), starting `offset` entries in, plus
        everything dated after today. Only what is shown has its payee and other accounts read; the running balance
        comes from the postings alone. Entries are the same as `register` gives. `span` (a card's billing cycle, first
        and last day) keeps only the entries the account posts in it (its lines' posting date, else the entry's date),
        and what is dated ahead only while the span reaches today. `by_posting=False` places entries by their own date
        instead (a month of an account that is not a card). The page then also says what the balance was before the
        span and what came in and went out within it."""
        all_accounts = self._ensure_roots()
        account = next((a for a in all_accounts if a.id == account_id), None)
        if not account:
            return None
        accounts_by_id = {acc.id: acc for acc in all_accounts}
        target_ids = self.subtree_ids(account_id, all_accounts)
        normal_side = self._normal_side(account, accounts_by_id)
        changes: dict[UUID, Decimal] = {}
        when: dict[UUID, tuple] = {}
        posts: dict[UUID, date] = {}
        for transaction, side, amount, posted_on, day, created, _account in self.tr.posting_facts(target_ids):
            signed = amount if side == normal_side else -amount
            changes[transaction] = changes.get(transaction, Decimal("0.00")) + signed
            when[transaction] = (day, created)
            posts[transaction] = max(posts.get(transaction, day), posted_on or day)
        ordered = sorted(changes, key=lambda transaction_id: when[transaction_id])
        balances: dict[UUID, Decimal] = {}
        running = Decimal("0.00")
        for transaction_id in ordered:
            running += changes[transaction_id]
            balances[transaction_id] = running
        history = [transaction_id for transaction_id in reversed(ordered) if when[transaction_id][0] <= today]
        ahead = [transaction_id for transaction_id in ordered if when[transaction_id][0] > today]
        opening = money_in = money_out = Decimal("0.00")
        near = None
        if span is not None:
            day_of = posts if by_posting else {t: when[t][0] for t in when}
            near = nearest((day_of[t] for t in history), *span)
            opening = sum((changes[t] for t in history if day_of[t] < span[0]), Decimal("0.00"))
            history = [t for t in history if span[0] <= day_of[t] <= span[1]]
            money_in = sum((changes[t] for t in history if changes[t] > 0), Decimal("0.00"))
            money_out = -sum((changes[t] for t in history if changes[t] < 0), Decimal("0.00"))
            ahead = ahead if span[1] >= today else []
        chunk = history[offset : offset + limit]
        while (
            chunk and offset + len(chunk) < len(history) and when[history[offset + len(chunk)]][0] == when[chunk[-1]][0]
        ):
            chunk.append(history[offset + len(chunk)])
        wanted = [*chunk, *ahead]
        loaded = self.tr.read_many(wanted)
        postings_of = self.tr.postings_for_transactions(wanted)
        related = self.tr.related_refs([t.related_id for t in loaded.values()])
        icon_of = self._icon_of(all_accounts, accounts_by_id)

        def entry(transaction_id: UUID) -> RegisterEntry:
            transaction = loaded[transaction_id]
            counter: builtins.list[str] = []
            own = [p for p in postings_of.get(transaction_id, []) if p.account_id in target_ids]
            for posting in postings_of.get(transaction_id, []):
                if posting.account_id in target_ids:
                    continue
                name = self._counter_name(posting, accounts_by_id)
                if name not in counter:
                    counter.append(name)
            return RegisterEntry(
                transaction_id=transaction_id,
                date=transaction.date,
                payee=transaction.payee,
                comment=transaction.comment,
                counter_accounts=counter,
                change=changes[transaction_id],
                balance=balances[transaction_id],
                related=related.get(transaction.related_id) if transaction.related_id else None,
                posted_on=next((p.posted_on for p in own if p.posted_on), None),
                accounts=list(dict.fromkeys(accounts_by_id[p.account_id].name for p in own))
                if len(target_ids) > 1
                else [],
                icon=(mark := icon_of(postings_of.get(transaction_id, [])))[0],
                tint=mark[1],
                categorised=self._categorised(postings_of.get(transaction_id, []), accounts_by_id),
            )

        return RegisterPage(
            entries=[entry(t) for t in chunk if t in loaded],
            upcoming=[entry(t) for t in ahead if t in loaded],
            total=len(history),
            next_offset=offset + len(chunk),
            has_more=offset + len(chunk) < len(history),
            opening=opening,
            money_in=money_in,
            money_out=money_out,
            nearest=near,
            changes=[] if by_posting else [(when[t][0], changes[t]) for t in ordered if when[t][0] <= today],
        )

    def update(self, account_id: UUID, data: AccountUpdate, dated: Dated | None = None) -> AccountRead | None:
        """Change what `data` names. A `balance` is what the account holds today, or on the day it is `dated`: the
        difference is recorded as an entry of that day."""
        all_accounts = self._ensure_roots()
        account = next((a for a in all_accounts if a.id == account_id), None)
        if not account:
            raise ValueError(f"account '{account_id}' not found!")

        is_system_root = self._is_root(account)
        is_opening = self.is_opening_balances(account, all_accounts) or self.is_type_parent(account)
        if data.model_fields_set:
            self._refuse_contact(account, "changed")

        if is_opening and "name" in data.model_fields_set and data.name != account.name:
            raise SystemAccountError(f"cannot change name of system account '{account.name}'!")
        if is_opening and "balance" in data.model_fields_set and data.balance is not None:
            raise SystemAccountError(f"cannot set balance of system account '{account.name}'!")
        if is_system_root and "name" in data.model_fields_set and data.name != account.name:
            raise RootAccountError("cannot change name of a system root account!")

        if not is_opening and "name" in data.model_fields_set and data.name:
            self._check_name_free(data.name, account.parent_id, all_accounts, exclude=account_id)

        if "balance" in data.model_fields_set and data.balance is not None and is_system_root:
            raise RootAccountError("cannot set balance of a root account!")

        if "statement_day" in data.model_fields_set or "due_day" in data.model_fields_set:
            statement_day = data.statement_day if "statement_day" in data.model_fields_set else account.statement_day
            due_day = data.due_day if "due_day" in data.model_fields_set else account.due_day
            if (statement_day is None) != (due_day is None):
                raise ValueError("give both the statement day and the due day, or neither!")
            self._check_bill_days(account.type, statement_day, due_day)

        if account.closed_on is not None and "balance" in data.model_fields_set and data.balance is not None:
            raise ValueError(f"'{account.name}' is closed: reopen it to change its balance!")
        updated = self.ar.update(account_id, data)
        if not updated:
            raise RuntimeError(f"failed to update account '{account_id}'!")

        all_accounts = [a if a.id != account_id else updated for a in all_accounts]

        if "balance" in data.model_fields_set and data.balance is not None:
            current_balance = self._balance_for(updated, all_accounts, dated.on if dated else None)
            try:
                self._post_balance_adjustment(
                    updated,
                    data.balance - current_balance,
                    "Balance adjustment",
                    "Result of direct account balance update",
                    all_accounts,
                    dated,
                )
            except ValueError:
                self.ar.db.rollback()
                raise

        self.ar.db.commit()
        return self._to_read(updated, self._ensure_roots())

    def _read(self, account_id: UUID) -> Account:
        """The account, which must exist (it was just found or changed)."""
        account = self.ar.read(account_id)
        if account is None:
            raise ValueError("account not found!")
        return account

    def _path(self, account: Account, by_id: dict[UUID, Account]) -> str:
        names: builtins.list[str] = []
        seen: set[UUID] = set()
        current: Account | None = account
        while current is not None and current.id not in seen:
            seen.add(current.id)
            names.append(current.name)
            current = by_id.get(current.parent_id) if current.parent_id else None
        return ":".join(reversed(names))

    def closed(self) -> builtins.list[dict]:
        """The accounts that were closed: the outermost of each closed branch, newest first."""
        all_accounts = self._ensure_roots()
        by_id = {a.id: a for a in all_accounts}
        top = [
            a
            for a in all_accounts
            if a.closed_on is not None
            and not self._is_root(a)
            and not (a.parent_id in by_id and by_id[a.parent_id].closed_on is not None)
        ]
        top.sort(key=lambda a: (a.closed_on, a.name), reverse=True)
        return [
            {
                "id": a.id,
                "name": a.name,
                "path": self._path(a, by_id),
                "root": self._get_root_name(a, by_id),
                "closed_on": a.closed_on,
            }
            for a in top
        ]

    def delete(self, account_id: UUID) -> AccountRead | None:
        all_accounts = self._ensure_roots()
        account = next((a for a in all_accounts if a.id == account_id), None)
        if not account:
            raise ValueError(f"account '{account_id}' not found!")

        is_system_root = self._is_root(account)
        if is_system_root:
            raise RootAccountError("cannot delete system root accounts!")

        if self.is_opening_balances(account, all_accounts) or self.is_type_parent(account):
            raise SystemAccountError(f"cannot delete system account '{account.name}'!")
        self._refuse_contact(account, "deleted")

        if self.ar.has_children(account_id):
            raise AccountInUseError("account has sub-accounts")
        if self.tr.postings_for_account(account_id):
            raise AccountInUseError("account has postings")

        account_read = self._to_read(account, all_accounts)
        deleted = self.ar.delete(account_id)
        if not deleted:
            raise ValueError(f"account '{account_id}' not found!")
        self.ar.db.commit()
        return account_read
