// What the Add screen's card shows, worked out from what was chosen and typed: the rows of each part with their
// amounts, and how much of the entry its envelopes can cover (only what left Cash and Credit, or came back to them).
// Nothing here is kept: it is worked out again after every key.
import type { components } from "../../api/schema";
import { tidyAmount } from "../../lib/amount";
import { crossing, positive, size } from "../../lib/split";
import { chosen, isCategorySide, type Kind, KINDS, labelOf, type Side, withPerson } from "./kinds";
import type { PickGroup } from "./queries";
import { amountOf, drawn, type RowState } from "./rows";

export type EntryRow = components["schemas"]["EntryRow"];
type EnvelopePart = NonNullable<components["schemas"]["EntryForm"]["envelopes"]>[number];
export type EnvelopeOption = components["schemas"]["EnvelopeOption"];
export type Part = Side | "envelopes";

/** What the card needs of a screen's state; the screen keeps the rest (payee, note, the Split…) beside it. */
export interface LinesState {
  kind: Kind;
  total: string;
  /** The day the entry is on: a row posted on another day says so. */
  date: string;
  credit: RowState[];
  debit: RowState[];
  envelopes: RowState[];
  /** Money with a person kept outside the budget (the Add screen's switch). */
  outside?: boolean;
}

/** A shared bill's split as the server works it out; empty strings until it has. */
export interface BillShare {
  mine: string;
  owed: string;
}

export interface PartRow extends RowState {
  /** What it comes to, or "" while that is not known. */
  value: string;
}

/** Whether the entry takes money out of the budget, brings it in, or does neither. */
export type Way = "out" | "in" | null;

export interface Layout {
  credit: PartRow[];
  debit: PartRow[];
  envelopes: PartRow[];
  /** What each part adds up to ("" while it is not known). */
  whole: Record<Part, string>;
  way: Way;
  /** Whether the entry is with a person: its envelopes are filed from its own page. */
  person: boolean;
}

function valued(rows: RowState[], whole: string, places: number): PartRow[] {
  const all = drawn(rows, whole, places);
  return all.map((r, index) => ({ ...r, value: amountOf(all, index, whole, places) }));
}

export function layOut(state: LinesState, groups: PickGroup[], places: number, bill: BillShare | null = null): Layout {
  const wholeOf = (side: Side) => (bill && isCategorySide(state.kind, side) ? bill.mine : state.total);
  const credit = valued(state.credit, wholeOf("credit"), places);
  const debit = valued(state.debit, wholeOf("debit"), places);
  const inBudget = (rows: PartRow[]) => rows.filter((r) => chosen(r.choice, groups)?.budget);
  const [gave, given] = [inBudget(credit), inBudget(debit)];
  const person = withPerson(
    [...state.credit, ...state.debit].map((r) => r.choice),
    groups,
  );

  let way: Way = null;
  let covers = "";
  const account = state.kind === "expense" ? state.credit : state.debit;
  if (person) way = null;
  else if ((state.kind === "expense" || state.kind === "income") && account.length === 0) {
    // No account yet: most entries are paid from the budget, so the row is there from the start.
    way = state.kind === "expense" ? "out" : "in";
    covers = bill ? bill.mine : state.total;
  } else if (positive(state.total) && bill?.mine !== "") {
    const crossed = crossing(
      gave.map((r) => r.value),
      given.map((r) => r.value),
      bill?.owed ?? "",
      places,
    );
    way = positive(crossed) ? "out" : positive(size(crossed)) ? "in" : null;
    covers = way ? size(crossed) : "";
  } else if (gave.length > 0 !== given.length > 0) way = gave.length > 0 ? "out" : "in";
  if (state.kind === "transfer" && (state.credit.length === 0 || state.debit.length === 0)) way = null;

  return {
    credit,
    debit,
    envelopes: valued(state.envelopes, covers, places),
    whole: { credit: wholeOf("credit"), debit: wholeOf("debit"), envelopes: covers },
    way,
    person,
  };
}

const plain = (amount: string, places: number) => tidyAmount(amount, places).replace(/,/g, "");

type Body =
  | { rows: EntryRow[]; envelopes: EnvelopePart[] | null; problem?: undefined }
  | { rows?: undefined; envelopes?: undefined; problem: string };

/** The card as the server takes it, or what is missing ("Enter the amount.", "every posting needs an account!"). */
export function linesBody(
  state: LinesState,
  laid: Layout,
  groups: PickGroup[],
  envelopes: EnvelopeOption[],
  places: number,
): Body {
  if (!positive(state.total)) return { problem: "Enter the amount." };
  const rows: EntryRow[] = [];
  for (const side of ["credit", "debit"] as const) {
    const category = isCategorySide(state.kind, side);
    // Nothing of a bill is yours when the others owe all of it.
    if (category && !positive(laid.whole[side])) continue;
    for (const row of laid[side]) {
      if (row.choice === null && !category) return { problem: "every posting needs an account!" };
      if (row.value === "") {
        const name = labelOf(row.choice, groups) ?? KINDS[state.kind][side].title;
        return { problem: `Enter an amount for ${name}, or take it off.` };
      }
      // A category left out is saved as Uncategorised and waits in To sort.
      rows.push({
        choice: row.choice,
        side,
        amount: plain(row.value, places),
        category_id: null,
        posted_on: category ? null : row.postedOn,
      });
    }
  }
  // An entry with a person says nothing of envelopes: a new one waits, a changed one keeps its split.
  if (laid.person) return { rows, envelopes: null };
  const parts: EnvelopePart[] = [];
  for (const row of laid.way === null ? [] : laid.envelopes) {
    if (row.choice === null) continue;
    if (row.value === "") {
      const name = envelopes.find((e) => e.id === row.choice)?.label ?? "the envelope";
      return { problem: `Enter an amount for ${name}, or take it off.` };
    }
    parts.push({ envelope_id: row.choice, amount: plain(row.value, places) });
  }
  return { rows, envelopes: parts };
}
