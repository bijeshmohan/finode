import { describe, expect, it } from "vitest";

import { groups, ids } from "./fixtures";
import { type BillShare, layOut, linesBody, type LinesState } from "./layout";
import { type RowState, rowFor } from "./rows";

const row = (choice: string, amount = ""): RowState => ({ ...rowFor(choice), amount, touched: amount !== "" });
const FOOD = "v-food";
const HOME = "v-home";
const envelopes = [
  { id: FOOD, label: "Food", balance: "6000" },
  { id: HOME, label: "Home", balance: "2100" },
];

function entry(over: Partial<LinesState>): LinesState {
  return { kind: "expense", total: "750", date: "2026-12-06", credit: [], debit: [], envelopes: [], ...over };
}
const lay = (state: LinesState, bill: BillShare | null = null) => layOut(state, groups, 2, bill);
const body = (state: LinesState, bill: BillShare | null = null) =>
  linesBody(state, lay(state, bill), groups, envelopes, 2);
const sent = (rows: ReturnType<typeof body>["rows"]) => rows?.map((r) => [r.choice, r.side, r.amount]);

describe("what the envelopes can cover", () => {
  it("only what left Cash and Credit: a hospital bill paid partly from a deposit", () => {
    const state = entry({
      total: "1,00,000",
      credit: [row(ids.bank, "20,000"), row(ids.fund)],
      debit: [row(ids.food)],
      envelopes: [row(FOOD)],
    });
    expect(lay(state)).toMatchObject({ way: "out", whole: { envelopes: "20000.00", debit: "1,00,000" } });
    expect(sent(body(state).rows)).toEqual([
      [ids.bank, "credit", "20000.00"],
      [ids.fund, "credit", "80000.00"],
      [ids.food, "debit", "100000.00"],
    ]);
    expect(body(state).envelopes).toEqual([{ envelope_id: FOOD, amount: "20000.00" }]);
  });

  it("your own share of a shared bill, its category too", () => {
    const state = entry({ total: "3000", credit: [row(ids.bank)], debit: [row(ids.food)], envelopes: [row(FOOD)] });
    const bill = { mine: "1000", owed: "2000" };
    expect(sent(body(state, bill).rows)).toEqual([
      [ids.bank, "credit", "3000.00"],
      [ids.food, "debit", "1000.00"],
    ]);
    expect(body(state, bill).envelopes).toEqual([{ envelope_id: FOOD, amount: "1000.00" }]);
    // Nothing of it is yours: nothing to file.
    expect(sent(body(state, { mine: "0", owed: "3000" }).rows)).toEqual([[ids.bank, "credit", "3000.00"]]);
    expect(lay(state, { mine: "0", owed: "3000" }).way).toBeNull();
  });

  it("money that comes in goes to Unallocated, or back to the envelopes chosen", () => {
    const state = entry({ kind: "income", credit: [], debit: [row(ids.bank, "500"), row(ids.fund)] });
    expect(lay(state)).toMatchObject({ way: "in", whole: { envelopes: "500.00" } });
    expect(body(state).envelopes).toEqual([]);
    expect(body({ ...state, envelopes: [row(FOOD)] }).envelopes).toEqual([{ envelope_id: FOOD, amount: "500.00" }]);
  });

  it.each([
    ["between two accounts of the budget", ids.bank, ids.card, null],
    ["into a fund", ids.bank, ids.fund, "out"],
    ["out of a fund", ids.fund, ids.bank, "in"],
    ["to a person", ids.bank, ids.ada, null],
  ])("a transfer %s", (_, from, to, way) => {
    for (const total of ["", "500"]) {
      expect(lay(entry({ kind: "transfer", total, credit: [row(from)], debit: [row(to)] })).way).toBe(way);
    }
  });

  it("an expense on a Loan alone has no envelope, and may wait for a category like any other", () => {
    const state = entry({ credit: [row(ids.home)], envelopes: [row(FOOD)] });
    expect(lay(state).way).toBeNull();
    expect(sent(body(state).rows)).toEqual([
      [ids.home, "credit", "750.00"],
      [null, "debit", "750.00"],
    ]);
    expect(body(state).envelopes).toEqual([]);
  });

  it("an entry with a person says nothing of envelopes", () => {
    const state = entry({ kind: "transfer", credit: [row(ids.bank)], debit: [row(ids.ada)] });
    expect(body(state).envelopes).toBeNull();
  });
});

describe("the rest", () => {
  it("the last row takes it and follows the total; what is typed short of it is left for later", () => {
    const split = entry({
      total: "1,740",
      credit: [row(ids.card)],
      debit: [row(ids.food, "1,200"), row(ids.emi)],
      envelopes: [row(FOOD, "1000")],
    });
    expect(lay(split).debit.map((r) => r.value)).toEqual(["1,200", "540.00"]);
    expect(lay({ ...split, total: "2,000" }).debit.map((r) => r.value)).toEqual(["1,200", "800.00"]);
    expect(lay(split).envelopes.map((r) => [r.choice, r.value])).toEqual([
      [FOOD, "1000"],
      [null, "740.00"],
    ]);
    expect(body(split).envelopes).toEqual([{ envelope_id: FOOD, amount: "1000.00" }]);
  });

  it("says what is missing", () => {
    expect(body(entry({ total: "" })).problem).toBe("Enter the amount.");
    expect(body(entry({})).problem).toBe("every posting needs an account!");
    const three = entry({ credit: [row(ids.bank)], debit: [row(ids.food), row(ids.emi)] });
    expect(body(three).problem).toBe("Enter an amount for Food, or take it off.");
  });
});
