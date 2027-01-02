"""Every page a phone can open on a set of books, as the paths of the API it reads them from today."""

from collections.abc import Iterator
from typing import Any
from urllib.parse import urlencode


def path(base: str, **asked: Any) -> str:
    return f"/api/{base}" + (f"?{urlencode(asked)}" if asked else "")


def pages(client, today: str) -> Iterator[tuple[str, Any]]:
    """Each page's path and its answer."""

    def read(base: str, **asked: Any) -> tuple[str, Any]:
        where = path(base, **asked)
        response = client.get(where)
        assert response.status_code == 200, f"{where}: {response.text}"
        return where, response.json()

    everything = client.get("/api/transactions/").json()
    months = sorted({t["date"][:7] for t in everything if t["date"] <= today} | {today[:7]})
    for simple in ("accounts", "envelopes", "to-sort", "coming-up", "todo", "home"):
        yield read(f"views/{simple}")
    yield read("views/transaction-filters")
    yield read("tags/")
    yield read("transactions/payee-suggestions")

    for month in months:
        yield from _list(read, month=month)
        for kind in ("expense", "income", "transfer"):
            yield read("views/transactions", month=month, kind=kind)
    # A month before anything was recorded: it says where there is something.
    yield read("views/transactions", month=_month_before(months[0]))
    accounts = _in_order(client.get("/api/accounts/").json())
    for a in accounts:
        yield from _account(read, a["id"], months)
        if a["type"]:
            yield read("views/transactions", month=months[-1], account=a["id"])
    for kind in ("expense", "income"):
        yield read("views/categories", tab=kind)
    for c in _in_order(client.get("/api/categories/", params={"include_closed": True}).json()):
        for month in months[-2:]:
            yield read(f"views/categories/{c['id']}", month=month)
        yield read("views/transactions", month=months[-1], category=c["id"])
    for tag in client.get("/api/tags/").json():
        yield read("views/transactions", month=months[-1], tag=tag["tag"])
    for payee in sorted({t["payee"] for t in everything if t["payee"]}):
        yield read("views/transactions", month=months[-1], merchant=payee)
        yield read("views/transactions", month=months[-1], q=payee[:3].lower())
    for e in _in_order(client.get("/api/sync").json()["rows"]["envelopes"]):
        if e["system_key"] in (None, "credit"):
            yield read(f"views/envelope/{e['id']}")
            for month in months[-3:]:
                yield read(f"views/envelope/{e['id']}", month=month)
    yield from _contacts(read)
    for t in _in_order(everything)[:40]:
        yield read(f"views/transactions/{t['id']}")
        yield read(f"transactions/{t['id']}/categories")
        yield read(f"envelopes/entries/{t['id']}")
    yield from _forms(client, read, everything, accounts)


def _forms(client, read, everything: list[dict], accounts: list[dict]) -> Iterator[tuple[str, Any]]:
    """Where the Add screen starts: blank, from every place that opens it, and every kind of entry to edit."""
    yield read("views/entry-form")
    for kind in ("expense", "income"):
        yield read("categories/", kind=kind)
    everyone = _in_order(read("contacts/", include_archived=True)[1])
    entries = _in_order(everything)
    entries = entries if len(entries) <= 30 else entries[:6]
    for t in entries:
        yield read("views/entry-form", transaction_id=t["id"])
    for t in entries[:4]:
        yield read("views/entry-form", repeat=t["id"])
        yield read("views/entry-form", related=t["id"])
    for a in accounts:
        if (a["type"] or "").startswith("liabilities."):
            yield read("views/entry-form", pay=a["id"], amount="1,250.50")
    yield from _pages_with_a_plus(client, read, accounts)
    for c in everyone[:3]:
        for move in ("lend", "borrow", "settle"):
            yield read("views/entry-form", move=move, **{"with": c["id"]})
            yield read("views/entry-form", move=move, outside=1, **{"with": c["id"]})
        yield read("views/entry-form", mode="split", **{"with": c["id"]})
    yield read("views/account-form")
    for a in accounts:
        if a["type"] and not a["contact_account"]:
            yield read("views/account-form", account_id=a["id"])
    for c in _in_order(client.get("/api/categories/", params={"include_closed": True}).json()):
        if c["system_key"] is None:
            yield read("views/category-form", category_id=c["id"])
    for root in ("expense", "income"):
        yield read("views/category-form", root=root)
    for e in _in_order(client.get("/api/sync").json()["rows"]["envelopes"]):
        if e["system_key"] is None:
            yield read(f"envelopes/{e['id']}")
    for payee in ("", *sorted({t["payee"] for t in everything if t["payee"] and t["tags"]})[:6]):
        yield read("tags/suggestions", payee=payee)
    for typed in ("a", "S", "@", "@a", "zz"):
        yield read("transactions/payee-suggestions", payee=typed)


