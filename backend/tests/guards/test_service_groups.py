"""The groups of services (finode/services/<group>/) build on each other one way only, so a change in one is felt only
by the groups above it. A group that needs another is given it here on purpose, never by accident."""

import ast
from graphlib import TopologicalSorter
from pathlib import Path

from tests.paths import BACKEND

SERVICES = BACKEND / "finode" / "services"

# Each group and the groups it may use.
USES: dict[str, set[str]] = {
    "ledger": set(),
    "budget": {"ledger"},
    "contacts": {"ledger"},
    "pages": {"ledger", "budget", "contacts"},
    "entries": {"ledger", "contacts", "pages"},
    "data": {"ledger", "contacts"},
    "sync": {"ledger", "budget", "contacts", "entries"},
    "access": set(),
}


def _used(file: Path) -> set[str]:
    """The other groups a module takes something from, wherever in it the import stands."""
    package = ("finode", "services", file.parent.name)
    found: set[str] = set()
    for node in ast.walk(ast.parse(file.read_text())):
        if isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else ()
            module = (*base, *(node.module.split(".") if node.module else ()))
            names = [(*module, alias.name) for alias in node.names]
        elif isinstance(node, ast.Import):
            names = [tuple(alias.name.split(".")) for alias in node.names]
        else:
            continue
        for name in names:
            if name[:2] == ("finode", "services"):
                # `from ..  import X` takes it from the package's own front, which draws on several groups.
                found.add(name[2] if len(name) > 2 else "services")
    return found - {file.parent.name}


def test_every_service_is_in_a_group():
    assert {p.name for p in SERVICES.glob("*.py")} == {"__init__.py"}
    assert {p.name for p in SERVICES.iterdir() if p.is_dir() and p.name != "__pycache__"} == set(USES)


def test_a_group_uses_only_the_groups_below_it():
    used = {group: set().union(*(_used(f) for f in (SERVICES / group).glob("*.py"))) for group in USES}
    assert used == USES


def test_no_group_is_built_on_itself():
    assert list(TopologicalSorter(USES).static_order())
