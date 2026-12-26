"""Every route the API answers. FastAPI keeps the routers it includes as a tree (since 0.137), so `app.routes` alone
shows only the few added straight to the app, and a guard that walked it would check nothing."""

from fastapi.routing import iter_route_contexts

from finode.main import app


def every_route() -> set[tuple[str, str]]:
    """(method, path) of each, as in ("GET", "/api/accounts/{account_id}")."""
    found = {(method, r.path) for r in iter_route_contexts(app.routes) if r.path for method in r.methods or ()}
    if len(found) < 100:
        raise RuntimeError(f"only {len(found)} routes were found: the guards built on this would check nothing")
    return found
