"""Renders accounts and transactions as a journal that ledger and hledger can read."""

import re
from datetime import date

from .model import AccountDecl, LedgerTransaction
from .parse import _plain


def _one_line(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def write(accounts: list[AccountDecl], transactions: list[LedgerTransaction], generated: date) -> str:
    """Render a journal that ledger and hledger read as-is; amounts are debit positive, written without a commodity
    and with every decimal the currency has (two at least)."""
    out = [f"; finode export, {generated.isoformat()}", ""]
    for decl in accounts:
        label = f"kind: {decl.kind}" if decl.kind else f"icon: {decl.icon}" if decl.icon else ""
        out.append(f"account {decl.name}" + (f"  ; {label}" if label else ""))
        if decl.note:
            out.append(f"    note {_one_line(decl.note)}")
    if accounts:
        out.append("")
    for transaction in transactions:
        # A ';' after whitespace would start a comment when the file is read back.
        payee = re.sub(r"\s;", " ,", _one_line(transaction.payee))
        out.append(f"{transaction.date.isoformat()} {payee}".rstrip())
        for note in transaction.notes:
            if _one_line(note):
                out.append(f"    ; {_one_line(note)}")
        width = max(len(p.account) for p in transaction.postings)
        for posting in transaction.postings:
            notes = []
            if posting.category:
                notes.append(f"category: {_one_line(posting.category).replace(';', ',')}")
            if posting.posted:
                notes.append(f"posted: {posting.posted.isoformat()}")
            label = f"  ; {', '.join(notes)}" if notes else ""
            out.append(f"    {posting.account:<{width}}  {_plain(posting.amount):>12}{label}")
        out.append("")
    return "\n".join(out)
