"""The log tells what happened to each request and never what a person typed."""

import json
import logging
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from finode import dependencies
from finode.auth import flows
from finode.auth.identity import require_authenticated_user
from finode.auth.session import AuthUnavailableError
from finode.dependencies import get_db_session
from finode.main import app
from finode.observability.logs import AlreadyLogged, JsonFormatter, TextFormatter, configure
from tests.mcputil import make_token, mcp_client, running_app

SECRET = "Dr Rao 4512.75"


class Kept(logging.Handler):
    """Writes each line as it is logged, as the real handler does: the request it belongs to is known only then."""

    def __init__(self) -> None:
        super().__init__()
        self.setFormatter(JsonFormatter())
        self.written: list[dict] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.written.append(json.loads(self.format(record)))


kept = Kept()


def lines(_caplog: pytest.LogCaptureFixture, name: str = "finode.request") -> list[dict]:
    return [x for x in kept.written if x["logger"] == name]


@pytest.fixture(autouse=True)
def everything(caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.INFO)
    kept.written.clear()
    logging.getLogger().addHandler(kept)
    yield
    logging.getLogger().removeHandler(kept)


def test_a_request_is_one_line_with_the_id_the_answer_carries(client: TestClient, caplog):
    answer = client.get(f"/api/transactions/?q={SECRET}")
    (line,) = lines(caplog)
    assert line["trace_id"] == answer.headers["X-Trace-ID"]
    assert (line["http.request.method"], line["http.route"], line["http.response.status_code"]) == (
        "GET",
        "/api/transactions/",
        200,
    )
    assert line["duration_ms"] >= 0 and line["severity"] == "INFO"
    assert "Rao" not in json.dumps(line) and "client.address" not in line


def test_two_requests_have_two_ids(client: TestClient):
    ids = {client.get("/api/auth/options").headers["X-Trace-ID"] for _ in range(2)}
    assert len(ids) == 2


def test_an_id_in_the_address_is_logged_as_the_routes_pattern(client: TestClient, caplog):
    client.get("/api/accounts/00000000-0000-4000-8000-00000000abcd")
    (line,) = lines(caplog)
    assert line["http.route"] == "/api/accounts/{account_id}" and "abcd" not in json.dumps(
        line | {"trace_id": "", "span_id": ""}
    )


def test_an_address_no_route_answers_is_not_written_down(client: TestClient, caplog):
    client.get("/api/rao-4512")
    (line,) = lines(caplog)
    assert "http.route" not in line and line["http.response.status_code"] == 404


def test_where_a_refused_request_came_from_is_logged(client: TestClient, caplog):
    del app.dependency_overrides[require_authenticated_user]
    client.get("/api/accounts/")
    (line,) = lines(caplog)
    assert line["http.response.status_code"] == 401 and line["client.address"] == "testclient"


def test_an_error_is_logged_once_without_its_message(client: TestClient, caplog, monkeypatch):
    def broken():
        raise RuntimeError(SECRET)

    app.dependency_overrides[require_authenticated_user] = broken
    quiet = TestClient(app, raise_server_exceptions=False)
    answer = quiet.get("/api/accounts/")
    assert answer.status_code == 500 and answer.text == "Internal Server Error"
    (line,) = lines(caplog)
    assert line["trace_id"] == answer.headers["X-Trace-ID"]
    assert (
        line["severity"] == "ERROR"
        and line["error.type"] == "RuntimeError"
        and line["http.response.status_code"] == 500
    )
    assert "in broken" in line["exception.stacktrace"] and "Rao" not in line["exception.stacktrace"].replace(
        "SECRET", ""
    )
    # The server's own report of the same error is dropped.
    error = next(r for r in caplog.records if r.name == "finode.request").exc_info
    assert not AlreadyLogged().filter(logging.LogRecord("uvicorn.error", 40, "", 0, "Exception in ASGI", None, error))


def test_the_causes_of_an_error_are_logged_without_their_messages():
    try:
        try:
            raise KeyError(SECRET)
        except KeyError as e:
            raise ExceptionGroup(SECRET, [ValueError(SECRET)]) from e
    except ExceptionGroup:
        record = logging.LogRecord("finode", 40, "", 0, "it failed", None, __import__("sys").exc_info())
    line = json.loads(JsonFormatter().format(record))
    assert all(kind in line["exception.stacktrace"] for kind in ("KeyError", "ExceptionGroup", "ValueError"))
    assert "Rao" not in json.dumps(line)
    assert "Rao" in TextFormatter().format(record), "a developer's own log has everything"


