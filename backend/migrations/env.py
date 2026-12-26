from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection, engine_from_config, inspect, pool
from sqlmodel import SQLModel

from finode.config import settings
from finode.models import account, api_token, auth, book, category, oauth_grant, profile, transaction  # noqa: F401  register tables
from finode.models.sync_triggers import SYNCED, install

config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url)

if config.config_file_name is not None:
    # keep the loggers the app has already made: in one process (the tests, a script) a migration must not silence them
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = SQLModel.metadata


def include_name(name, type_, parent_names):
    if type_ == "schema" and name == "auth":
        return False
    return not (type_ == "table" and parent_names.get("schema_name") == "auth")


def include_object(object_, name, type_, reflected, compare_to):
    return not (type_ == "table" and object_.schema == "auth")


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        include_name=include_name,
        include_object=include_object,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        hide_parameters=not settings.database_echo,  # a failed migration must not print what people saved
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_name=include_name,
            include_object=include_object,
        )

        with context.begin_transaction():
            context.run_migrations()
        if connection.dialect.name == "sqlite":
            _bring_back_triggers(connection)


def _bring_back_triggers(connection: Connection) -> None:
    """SQLite changes a table by rebuilding it, which drops its triggers without a word: put the sync ones back."""
    tables = set(inspect(connection).get_table_names())
    if {"sync_states", "sync_changes", *SYNCED} <= tables:
        install(connection)
        connection.commit()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
