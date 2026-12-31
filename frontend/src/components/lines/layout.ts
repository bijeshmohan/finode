// What the Add screen's card shows, worked out from what was chosen and typed: the rows of each part with their
// amounts, and how much of the entry its envelopes can cover (only what left Cash and Credit, or came back to them).
// Nothing here is kept: it is worked out again after every key.
import type { components } from "../../api/schema";
import { tidyAmount } from "../../lib/amount";
import { crossing, positive, sameAmount, scaled, size } from "../../lib/split";
import { chosen, isCategorySide, type Kind, KINDS, labelOf, type Side, withContact } from "./kinds";
import type { PickGroup } from "./queries";
import { amountOf, drawn, type RowState } from "./rows";

type EntryRow = components["schemas"]["EntryRow"];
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
  /** What a part's amounts were typed for, where that was one's own share of a bill; else they were for the whole
   * entry. A bill shared (or no longer) after its rows were filled in shows them scaled from it, and keeps what was
   * typed, so that taking the contacts off brings it back. */
  typedFor?: Partial<Record<Part, string>>;
  /** Money with a contact kept outside the budget (the Add screen's switch). */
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
type Way = "out" | "in" | null;

export interface Layout {
  credit: PartRow[];
  debit: PartRow[];
  envelopes: PartRow[];
  /** What each part adds up to ("" while it is not known). */
  whole: Record<Part, string>;
  /** The parts whose amounts are what was typed scaled to another total: changing one keeps them all as they are drawn. */
  scaled: Part[];
  /** What an amount typed now is for: your share of a bill, "" while it is not known, null for the whole entry. */
  typesFor: Record<Part, string | null>;
  way: Way;
  /** Whether the entry is with a contact: it says where that is kept, and its envelopes only where that is outside. */
  contact: boolean;
  /** Money with a contact kept outside the budget: what leaves (or comes into) Cash and Credit has envelopes. */
  outside: boolean;
}

function valued(rows: RowState[], whole: string, places: number): PartRow[] {
  const all = drawn(rows, whole, places);
  return all.map((r, index) => ({ ...r, value: amountOf(all, index, whole, places) }));
}

/** A part's rows for what they should now add up to (`whole`), when they were typed for something else (`from`). */
function rescaled(rows: RowState[], from: string, whole: string, places: number): RowState[] {
  const amounts = scaled(
    rows.map((r) => (r.touched ? r.amount : "")),
    from,
    whole,
    places,
  );
  /* v8 ignore next -- @preserve: there is an amount for every row */
  return rows.map((r, index) => (r.touched ? { ...r, amount: amounts[index] ?? "" } : r));
}

export function layOut(state: LinesState, groups: PickGroup[], places: number, bill: BillShare | null = null): Layout {
  const wholeOf = (side: Side) => (bill && isCategorySide(state.kind, side) ? bill.mine : state.total);
  const moved: Part[] = [];
  /** `entire`: what the part adds up to when nobody shares the entry. */
  const rowsOf = (part: Part, whole: string, entire: string): PartRow[] => {
    const from = state.typedFor?.[part] ?? entire;
    const asTyped = sameAmount(from, whole) || !positive(from) || !positive(whole);
    if (asTyped || !state[part].some((r) => r.touched)) return valued(state[part], whole, places);
    moved.push(part);
    return valued(rescaled(state[part], from, whole, places), whole, places);
  };
  const sideOf = (side: Side) =>
    isCategorySide(state.kind, side)
      ? rowsOf(side, wholeOf(side), state.total)
      : valued(state[side], state.total, places);
  const credit = sideOf("credit");
  const debit = sideOf("debit");
  // A contact has an account on each side of the edge: which one the entry is on is `outside`, not the pickers'.
  const inBudget = (rows: PartRow[]) =>
    rows.filter((r) => chosen(r.choice, groups)?.budget && !withContact([r.choice], groups));
  const [gave, given] = [inBudget(credit), inBudget(debit)];
  const contact = withContact(
    [...state.credit, ...state.debit].map((r) => r.choice),
    groups,
  );

  const outside = contact && state.kind === "transfer" && (state.outside ?? false);
  const unpaired = state.kind === "transfer" && (state.credit.length === 0 || state.debit.length === 0);

  let way: Way = null;
  let covers = "";
  let entire = "";
  const account = state.kind === "expense" ? state.credit : state.debit;
  if (contact && !outside) way = null;
  else if (outside && unpaired) {
    // No account of one's own yet: most money lent or borrowed is from the budget or into it.
    way = state.debit.length > 0 ? "out" : "in";
    covers = state.total;
    entire = state.total;
  } else if (unpaired) way = null;
  else if ((state.kind === "expense" || state.kind === "income") && account.length === 0) {
    // No account yet: most entries are paid from the budget, so the row is there from the start.
    way = state.kind === "expense" ? "out" : "in";
    covers = bill ? bill.mine : state.total;
    entire = state.total;
  } else if (positive(state.total) && bill?.mine !== "") {
    const crossedBy = (owed: string) =>
      crossing(
        gave.map((r) => r.value),
        given.map((r) => r.value),
        owed,
        places,
      );
    const crossed = crossedBy(bill?.owed ?? "");
    entire = size(crossedBy(""));
    way = positive(crossed) ? "out" : positive(size(crossed)) ? "in" : null;
    covers = way ? size(crossed) : "";
  } else if (gave.length > 0 !== given.length > 0) way = gave.length > 0 ? "out" : "in";

  const envelopes = rowsOf("envelopes", covers, entire);
  const typesFor = (whole: string) => (bill ? whole : null);
  return {
    credit,
    debit,
    envelopes,
    scaled: moved,
    typesFor: {
      credit: isCategorySide(state.kind, "credit") ? typesFor(wholeOf("credit")) : null,
      debit: isCategorySide(state.kind, "debit") ? typesFor(wholeOf("debit")) : null,
      envelopes: typesFor(covers),
    },
    whole: { credit: wholeOf("credit"), debit: wholeOf("debit"), envelopes: covers },
    way,
    contact,
    outside,
  };
}

/** A part's rows with the amounts that are drawn. */
export function asDrawn(now: LinesState, part: Part, laid: Layout): RowState[] {
  if (!laid.scaled.includes(part)) return now[part];
  /* v8 ignore next -- @preserve: every row is laid out */
  return now[part].map((r) => ({ ...r, amount: laid[part].find((d) => d.key === r.key)?.amount ?? r.amount }));
}

/** The state with a part's rows changed. They are changed as they are drawn, and from then on typed for that. */
export function withRows<S extends LinesState>(
  now: S,
  part: Part,
  laid: Layout,
  next: (rows: RowState[]) => RowState[],
): S {
  const types = laid.typesFor[part];
  const { [part]: before, ...others } = now.typedFor ?? {};
  const typed = types === "" ? before : (types ?? undefined);
  return {
    ...now,
    [part]: next(asDrawn(now, part, laid)),
    typedFor: typed === undefined ? others : { ...others, [part]: typed },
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
  // Money with a contact inside the budget leaves none of it: nothing is said of envelopes.
  if (laid.contact && !laid.outside) return { rows, envelopes: null };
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
