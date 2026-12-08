// What each kind of entry offers on each side and what the sides are called: an expense is paid from an
// account and spent on a category, income is earned from a category and paid into an account, a transfer moves between
// accounts and people, and "other" (the chosen kind tapped again) offers everything.
import type { PickGroup } from "./queries";

export type Kind = "expense" | "income" | "transfer" | "other";
export type Side = "credit" | "debit";

// The pickers' headings for the person's accounts: one per type (services/pickers.py), in the person's order. Cash and
// Credit are the budget's; Reserve and Loan are outside it. An expense can be paid from one (interest added to a loan)
// and income paid into one (interest earned on a fund): that money stays outside the budget, so it takes no category
// (noCategory).
export const ACCOUNT_GROUPS = ["Cash", "Credit"];
export const OUTSIDE_GROUPS = ["Reserve", "Loan"];
const ACCOUNTS = ACCOUNT_GROUPS;
const CATEGORIES = ["Expenses", "Income"];

export const KINDS: Record<Kind, Record<Side, { roots: string[] | null; title: string }>> = {
  expense: {
    credit: { roots: [...ACCOUNTS, ...OUTSIDE_GROUPS], title: "Paid from" },
    debit: { roots: ["Expenses"], title: "Spent on" },
  },
  income: {
    credit: { roots: ["Income"], title: "Earned from" },
    debit: { roots: [...ACCOUNTS, ...OUTSIDE_GROUPS], title: "Paid into" },
  },
  transfer: {
    credit: { roots: [...ACCOUNTS, ...OUTSIDE_GROUPS, "People"], title: "From" },
    debit: { roots: [...ACCOUNTS, ...OUTSIDE_GROUPS, "People"], title: "To" },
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

/** A chosen option's icon (a category's own, or an account's type's); the rows ask only for a category's. */
export function iconOf(id: string | null, groups: PickGroup[]): string | null {
  return optionOf(id, groups)?.option.icon ?? null;
}

/** Money between the budget and a Reserve or a Loan crosses the budget's edge: the row on the Reserve or Loan
 * says what it was for (SIP, EMI going in; Redeemed, Borrowed coming out). True when `choice` is outside the budget and
 * `other` (the first choice on the other side) is a Cash or Credit account. */
export function rowCategoryShown(
  choice: string | null,
  other: string | null,
  groups: PickGroup[],
  outsidePeople = false,
): boolean {
  const mine = optionOf(choice, groups);
  const theirs = optionOf(other, groups);
  // Money with a person kept outside the budget crosses its edge the same way (Lent; Repaid, Borrowed).
  const outside = mine !== null && (OUTSIDE_GROUPS.includes(mine.group) || (outsidePeople && mine.group === "People"));
  return outside && theirs !== null && ACCOUNTS.includes(theirs.group);
}

/** Whether a person is on either side (a loan or a borrowing): the form then offers Outside the budget. */
export function withPerson(choices: (string | null)[], groups: PickGroup[]): boolean {
  return choices.some((c) => optionOf(c, groups)?.group === "People");
}

/** The name a row shows for its choice. */
export function labelOf(id: string | null, groups: PickGroup[]): string | null {
  return optionOf(id, groups)?.option.label ?? null;
}

/** Whether a choice is one of the person's accounts (not a category or a person): only an account posts on a day of
 * its own. */
export function isAccount(id: string | null, groups: PickGroup[]): boolean {
  const found = optionOf(id, groups);
  return found !== null && [...ACCOUNTS, ...OUTSIDE_GROUPS, "Equity"].includes(found.group);
}

/** An expense paid only from a Reserve or a Loan, or income paid only into one, stays outside the budget (interest added
 * to a loan, interest earned on a fund): it takes no category, so the category side is not shown (the server holds to
 * the same rule: TransactionService._check_crossing). */
export function noCategory(kind: Kind, accountSide: (string | null)[], groups: PickGroup[]): boolean {
  if (kind !== "expense" && kind !== "income") return false;
  const chosen = accountSide.filter((c): c is string => c !== null);
  return chosen.length > 0 && chosen.every((c) => OUTSIDE_GROUPS.includes(optionOf(c, groups)?.group ?? ""));
}
