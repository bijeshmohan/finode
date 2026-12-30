"""The one connection pool to the database, and a request's session on it."""

from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from sqlmodel import Session, create_engine

from .config import settings
from .observability import telemetry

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
