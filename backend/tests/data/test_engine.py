"""The one database engine (requests and assistants use it) checks a pooled connection before
handing it out. Production's Postgres is across the network: when it drops connections (a restart, maintenance), a
stale one fails the next query. On 2026-12-10 07:02 UTC that failed a background job twice."""

from sqlalchemy import create_engine, text
from sqlalchemy.pool import QueuePool

from finode.config import Settings, settings
from finode.dependencies import engine


def test_the_engine_checks_a_pooled_connection_before_using_it():
    assert engine.pool._pre_ping is True  # SQLAlchemy keeps the setting only here


def test_a_dropped_connection_is_replaced_instead_of_failing_the_next_query(tmp_path):
    # The same setting on a file database: a connection the pool holds is closed behind its back, as a server restart
    # would, and the next checkout still answers.
    probe = create_engine(f"sqlite:///{tmp_path / 'probe.db'}", pool_pre_ping=engine.pool._pre_ping)
    with probe.connect() as conn:
        conn.execute(text("select 1"))
        raw = conn.connection.dbapi_connection
    assert raw is not None
    raw.close()  # the connection is back in the pool, now dead
    with probe.connect() as conn:
        assert conn.execute(text("select 1")).scalar() == 1
    probe.dispose()


def test_all_the_processes_together_stay_under_the_databases_limit():
    # Supabase's session pooler hands out 15 connections and refuses the next one. SQLAlchemy's own defaults let each
    # of the two processes open 15, so a busy phone app got errors (2026-12-23).
    for processes in (1, 2, 3, 4, 12, 20):
        server = Settings(_env_file=None, WEB_CONCURRENCY=processes, FINODE_DATABASE_CONNECTIONS=12)
        assert server.connections_per_process >= 1
        assert processes > 12 or server.connections_per_process * processes <= 12


def test_the_pool_never_grows_past_its_share():
    assert isinstance(engine.pool, QueuePool)
    assert engine.pool.size() == settings.connections_per_process
    assert engine.pool._max_overflow == 0  # SQLAlchemy keeps the setting only here
