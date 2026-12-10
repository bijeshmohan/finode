"""The one database engine (requests, assistants and the recurring runner all use it) checks a pooled connection before
handing it out. Production's Postgres is across the network: when it drops connections (a restart, maintenance), a
stale one fails the next query. On 2026-12-10 07:02 UTC that failed a recurring run twice."""

from sqlalchemy import create_engine, text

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
