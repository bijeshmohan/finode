"""Tags are labels on an entry, kept in their own tables (`tags`, `transaction_tags`) apart from its note.

A tag is 1 to 30 lower-case letters, digits and hyphens: it starts with a letter, does not end with a hyphen and never
has two hyphens together (the owner's rules, 2026-12-14). A space typed in one becomes a hyphen. Tags from before that rule (an `_`, a digit
first) are brought into it by `older_name`, for old files, and by the migration that renamed them. A `#word` in a note is only text: `tags_in` and `split_note` stay to read the
tags out of the notes of an older backup, and to tell an assistant that the # it wrote in a note is not a tag.
"""

import re

MAX_TAG = 30

_TAG = re.compile(rf"(?<!\S)#([A-Za-z0-9](?:[A-Za-z0-9_-]{{0,{MAX_TAG - 2}}}[A-Za-z0-9])?)(?![A-Za-z0-9])")


def tags_in(note: str | None) -> list[str]:
    """The tags in a note, lower-case, each once, in the order they first appear."""
    found: list[str] = []
    for match in _TAG.finditer(note or ""):
        tag = match.group(1).lower()
        if any(c.isalpha() for c in tag) and tag not in found:
            found.append(tag)
    return found


def clean_tag(value: str) -> str:
    """A tag as typed by someone searching ("#Goa-Trip", " goa-trip "): the bare lower-case name."""
    return value.strip().lstrip("#").strip().lower()


# What a tag is once it is its own thing (not read out of a note).
MAX_TAGS_PER_ENTRY = 10
_NAME = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")


def clean_name(value: str) -> str:
    """A tag as a person or an assistant gives it, made into its one form: no #, lower case, a space made a hyphen.
    Raises ValueError for something that cannot be a tag (too long, a digit or a hyphen first, a hyphen last, two
    hyphens together, anything but letters, digits and hyphens)."""
    name = re.sub(r"\s+", "-", clean_tag(value))
    if len(name) > MAX_TAG or not _NAME.fullmatch(name):
        raise ValueError(
            f"'{value.strip()}' cannot be a tag: a tag starts with a letter, has only letters, digits and single hyphens, "
            f"does not end with a hyphen and is up to {MAX_TAG} long!"
        )
    return name


def older_name(value: str) -> str | None:
    """A tag written before the rules of 2026-12-14 (an old backup, an import) in today's form: `_` and spaces become
    hyphens, anything else that is not a letter, digit or hyphen goes, and so does whatever comes before the first
    letter. None when no letter is left."""
    name = re.sub(r"[\s_]+", "-", clean_tag(value))
    name = re.sub(r"-+", "-", re.sub(r"[^a-z0-9-]", "", name))
    name = re.sub(r"^[^a-z]+", "", name)[:MAX_TAG].rstrip("-")
    return name or None


# A name as the rules before 2026-12-14 allowed it: letters, digits, `-` and `_`, a letter or digit at each end.
_OLD_NAME = re.compile(rf"[a-z0-9](?:[a-z0-9_-]{{0,{MAX_TAG - 2}}}[a-z0-9])?")


def _older(value: str) -> str | None:
    """A tag from a file written before the rules of 2026-12-14: good under today's rules as it is, or good under the
    old ones and brought into today's (`older_name`); anything else is refused as `clean_name` refuses it."""
    try:
        return clean_name(value)
    except ValueError:
        old = clean_tag(value)
        if _OLD_NAME.fullmatch(old) and any(c.isalpha() for c in old):
            return older_name(old)
        raise


def clean_names(values: list[str] | None, older: bool = False) -> list[str]:
    """A list of tags made into their one form, each once, in the order given; at most MAX_TAGS_PER_ENTRY. `older`
    (files written before today's rules) brings a name the old rules allowed into today's instead of refusing it."""
    names: list[str] = []
    for value in values or []:
        name = _older(value) if older else clean_name(value)
        if name and name not in names:
            names.append(name)
    if len(names) > MAX_TAGS_PER_ENTRY:
        raise ValueError(f"an entry can have at most {MAX_TAGS_PER_ENTRY} tags!")
    return names


# A tag right after one of these words is part of the sentence ("paid through #UPI").
_CONNECTORS = frozenset(
    [
        "a",
        "an",
        "and",
        "as",
        "at",
        "by",
        "for",
        "from",
        "in",
        "into",
        "of",
        "on",
        "or",
        "per",
        "the",
        "through",
        "to",
        "using",
        "via",
        "with",
    ]
)


def split_note(note: str | None) -> tuple[str | None, list[str]]:
    """An old note split into (its words, its #tags), for files written when tags lived in the note (backups before
    version 3). A tag that is part of the sentence ("paid through #UPI") keeps its word in the words, without the #.
    A note with more tags than an entry may have is left exactly as it is."""
    names = tags_in(note)
    if not names or len(names) > MAX_TAGS_PER_ENTRY:
        return note, []
    kept = note or ""
    for match in reversed([m for m in _TAG.finditer(kept) if any(c.isalpha() for c in m.group(1))]):
        before = kept[: match.start()].split()
        word = match.group(1) if before and before[-1].lower() in _CONNECTORS else ""
        kept = kept[: match.start()] + word + kept[match.end() :]
    return " ".join(kept.split()) or None, names
