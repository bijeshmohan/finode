// The Split of the Add screen as the person types it: amounts stay as typed
// strings, and what is sent is only what was typed for the contacts ticked. The server works out every share and what is
// owed (services/entries/entry_share.py).
import { type Grouping, groupAmount } from "../../lib/amount";
import { ACCOUNT_GROUPS } from "../../components/lines/kinds";
import type { PickGroup } from "../../components/lines/queries";
import type { EntryBody, EntryFormView } from "./queries";

export type Method = "equal" | "exact" | "percentage" | "shares";

interface ExpenseContact {
  contactId: string;
  value: string;
}

export interface ExpenseShareState {
  method: Method;
  selfValue: string;
  contacts: ExpenseContact[];
}

export interface IncomeContact {
  contactId: string;
  theirs: string;
  received: string;
}

export interface IncomeShareState {
  categoryId: string | null;
  accountId: string | null;
  contacts: IncomeContact[];
}

const typed = (value: string | null | undefined, grouping: Grouping) =>
  value === null || value === undefined ? "" : groupAmount(value, grouping);

export function startExpense(share: EntryFormView["expense_share"], grouping: Grouping): ExpenseShareState {
  return {
    method: share.method,
    selfValue: typed(share.self_value, grouping),
    contacts: (share.contacts ?? []).map((p) => ({
      contactId: p.contact_id,
      value: typed(p.value, grouping),
    })),
  };
}

export function startIncome(share: EntryFormView["income_share"], grouping: Grouping): IncomeShareState {
  return {
    categoryId: share.category_id ?? null,
    accountId: share.account_id ?? null,
    contacts: (share.contacts ?? []).map((p) => ({
      contactId: p.contact_id,
      theirs: typed(p.theirs, grouping),
      received: typed(p.received, grouping),
    })),
  };
}

/** What was typed, as sent: without its commas and spaces, the app's "−" as "-", or null when the box is empty. It is
 * not rounded to the currency's decimals: a share or a percentage may have more, and the server checks every value. */
function sent(text: string): string | null {
  const plain = text.replace(/[,\s]/g, "").replaceAll("\u2212", "-");
  return plain === "" ? null : plain;
}

export function expenseBody(share: ExpenseShareState): NonNullable<EntryBody["share"]> {
  const valued = share.method !== "equal";
  return {
    kind: "expense",
    method: share.method,
    self_value: valued ? sent(share.selfValue) : null,
    contacts: share.contacts.map((p) => ({
      contact_id: p.contactId,
      value: valued ? sent(p.value) : null,
    })),
  };
}

export function incomeBody(share: IncomeShareState): NonNullable<EntryBody["share"]> {
  return {
    kind: "income",
    category_id: share.categoryId,
    account_id: share.accountId,
    contacts: share.contacts.map((p) => ({
      contact_id: p.contactId,
      theirs: sent(p.theirs),
      received: sent(p.received),
    })),
  };
}

function inGroups(id: string | null, groups: PickGroup[], titles: string[]): boolean {
  return id !== null && groups.some((g) => titles.includes(g.title) && g.options.some((o) => o.id === id));
}

const MONEY = ACCOUNT_GROUPS;

/** What the rows already say carries over to an income's Split, once: the account and the category, when the Split has
 * none yet. */
export function carryIncome(
  share: IncomeShareState,
  earnedFrom: string | null,
  paidInto: string | null,
  groups: PickGroup[],
): IncomeShareState {
  return {
    ...share,
    accountId: share.accountId ?? (inGroups(paidInto, groups, MONEY) ? paidInto : null),
    categoryId: share.categoryId ?? (inGroups(earnedFrom, groups, ["Income"]) ? earnedFrom : null),
  };
}
