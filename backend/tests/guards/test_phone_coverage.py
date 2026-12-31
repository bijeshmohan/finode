"""What `scripts/phone_coverage.py` counts of the phone apps' lines, and what it leaves out."""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def coverage() -> ModuleType:
    spec = importlib.util.spec_from_file_location("phone_coverage", ROOT / "scripts" / "phone_coverage.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


KOTLIN = """\
@Serializable
data class Answer(
    val name: String = "",
)

fun one() = 1 // no test can run this: the phone's own part

fun two(): Int {
    // no test can run this: it asks for a face
    // (and says so on two lines)
    if (face()) {
        return 1

    } else {
        return 2
    }
    // no test can run this:
    return 3
}
"""


def test_what_nobody_wrote_or_nothing_can_run_is_not_counted(coverage: ModuleType, tmp_path: Path) -> None:
    source = tmp_path / "Two.kt"
    source.write_text(KOTLIN)
    never = dict.fromkeys(range(1, KOTLIN.count("\n") + 1), False)
    counted = coverage.written(source, never)
    # A mark without its reason counts for nothing: the last line stays.
    assert [n for n in counted if KOTLIN.splitlines()[n - 1].strip().startswith(("val", "fun", "if", "return"))] == [
        3,
        8,
        18,
    ]
    assert not counted.keys() & {2, 6, 9, 10, 11, 12, 14, 15, 16, 17}


def test_a_mark_at_the_end_of_a_file_marks_nothing(coverage: ModuleType) -> None:
    assert coverage.marked(["let a = 1", "// no test can run this: nothing is here"]) == set()


def test_the_parts_are_put_together_and_held_to_the_floor(
    coverage: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    parts = [tmp_path / "one.json", tmp_path / "two.json"]
    parts[0].write_text(json.dumps({"App.swift": {"1": True, "2": False, "3": False, "4": False}}))
    parts[1].write_text(json.dumps({"App.swift": {"1": False, "2": True, "3": False, "4": False}}))

    def asked(*more: str) -> int:
        monkeypatch.setattr(sys, "argv", ["phone_coverage.py", "saved", *map(str, parts), *more])
        return coverage.main()

    assert asked("--floor", "50") == 0
    assert "App.swift  3-4" in capsys.readouterr().out
    assert asked("--floor", "51") == 1
