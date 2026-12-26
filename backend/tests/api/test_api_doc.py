"""docs/developer/api.md lists every JSON API route (so the document cannot drift from the code)."""

from tests.paths import REPO
from tests.routes import every_route

DOC = (REPO / "docs" / "developer" / "api.md").read_text()


def test_every_api_route_is_in_the_api_document():
    rows = [
        f"| `{method}` | `{path.removeprefix('/api')}` |"
        for method, path in every_route()
        if path.startswith("/api/") and method != "HEAD"
    ]
    missing = [row for row in rows if row not in DOC]
    assert not missing, "add these to docs/developer/api.md:\n" + "\n".join(sorted(missing))
