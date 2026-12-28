"""Turns a request into "this user": opens the database session and builds repositories and services bound to the user's id."""

from typing import Annotated

from fastapi import Depends, Request
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from sqlmodel import Session, create_engine

from .auth.identity import CurrentUser, require_authenticated_user
from .config import settings
from .observability import telemetry
from .repositories import (
    AccountRepository,
    EnvelopeRepository,
    ProfileRepository,
    TransactionRepository,
)
from .repositories.api_token import ApiTokenRepository
from .repositories.edits import EditRepository
from .repositories.merges import MergeRepository
from .repositories.oauth_grant import OAuthGrantRepository
from .repositories.obligation import ObligationRepository
from .repositories.shared_expense import SharedExpenseRepository
from .repositories.sync import SyncRepository
from .services import (
    AccountService,
    BudgetService,
    ComingUpService,
    DataService,
    ProfileService,
    ReportService,
    TransactionService,
)
from .services.access.api_token import ApiTokenService
from .services.access.oauth_grant import OAuthGrantService
from .services.budget.envelope import EnvelopeService
from .services.contacts.contact import ContactService
from .services.contacts.contact_summary import ContactSummaryService
from .services.contacts.expense_sharing import ExpenseSharingService
from .services.contacts.income_sharing import IncomeSharingService
from .services.contacts.obligation import ObligationService
from .services.contacts.settlement import SettlementService
from .services.contacts.transfer import TransferService
from .services.data.backup import BackupService
from .services.data.erase import EraseService
from .services.entries.entry import EntryService
from .services.ledger.categorise import CategoriseService
from .services.ledger.category import CategoryService
from .services.pages.todo import TodoService
from .services.sync.phone import PhoneService
from .services.sync.sync import SyncService

# pool_pre_ping: a pooled connection is checked before use and replaced if the database dropped it (a restart or
# maintenance on the far side), instead of failing the next query. The pool never grows past this process's share of the
# connections the database allows: a request that finds none free waits for one, and is not refused by the database.
engine = create_engine(
    settings.database_url,
    echo=settings.database_echo,
    pool_pre_ping=True,
    pool_size=settings.connections_per_process,
    max_overflow=0,
    # An error's message would otherwise list the values being saved (payees, amounts), and go into the log.
    hide_parameters=not settings.database_echo,
)
SQLAlchemyInstrumentor().instrument(
    engine=engine, tracer_provider=telemetry.tracer_provider, meter_provider=telemetry.meter_provider
)


def get_db_session():
    with Session(engine) as session:
        yield session


def origin_of(request: Request) -> str:
    """Who is writing, as entries record it: "web" for the finode app (signed in with its cookie session), "api" for a
    request that sends its own bearer token (a script). Assistants come through /mcp, which names them itself."""
    return "api" if request.headers.get("authorization") else "web"


def get_account_repository(
    request: Request,
    db: Session = Depends(get_db_session),
    user: CurrentUser = Depends(require_authenticated_user),
) -> AccountRepository:
    origin = origin_of(request)
    return AccountRepository(db, user.id, origin=origin)


def get_transaction_repository(
    db: Session = Depends(get_db_session),
    user: CurrentUser = Depends(require_authenticated_user),
) -> TransactionRepository:
    return TransactionRepository(db, user.id)


def get_profile_repository(
    db: Session = Depends(get_db_session),
    user: CurrentUser = Depends(require_authenticated_user),
) -> ProfileRepository:
    return ProfileRepository(db, user.id)


def get_account_service(
    ar: AccountRepository = Depends(get_account_repository),
    tr: TransactionRepository = Depends(get_transaction_repository),
    pr: ProfileRepository = Depends(get_profile_repository),
) -> AccountService:
    return AccountService(ar, tr, pr)


def get_category_service(accounts: AccountService = Depends(get_account_service)) -> CategoryService:
    return CategoryService(accounts)


def get_contact_service(accounts: AccountService = Depends(get_account_service)) -> ContactService:
    return ContactService(accounts)


def get_obligation_repository(
    db: Session = Depends(get_db_session), user: CurrentUser = Depends(require_authenticated_user)
) -> ObligationRepository:
    return ObligationRepository(db, user.id)


def get_obligation_service(
    tr: TransactionRepository = Depends(get_transaction_repository),
    ob: ObligationRepository = Depends(get_obligation_repository),
) -> ObligationService:
    return ObligationService(tr, ob)


