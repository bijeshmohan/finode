// The rows of one part of an entry (its accounts, its categories, its envelopes): a row whose amount was typed is
// "touched"; the last row that was not takes the rest, so one row is the whole amount and the rest follows the total.
// What nobody has taken yet is one more row, still to be chosen. The server checks that the sides add up.
import { type Grouping, groupAmount } from "../../lib/amount";
import { allocation } from "../../lib/split";
import type { FormRow } from "./queries";

export interface RowState {
  key: string;
  choice: string | null;
  /** What was typed for the row (only a touched row has one). */
  amount: string;
  /** The day the account posts this line, when it is not the entry's own. */
  postedOn: string | null;
  touched: boolean;
}

/** The row still to be chosen is always this one: it is drawn, never kept. */
export const OPEN = "open";
const openRow: RowState = { key: OPEN, choice: null, amount: "", postedOn: null, touched: false };

let made = 0;

export function rowFor(choice: string): RowState {
  made += 1;
  return { ...openRow, key: `row-${String(made)}`, choice };
}

/** The rows an entry starts with. Several rows keep their own amounts, the last following the total; one row is the
 * whole. What was left unfiled is not a row: it is worked out. `whole` is what they should add up to, where they may
 * add up to less (envelopes): then each keeps its amount. */
export function startRows(
  rows: Pick<FormRow, "choice" | "amount" | "posted_on">[],
  grouping: Grouping,
  whole?: string,
) {
  const chosen = rows.filter((r) => r.choice !== null);
  const amounts = chosen.map((r) => r.amount ?? "");
  const all = whole === undefined ? chosen.length === rows.length : allocation(whole, amounts, 8).balanced;
  return chosen.map((r, index): RowState => {
    const touched = r.amount !== null && !(all && index === chosen.length - 1);
    return {
      /* v8 ignore next -- @preserve: only rows with a choice are left */
      ...rowFor(r.choice ?? ""),
      postedOn: r.posted_on,
      amount: r.amount !== null && touched ? groupAmount(r.amount.replace(/\.0+$/, ""), grouping) : "",
      touched,
    };
  });
}

function left(rows: RowState[], total: string, places: number) {
  return allocation(
    total,
    rows.filter((r) => r.touched).map((r) => r.amount),
    places,
  );
}

/** The rows as they are drawn: the chosen ones, and an open one while nothing is chosen or something is left. */
export function drawn(rows: RowState[], total: string, places: number): RowState[] {
  if (rows.length === 0) return [openRow];
  const rest = left(rows, total, places);
  return rows.every((r) => r.touched) && !rest.over && !rest.balanced ? [...rows, openRow] : rows;
}

/** Which row takes the rest: the last one nobody typed an amount for (-1: none). */
export function restIndex(rows: RowState[]): number {
  return rows.findLastIndex((r) => !r.touched);
}

/** A row's amount as it is shown and sent: what was typed, or for the row that takes the rest what is left. */
export function amountOf(rows: RowState[], index: number, total: string, places: number): string {
  const row = rows[index];
  if (!row) return "";
  if (row.touched) return row.amount;
  const rest = left(rows, total, places);
  return index === restIndex(rows) && !rest.over && !rest.balanced ? rest.left : "";
}

/** An amount typed into a row; an emptied one is no longer typed. */
export function withAmount(rows: RowState[], key: string, amount: string): RowState[] {
  return rows.map((r) => (r.key === key ? { ...r, amount, touched: amount !== "" } : r));
}

/** Choose `id` on a row (the open one becomes a row of its own). */
export function withChoice(rows: RowState[], key: string, id: string): RowState[] {
  if (key === OPEN) return [...rows, rowFor(id)];
  return rows.map((r) => (r.key === key ? { ...r, choice: id } : r));
}

/** The ones ticked become the rows: those already there keep their amounts, the new ones wait for theirs. Where a row
 * went and nobody is left to take its share, the last one does. */
export function withTicked(rows: RowState[], ids: string[]): RowState[] {
  const kept = rows.filter((r) => r.choice !== null && ids.includes(r.choice));
  const fresh = ids.filter((id) => !kept.some((r) => r.choice === id)).map(rowFor);
  const next = [...kept, ...fresh];
  const gone = kept.length < rows.length;
  if ((gone || next.length === 1) && next.every((r) => r.touched)) {
    return next.map((r, i) => (i === next.length - 1 ? { ...r, amount: "", touched: false } : r));
  }
  return next;
}

/** A line cannot post before the entry: moving the entry's date past a posting date puts the line back on it. */
export function datesFrom(rows: RowState[], date: string): RowState[] {
  return rows.map((r) => (r.postedOn !== null && r.postedOn < date ? { ...r, postedOn: null } : r));
}