def _pages_with_a_plus(client, read, accounts: list[dict]) -> Iterator[tuple[str, Any]]:
    """The + on an account's, a category's, an envelope's and a tag's page (a closed one's and finode's own too)."""
    own = [a for a in accounts if a["type"] and not a["contact_account"]]
    for a in [*own[:2], *(a for a in own if a["closed_on"])][:3]:
        yield read("views/entry-form", account=a["id"])
    categories = _in_order(client.get("/api/categories/", params={"include_closed": True}).json())
    for kind in ("expense", "income"):
        mine = [c for c in categories if c["kind"] == kind and c["system_key"] is None]
        for c in [*(c for c in mine if c["closed_on"]), *mine][:2]:
            yield read("views/entry-form", category=c["id"])
    envelopes = _in_order(client.get("/api/sync").json()["rows"]["envelopes"])
    for e in [*envelopes[:1], *(e for e in envelopes if e["closed_on"] or e["system_key"] == "credit")]:
        yield read("views/entry-form", envelope=e["id"])
    for tag in client.get("/api/tags/").json()[:1]:
        yield read("views/entry-form", tag=tag["tag"])


def _month_before(month: str) -> str:
    year, number = map(int, month.split("-"))
    return f"{year - 1}-12" if number == 1 else f"{year}-{number - 1:02d}"


def _in_order(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda row: row["id"])


def _list(read, **asked: Any) -> Iterator[tuple[str, Any]]:
    """A month's entries, a page after another as the screen asks for them."""
    offset = 0
    while True:
        where, answer = read("views/transactions", **asked, offset=offset, limit=20)
        yield where, answer
        offset += len(answer["rows"])
        if not answer["rows"] or offset >= answer["total"]:
            return


def _account(read, account_id: str, months: list[str]) -> Iterator[tuple[str, Any]]:
    base = f"views/accounts/{account_id}"
    where, answer = read(base)
    yield where, answer
    yield from _more(read, base, answer)
    if answer["cycle"]:
        for cycle in answer["cycle"]["cycles"]:
            yield from _pages(read, base, cycle=cycle["end"])
    elif answer["month"]:
        for month in months:
            yield from _pages(read, base, month=month)


def _pages(read, base: str, **asked: Any) -> Iterator[tuple[str, Any]]:
    where, answer = read(base, **asked)
    yield where, answer
    yield from _more(read, base, answer, **asked)


def _more(read, base: str, answer: Any, **asked: Any) -> Iterator[tuple[str, Any]]:
    """The rest of a page's entries, a chunk after another as the screen asks for them."""
    while answer["has_more"]:
        where, answer = read(base, **asked, offset=answer["next_offset"])
        yield where, answer


def _contacts(read) -> Iterator[tuple[str, Any]]:
    for show in ("all", "owed", "owe", "archived"):
        yield read("views/contacts", show=show)
    for contact in _in_order(read("contacts/", include_archived=True)[1]):
        where, answer = read(f"views/contacts/{contact['id']}")
        yield where, answer
        for done in answer["activity"]:
            yield read(f"views/contacts/{contact['id']}/entries/{done['transaction_id']}")
            if done["title"] == "Opening balance":
                yield read("views/opening-form", contact_id=contact["id"], transaction_id=done["transaction_id"])
        yield read("views/opening-form", contact_id=contact["id"])
        for outside in (False, True):
            yield read(f"views/contacts/{contact['id']}/forgive", outside=str(outside).lower())