def test_a_database_error_does_not_name_the_values_it_was_saving():
    source = __import__("inspect").getsource(dependencies)
    assert "hide_parameters=not settings.database_echo" in source


def test_a_database_error_is_told_by_its_code_and_constraint():
    from psycopg import errors
    from sqlalchemy.exc import IntegrityError

    error = IntegrityError("insert", {"payee": SECRET}, errors.UniqueViolation(SECRET))
    line = json.loads(
        JsonFormatter().format(logging.LogRecord("finode", 40, "", 0, "it failed", None, (type(error), error, None)))
    )
    assert line["db.response.status_code"] == "23505" and "Rao" not in json.dumps(line)


def test_a_failing_sign_in_service_is_logged(client: TestClient, caplog, monkeypatch):
    def away(*_):
        raise AuthUnavailableError("sign-in service is unreachable")

    monkeypatch.setattr(flows, "sign_in", away)
    client.post("/api/auth/token", json={"email": "asha@example.com", "password": "a-password"})
    (line,) = lines(caplog, "finode.auth.flows")
    assert (
        line["message"] == "the sign-in service failed: sign-in service is unreachable" and line["severity"] == "ERROR"
    )
    (request,) = lines(caplog)
    assert request["http.response.status_code"] == 503 and request["trace_id"] == line["trace_id"]
    assert "asha" not in caplog.text


@pytest.mark.anyio
async def test_an_assistants_call_names_its_tool_and_a_broken_tool_is_logged(session, caplog, monkeypatch):
    from finode.mcp_server import tools

    user = UUID("00000000-0000-4000-8000-000000000001")
    secret = make_token(session, user)

    def broken():
        raise RuntimeError(SECRET)

    async with running_app(session), mcp_client(secret) as client:
        await client.call_tool("list_tags", {})
        assert any(x.get("gen_ai.tool.name") == "list_tags" and x["user.id"] == str(user) for x in lines(caplog))
        monkeypatch.setattr(tools, "services", broken)
        result = await client.call_tool("list_tags", {})
    assert result.is_error
    (line,) = lines(caplog, "finode.mcp_server.tools")
    assert line["error.type"] == "RuntimeError" and "Rao" not in line["exception.stacktrace"].replace("SECRET", "")
    assert any(x.get("outcome") == "failed" for x in lines(caplog))


def test_health_is_answered_without_a_sign_in_or_a_line_in_the_log(client: TestClient, caplog):
    app.dependency_overrides.pop(require_authenticated_user)
    for path in ("/api/health", "/api/health/ready"):
        assert client.get(path).json() == {"status": "ok"}
    assert not lines(caplog)


def test_ready_says_when_the_database_is_away(client: TestClient, caplog, tmp_path):
    from sqlmodel import Session

    gone = create_engine(f"sqlite:///{tmp_path / 'no-such-folder' / 'x.db'}")
    app.dependency_overrides[get_db_session] = lambda: Session(gone)
    with pytest.raises(SQLAlchemyError), gone.connect() as c:
        c.execute(text("select 1"))
    assert client.get("/api/health/ready").status_code == 503
    assert client.get("/api/health").status_code == 200
    (line,) = lines(caplog)
    assert line["severity"] == "ERROR" and line["message"] == "request"


def test_every_logger_goes_out_in_one_form(capsys):
    root = logging.getLogger()
    before = root.handlers, root.level
    try:
        configure("json", "info")
        logging.getLogger("uvicorn.error").info("Started")
        logging.getLogger("uvicorn.access").info("GET /api/transactions?q=%s", SECRET)
        logging.getLogger("httpx").info("HTTP Request: POST %s", SECRET)
        out = capsys.readouterr().out.splitlines()
        assert [json.loads(x)["message"] for x in out] == ["Started"]
        assert not logging.getLogger("uvicorn.access").hasHandlers()
    finally:
        root.handlers = before[0]
        root.setLevel(before[1])
