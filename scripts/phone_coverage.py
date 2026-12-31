"""What the phone apps' unit tests run, file by file: the lines never run are printed, and a floor holds the total.

    python3 scripts/phone_coverage.py android REPORT.xml [--floor 90]
    python3 scripts/phone_coverage.py ios RESULT.xcresult [--floor 90 | --save PART.json]
    python3 scripts/phone_coverage.py saved PART.json… [--floor 90]

Android's report is JaCoCo's XML (`./gradlew createDebugUnitTestCoverageReport`); the iPhone's is the result bundle of
`xcodebuild test -enableCodeCoverage YES` and needs a Mac (`xcrun xccov`). Only lines are counted: a branch in Compose or
SwiftUI code is mostly the compiler's own. So is a line that holds only a comment, brackets, `else` or an annotation, and one that only
opens a `data class` (what Kotlin wrote for the values one may leave out). `--save` keeps what one part of the tests ran, for
`saved` to put the parts together (a line is run when any part ran it).

What no test can run (another process, the system's own dialog) is left out with the reason beside it:

    // no test can run this: the reason

behind a line for that line, or on a line of its own for the one under it, with all that is indented below that.
"""

import argparse
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

Lines = dict[int, bool]  # a line that can run, and whether it did


NOTHING_SAID = re.compile(r"\s*//.*|\s*(@\w+)?[\s(){}\[\],]*(else)?[\s{]*|\s*((private|internal) )?data class \w+\(\s*")
MARK = re.compile(r"//\s*no test can run this:\s*\S")


def marked(text: list[str]) -> set[int]:
    """The lines said to be out of any test's reach, counted from 1."""
    found: set[int] = set()
    for at, line in enumerate(text):
        mark = MARK.search(line)
        if not mark:
            continue
        if line[: mark.start()].strip():
            found.add(at + 1)
            continue
        # The mark stands over its line: that one, what is indented under it, and what closes it.
        first = at + 1
        while first < len(text) and text[first].lstrip().startswith("//"):
            first += 1
        if first == len(text):
            continue
        depth = len(text[first]) - len(text[first].lstrip())
        last = first
        for n in range(first + 1, len(text)):
            inside = len(text[n]) - len(text[n].lstrip()) > depth
            if not text[n].strip() or inside:
                last = n if inside else last
                continue
            if re.match(r"\s*[)}\]]", text[n]):
                last = n
                if text[n].rstrip().endswith("{"):  # } else {
                    continue
            break
        found.update(range(first + 1, last + 2))
    return found


def written(source: Path, lines: Lines) -> Lines:
    """The lines somebody wrote something on that a test can run."""
    text = source.read_text().splitlines()
    out = marked(text)
    return {n: ran for n, ran in lines.items() if n not in out and (ran or not NOTHING_SAID.fullmatch(text[n - 1]))}


def android(report: Path) -> dict[str, Lines]:
    files: dict[str, Lines] = {}
    for package in ET.parse(report).getroot().iter("package"):
        for source in package.iter("sourcefile"):
            lines = {int(line.attrib["nr"]): int(line.attrib["ci"]) > 0 for line in source.iter("line")}
            if lines:
                name = f"{package.attrib['name'].removeprefix('app/finode')}/{source.attrib['name']}".strip("/")
                files[name] = written(ROOT / "android/app/src/main/java/app/finode" / name, lines)
    return files


def ios(result: Path) -> dict[str, Lines]:
    def xccov(*arguments: str) -> str:
        command = ["xcrun", "xccov", "view", *arguments, str(result)]
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout

    files: dict[str, Lines] = {}
    for path in xccov("--archive", "--file-list").splitlines():
        name = path.partition("/ios/")[2]
        if not name.startswith(("Finode/", "Shared/", "FinodeWidgets/")):
            continue
        counted = re.findall(r"^\s*(\d+):\s*(\d+)", xccov("--archive", "--file", path), re.MULTILINE)
        files[name] = written(ROOT / "ios" / name, {int(line): int(times) > 0 for line, times in counted})
    return files


def saved(parts: list[Path]) -> dict[str, Lines]:
    files: dict[str, Lines] = {}
    for part in parts:
        for name, lines in json.loads(part.read_text()).items():
            whole = files.setdefault(name, {})
            for line, was_run in lines.items():
                whole[int(line)] = was_run or whole.get(int(line), False)
    return files


def ranges(numbers: list[int]) -> str:
    """12, 13, 14, 20 as "12-14 20"."""
    spans: list[list[int]] = []
    for number in numbers:
        if spans and number == spans[-1][1] + 1:
            spans[-1][1] = number
        else:
            spans.append([number, number])
    return " ".join(str(first) if first == last else f"{first}-{last}" for first, last in spans)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("app", choices=["android", "ios", "saved"])
    parser.add_argument("report", type=Path, nargs="+")
    parser.add_argument("--save", type=Path, help="keep what ran in this file instead of judging it")
    parser.add_argument("--floor", type=float, default=0, help="fail under this share of lines, in percent")
    asked = parser.parse_args()

    if asked.app == "saved":
        files = saved(asked.report)
    else:
        files = (android if asked.app == "android" else ios)(asked.report[0])
    if not files:
        print(f"no source files in {', '.join(map(str, asked.report))}")
        return 1
    if asked.save:
        asked.save.write_text(json.dumps(files))
        return 0
    ran = every = 0
    for name, lines in sorted(files.items()):
        missed = sorted(line for line, was_run in lines.items() if not was_run)
        ran += len(lines) - len(missed)
        every += len(lines)
        if missed:
            print(
                f"{100 * (len(lines) - len(missed)) / len(lines):6.1f}%  {len(missed):4} missed  {name}  {ranges(missed)}"
            )
    share = 100 * ran / every
    print(json.dumps({"app": asked.app, "lines": every, "run": ran, "percent": round(share, 2), "floor": asked.floor}))
    if share < asked.floor:
        print(f"{share:.2f}% of the lines are run by a test, under the floor of {asked.floor}%")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