def get_contact_transactions(
    request: Request,
    tr: TransactionRepository = Depends(get_transaction_repository),
    ar: AccountRepository = Depends(get_account_repository),
    pr: ProfileRepository = Depends(get_profile_repository),
) -> TransactionService:
    """The transaction service the contact workflows use: the only one that may post to a contact's accounts."""
    origin = origin_of(request)
    return TransactionService(tr, ar, pr, origin=origin, contacts=True)


def get_settlement_service(
    contacts: ContactService = Depends(get_contact_service),
    transactions: TransactionService = Depends(get_contact_transactions),
    ob: ObligationRepository = Depends(get_obligation_repository),
    obligations: ObligationService = Depends(get_obligation_service),
    db: Session = Depends(get_db_session),
    user: CurrentUser = Depends(require_authenticated_user),
) -> SettlementService:
    return SettlementService(contacts, transactions, ob, obligations, SharedExpenseRepository(db, user.id))


def get_transfer_service(
    contacts: ContactService = Depends(get_contact_service),
    transactions: TransactionService = Depends(get_contact_transactions),
    ob: ObligationRepository = Depends(get_obligation_repository),
    settlements: SettlementService = Depends(get_settlement_service),
) -> TransferService:
    return TransferService(contacts, transactions, ob, settlements)


def get_expense_sharing_service(
    contacts: ContactService = Depends(get_contact_service),
    transactions: TransactionService = Depends(get_contact_transactions),
    ob: ObligationRepository = Depends(get_obligation_repository),
    db: Session = Depends(get_db_session),
    user: CurrentUser = Depends(require_authenticated_user),
) -> ExpenseSharingService:
    return ExpenseSharingService(contacts, transactions, ob, SharedExpenseRepository(db, user.id))


def get_income_sharing_service(
    contacts: ContactService = Depends(get_contact_service),
    transactions: TransactionService = Depends(get_contact_transactions),
    ob: ObligationRepository = Depends(get_obligation_repository),
) -> IncomeSharingService:
    return IncomeSharingService(contacts, transactions, ob)


def get_contact_summary_service(
    contacts: ContactService = Depends(get_contact_service),
    tr: TransactionRepository = Depends(get_transaction_repository),
    ob: ObligationRepository = Depends(get_obligation_repository),
    db: Session = Depends(get_db_session),
    user: CurrentUser = Depends(require_authenticated_user),
) -> ContactSummaryService:
    return ContactSummaryService(contacts, tr, ob, SharedExpenseRepository(db, user.id))


def get_profile_service(
    pr: ProfileRepository = Depends(get_profile_repository),
    accounts: AccountService = Depends(get_account_service),
) -> ProfileService:
    return ProfileService(pr, accounts)


def get_data_service(
    accounts: AccountService = Depends(get_account_service),
    ar: AccountRepository = Depends(get_account_repository),
    tr: TransactionRepository = Depends(get_transaction_repository),
    pr: ProfileRepository = Depends(get_profile_repository),
) -> DataService:
    return DataService(accounts, ar, tr, pr)


def get_erase_service(
    db: Session = Depends(get_db_session),
    user: CurrentUser = Depends(require_authenticated_user),
) -> EraseService:
    return EraseService(db, user.id)


def get_backup_service(
    accounts: AccountService = Depends(get_account_service),
    ar: AccountRepository = Depends(get_account_repository),
    tr: TransactionRepository = Depends(get_transaction_repository),
    pr: ProfileRepository = Depends(get_profile_repository),
) -> BackupService:
    return BackupService(accounts, ar, tr, pr)


def get_transaction_service(
    request: Request,
    tr: TransactionRepository = Depends(get_transaction_repository),
    ar: AccountRepository = Depends(get_account_repository),
    pr: ProfileRepository = Depends(get_profile_repository),
) -> TransactionService:
    origin = origin_of(request)
    return TransactionService(tr, ar, pr, origin=origin)


def get_report_service(
    accounts: AccountService = Depends(get_account_service),
    tr: TransactionRepository = Depends(get_transaction_repository),
) -> ReportService:
    return ReportService(accounts, tr)


def get_budget_service(
    db: Session = Depends(get_db_session),
    user: CurrentUser = Depends(require_authenticated_user),
) -> BudgetService:
    return BudgetService(EnvelopeRepository(db, user.id))


def get_envelope_service(
    accounts: AccountService = Depends(get_account_service),
    tr: TransactionRepository = Depends(get_transaction_repository),
    db: Session = Depends(get_db_session),
    user: CurrentUser = Depends(require_authenticated_user),
) -> EnvelopeService:
    return EnvelopeService(accounts, tr, EnvelopeRepository(db, user.id))


