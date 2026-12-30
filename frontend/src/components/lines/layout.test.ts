import { describe, expect, it } from "vitest";

import { groups, ids } from "./fixtures";
import { type BillShare, layOut, linesBody, type LinesState, withRows } from "./layout";
import { type RowState, rowFor, withAmount } from "./rows";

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
    ["to a contact", ids.bank, ids.ada, null],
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

  it("money with a contact inside the budget says nothing of envelopes", () => {
    const state = entry({ kind: "transfer", credit: [row(ids.bank)], debit: [row(ids.ada)], envelopes: [row(FOOD)] });
    expect(body(state).envelopes).toBeNull();
  });

  it("kept outside the budget, lending is paid from envelopes and borrowing lands in Unallocated", () => {
    const lend = entry({ kind: "transfer", outside: true, credit: [row(ids.bank)], debit: [row(ids.ada)] });
    expect(lay(lend)).toMatchObject({ way: "out", whole: { envelopes: "750.00" } });
    expect(body(lend).envelopes).toEqual([]);
    expect(body({ ...lend, envelopes: [row(FOOD)] }).envelopes).toEqual([{ envelope_id: FOOD, amount: "750.00" }]);
    expect(lay({ ...lend, credit: lend.debit, debit: lend.credit }).way).toBe("in");
    // No account of one's own yet: the row is there from the start.
    expect(lay({ ...lend, credit: [] }).way).toBe("out");
    expect(lay({ ...lend, credit: lend.debit, debit: [] }).way).toBe("in");
    expect(lay({ ...lend, credit: [], debit: [] }).way).toBeNull();
    // From a fund the budget never sees it.
    expect(lay({ ...lend, credit: [row(ids.fund)] }).way).toBeNull();
  });
});

describe("a bill shared after its rows were filled in", () => {
  const typed = entry({
    total: "3,000",
    credit: [row(ids.bank)],
    debit: [row(ids.food, "2,000"), row(ids.emi, "1,000")],
    envelopes: [row(FOOD, "2,000"), row(HOME)],
  });
  const bill = { mine: "1000.00", owed: "2000.00" };
  const values = (state: LinesState, share: BillShare | null) => {
    const laid = lay(state, share);
    return [laid.debit.map((r) => r.value), laid.envelopes.map((r) => r.value)];
  };

  it("shows them scaled to your share, adding up to it, and as typed once nobody shares it", () => {
    expect(values(typed, bill)).toEqual([
      ["666.67", "333.33"],
      ["666.67", "333.33"],
    ]);
    expect(lay(typed, bill).scaled).toEqual(["debit", "envelopes"]);
    expect(body(typed, bill).problem).toBeUndefined();
    expect(values(typed, null)[0]).toEqual(["2,000", "1,000"]);
    expect(lay(typed, null).scaled).toEqual([]);
  });

  it("an amount changed there is of the share, and grows back with the rest when it is all yours again", () => {
    const key = typed.envelopes[0]?.key ?? "";
    const now = withRows(typed, "envelopes", lay(typed, bill), (rows) => withAmount(rows, key, "700"));
    expect(now.typedFor).toEqual({ envelopes: "1000.00" });
    expect(values(now, bill)).toEqual([
      ["666.67", "333.33"],
      ["700", "300.00"],
    ]);
    expect(values(now, null)[1]).toEqual(["2100", "900.00"]);
  });

  it("only what left the budget is scaled for envelopes: a bill paid partly from a deposit", () => {
    const state = { ...typed, credit: [row(ids.bank, "2,500"), row(ids.fund)], envelopes: [row(FOOD, "2,500")] };
    expect(values(state, bill)[1]).toEqual(["500"]);
  });

  it("waits for the server's figures", () => {
    expect(lay(typed, { mine: "", owed: "" }).scaled).toEqual([]);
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

describe("an amount that is missing", () => {
  it("is asked for by the side's name when nothing is chosen, and by the envelope's", () => {
    const gone = entry({ credit: [row(ids.bank)], debit: [row("closed"), row(ids.emi)] });
    expect(body(gone).problem).toMatch(/^Enter an amount for .+, or take it off\.$/);
    const two = entry({ credit: [row(ids.bank)], debit: [row(ids.food)], envelopes: [row(FOOD), row(HOME)] });
    expect(body(two).problem).toMatch(/^Enter an amount for .+, or take it off\.$/);
    const unknown = entry({ credit: [row(ids.bank)], debit: [row(ids.food)], envelopes: [row("gone"), row(HOME)] });
    expect(body(unknown).problem).toBe("Enter an amount for the envelope, or take it off.");
  });

  it("a part never typed for a share keeps saying so when its rows change", () => {
    const state = entry({ total: "", credit: [row(ids.bank)], debit: [row(ids.food)] });
    const laid = lay(state);
    const typed = { ...state, typedFor: { debit: "500" } };
    expect(withRows(typed, "debit", { ...laid, typesFor: { ...laid.typesFor, debit: "" } }, (r) => r).typedFor).toEqual(
      {
        debit: "500",
      },
    );
  });
});
