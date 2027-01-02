// What each kind of entry offers on each side and what the sides are called: an expense is paid from an
// account and spent on a category, income is earned from a category and paid into an account, a transfer moves between
// accounts and contacts, and "other" (the … menu's "Offer every account") offers everything.
import type { PickGroup, UsualAccounts } from "./queries";

export type Kind = "expense" | "income" | "transfer" | "other";
export type Side = "credit" | "debit";

// The pickers' headings for the person's accounts: one per type (services/pages/pickers.py), in the person's order. Cash and
// Credit are the budget's; Reserve and Loan are outside it. An expense can be paid from one (interest added to a loan)
// and income paid into one (interest earned on a fund): it may take a category like any other (2026-12-19).
export const ACCOUNT_GROUPS = ["Cash", "Credit"];
const OUTSIDE_GROUPS = ["Reserve", "Loan"];
const ACCOUNTS = ACCOUNT_GROUPS;
const CATEGORIES = ["Expenses", "Income"];

export const KINDS: Record<Kind, Record<Side, { roots: string[] | null; title: string }>> = {
  expense: {
    credit: { roots: [...ACCOUNTS, ...OUTSIDE_GROUPS], title: "From" },
    debit: { roots: ["Expenses"], title: "Category" },
  },
  income: {
    credit: { roots: ["Income"], title: "Category" },
    debit: { roots: [...ACCOUNTS, ...OUTSIDE_GROUPS], title: "Into" },
  },
  transfer: {
    credit: { roots: [...ACCOUNTS, ...OUTSIDE_GROUPS, "Contacts"], title: "From" },
    debit: { roots: [...ACCOUNTS, ...OUTSIDE_GROUPS, "Contacts"], title: "To" },
  },
  other: { credit: { roots: null, title: "From" }, debit: { roots: null, title: "To" } },
};

export function offered(kind: Kind, side: Side, groups: PickGroup[]): PickGroup[] {
  const roots = KINDS[kind][side].roots;
  return roots === null ? groups : groups.filter((g) => roots.includes(g.title));
}

export function keepsChoice(kind: Kind, side: Side, choice: string | null, groups: PickGroup[]): boolean {
  return choice === null || offered(kind, side, groups).some((g) => g.options.some((o) => o.id === choice));
}

export function isCategorySide(kind: Kind, side: Side): boolean {
  return (KINDS[kind][side].roots ?? []).some((root) => CATEGORIES.includes(root));
}

const USUAL_SHOWN = 3;

/** The accounts a side offers in one tap: the ones usually picked there, without what the entry already has. */
export function usualOn(
  kind: Kind,
  side: Side,
  usual: UsualAccounts,
  used: (string | null)[],
  groups: PickGroup[],
): PickGroup["options"] {
  const ids: Partial<Record<string, string[]>> = {
    "expense credit": usual.expense,
    "income debit": usual.income,
    "transfer credit": usual.transfer_from,
    "transfer debit": usual.transfer_to,
  };
  return (ids[`${kind} ${side}`] ?? [])
    .filter((id) => !used.includes(id))
    .flatMap((id) => chosen(id, groups) ?? [])
    .slice(0, USUAL_SHOWN);
}

/** The order the sides show in: the category side comes after the account. */
export function screenOrder(kind: Kind): Side[] {
  return isCategorySide(kind, "credit") ? ["debit", "credit"] : ["credit", "debit"];
}

/** A category is never swapped with an account: only a transfer or "other" can swap its sides. */
export function canSwap(kind: Kind): boolean {
  return !isCategorySide(kind, "credit") && !isCategorySide(kind, "debit");
}

function optionOf(id: string | null, groups: PickGroup[]) {
  for (const group of groups) {
    const option = group.options.find((o) => o.id === id);
    if (option) return { group: group.title, option };
  }
  return null;
}

/** A chosen option (its icon is a category's own, or its account type's). */
export function chosen(id: string | null, groups: PickGroup[]): PickGroup["options"][number] | null {
  return optionOf(id, groups)?.option ?? null;
}

/** Whether a person is on either side (a loan or a borrowing): the form then offers Outside the budget. */
export function withContact(choices: (string | null)[], groups: PickGroup[]): boolean {
  return choices.some((c) => optionOf(c, groups)?.group === "Contacts");
}

/** The name a row shows for its choice. */
export function labelOf(id: string | null, groups: PickGroup[]): string | null {
  return optionOf(id, groups)?.option.label ?? null;
}

/** Whether a choice is one of the person's accounts (not a category or a contact): only an account posts on a day of
 * its own. */
export function isAccount(id: string | null, groups: PickGroup[]): boolean {
  const found = optionOf(id, groups);
  return found !== null && [...ACCOUNTS, ...OUTSIDE_GROUPS, "Equity"].includes(found.group);
}
