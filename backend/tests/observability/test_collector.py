"""What `observability/collector.yaml` lets out of the server. Read as text: running it takes Docker."""

import re

import yaml

from tests.paths import REPO

COLLECTOR = yaml.safe_load((REPO / "observability" / "collector.yaml").read_text())


def test_who_asked_and_what_was_asked_for_stay_on_the_server():
    statements = COLLECTOR["processors"]["transform/logs"]["log_statements"][0]["statements"]
    assert statements[-1].startswith("keep_keys(log.attributes, "), "the last word on what leaves"
    kept = set(re.findall(r'"([^"]+)"', statements[-1]))
    assert {"http.route", "code.function.name", "refused.field", "client.version"} <= kept
    assert not kept & {"user.id", "client.address", "url.path", "message", "file"}


def test_a_line_that_is_not_json_never_leaves():
    logs = COLLECTOR["service"]["pipelines"]["logs"]["processors"]
    assert logs.index("filter/json") < logs.index("transform/logs")