def get_coming_up_service(
    accounts: AccountService = Depends(get_account_service),
    transactions: TransactionService = Depends(get_transaction_service),
) -> ComingUpService:
    return ComingUpService(accounts, transactions)


def get_todo_service(
    accounts: AccountService = Depends(get_account_service),
) -> TodoService:
    return TodoService(accounts)


def get_api_token_service(
    db: Session = Depends(get_db_session),
    user: CurrentUser = Depends(require_authenticated_user),
) -> ApiTokenService:
    return ApiTokenService(ApiTokenRepository(db, user.id))


def get_oauth_grant_service(
    db: Session = Depends(get_db_session),
    user: CurrentUser = Depends(require_authenticated_user),
) -> OAuthGrantService:
    return OAuthGrantService(OAuthGrantRepository(db, user.id))


def get_entry_service(
    transactions: TransactionService = Depends(get_transaction_service),
    accounts: AccountService = Depends(get_account_service),
    categories: CategoryService = Depends(get_category_service),
    contacts: ContactService = Depends(get_contact_service),
    transfers: TransferService = Depends(get_transfer_service),
    expenses: ExpenseSharingService = Depends(get_expense_sharing_service),
    incomes: IncomeSharingService = Depends(get_income_sharing_service),
) -> EntryService:
    return EntryService(transactions, accounts, categories, contacts, transfers, expenses, incomes)


def get_categorise_service(categories: CategoryService = Depends(get_category_service)) -> CategoriseService:
    return CategoriseService(categories)


def get_sync_service(
    db: Session = Depends(get_db_session),
    user: CurrentUser = Depends(require_authenticated_user),
    accounts: AccountService = Depends(get_account_service),
    pr: ProfileRepository = Depends(get_profile_repository),
) -> SyncService:
    return SyncService(SyncRepository(db, user.id), accounts, pr)


def get_phone_service(
    db: Session = Depends(get_db_session),
    user: CurrentUser = Depends(require_authenticated_user),
    transactions: TransactionService = Depends(get_transaction_service),
    entries: EntryService = Depends(get_entry_service),
    categorise: CategoriseService = Depends(get_categorise_service),
    envelopes: EnvelopeService = Depends(get_envelope_service),
    accounts: AccountService = Depends(get_account_service),
    categories: CategoryService = Depends(get_category_service),
    contacts: ContactService = Depends(get_contact_service),
    profiles: ProfileService = Depends(get_profile_service),
) -> PhoneService:
    return PhoneService(
        SyncRepository(db, user.id),
        MergeRepository(db, user.id),
        EditRepository(db, user.id),
        transactions,
        entries,
        categorise,
        envelopes,
        accounts,
        categories,
        contacts,
        profiles,
    )


Accounts = Annotated[AccountService, Depends(get_account_service)]
Categories = Annotated[CategoryService, Depends(get_category_service)]
ContactSummaries = Annotated[ContactSummaryService, Depends(get_contact_summary_service)]
Contacts = Annotated[ContactService, Depends(get_contact_service)]
Obligations = Annotated[ObligationService, Depends(get_obligation_service)]
Settlements = Annotated[SettlementService, Depends(get_settlement_service)]
SharedExpenses = Annotated[ExpenseSharingService, Depends(get_expense_sharing_service)]
SharedIncomes = Annotated[IncomeSharingService, Depends(get_income_sharing_service)]
Transfers = Annotated[TransferService, Depends(get_transfer_service)]
Transactions = Annotated[TransactionService, Depends(get_transaction_service)]
Data = Annotated[DataService, Depends(get_data_service)]
Backup = Annotated[BackupService, Depends(get_backup_service)]
Erase = Annotated[EraseService, Depends(get_erase_service)]
Profiles = Annotated[ProfileService, Depends(get_profile_service)]
Reports = Annotated[ReportService, Depends(get_report_service)]
Budget = Annotated[BudgetService, Depends(get_budget_service)]
Envelopes = Annotated[EnvelopeService, Depends(get_envelope_service)]
ComingUp = Annotated[ComingUpService, Depends(get_coming_up_service)]
Todo = Annotated[TodoService, Depends(get_todo_service)]
ApiTokens = Annotated[ApiTokenService, Depends(get_api_token_service)]
OAuthGrants = Annotated[OAuthGrantService, Depends(get_oauth_grant_service)]
Entries = Annotated[EntryService, Depends(get_entry_service)]
Categorise = Annotated[CategoriseService, Depends(get_categorise_service)]
Sync = Annotated[SyncService, Depends(get_sync_service)]
Phone = Annotated[PhoneService, Depends(get_phone_service)]
