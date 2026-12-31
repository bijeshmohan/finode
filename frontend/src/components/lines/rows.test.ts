import { describe, expect, it } from "vitest";

import {
  amountOf,
  datesFrom,
  drawn,
  OPEN,
  rowFor,
  type RowState,
  startRows,
  withAmount,
  withChoice,
  withTicked,
} from "./rows";

const row = (choice: string, over: Partial<RowState> = {}): RowState => ({ ...rowFor(choice), ...over });
const typed = (choice: string, amount: string) => row(choice, { amount, touched: true });
const line = (choice: string | null, amount: string) => ({ choice, amount, posted_on: null });

describe("the rows of a part", () => {
  it("one untouched row is the whole amount", () => {
    const rows = drawn([row("food")], "1,000", 2);
    expect(rows).toHaveLength(1);
    expect(amountOf(rows, 0, "1,000", 2)).toBe("1000.00");
  });

  it("nothing chosen, or something left, draws the open row", () => {
    expect(drawn([], "1000", 2).map((r) => r.key)).toEqual([OPEN]);
    const rows = drawn([typed("food", "600")], "1000", 2);
    expect(rows.map((r) => r.choice)).toEqual(["food", null]);
    expect(amountOf(rows, 1, "1000", 2)).toBe("400.00");
    expect(drawn([typed("food", "1000")], "1000", 2)).toHaveLength(1);
  });

  it("of several untyped rows the last takes the rest", () => {
    const rows = [row("food"), row("rent")];
    expect(rows.map((_, i) => amountOf(rows, i, "1000", 2))).toEqual(["", "1000.00"]);
  });

  it("yen keep no decimals", () => {
    expect(amountOf(drawn([typed("food", "333")], "1000", 0), 1, "1000", 0)).toBe("667");
  });

  it("an emptied amount is no longer typed", () => {
    const rows = [typed("food", "600"), row("rent")];
    const key = rows[0]?.key ?? "";
    expect(withAmount(rows, key, "")[0]?.touched).toBe(false);
  });

  it("choosing on the open row adds a row; on another it changes it", () => {
    const rows = [typed("food", "600")];
    expect(withChoice(rows, OPEN, "rent").map((r) => r.choice)).toEqual(["food", "rent"]);
    expect(withChoice(rows, rows[0]?.key ?? "", "rent")).toMatchObject([{ choice: "rent", amount: "600" }]);
  });

  it("ticking adds and takes off; the last left takes the rest", () => {
    const rows = [typed("food", "600"), typed("rent", "400")];
    expect(withTicked(rows, ["food"])).toMatchObject([{ choice: "food", touched: false }]);
    expect(withTicked(rows, ["food", "rent", "fuel"]).map((r) => [r.choice, r.amount])).toEqual([
      ["food", "600"],
      ["rent", "400"],
      ["fuel", ""],
    ]);
  });

  it("an edit keeps each amount and lets the last follow the total; what waits is not a row", () => {
    const several = startRows([line("food", "600.00"), line("rent", "400.00")], "indian");
    expect(several.map((r) => [r.amount, r.touched])).toEqual([
      ["600", true],
      ["", false],
    ]);
    expect(startRows([line("food", "1000.00")], "indian")[0]?.touched).toBe(false);
    expect(startRows([line("food", "600.00"), line(null, "400.00")], "indian")).toMatchObject([{ amount: "600" }]);
    expect(startRows([line("food", "600.00")], "indian", "1,000")).toMatchObject([{ amount: "600", touched: true }]);
    expect(startRows([line("food", "1000.00")], "indian", "1,000")).toMatchObject([{ touched: false }]);
  });

  it("moving the entry past a posting date puts the line back on the entry's day", () => {
    const rows = [row("a", { postedOn: "2026-11-02" }), row("b", { postedOn: "2026-11-20" })];
    expect(datesFrom(rows, "2026-11-10").map((r) => r.postedOn)).toEqual([null, "2026-11-20"]);
  });
});

describe("a row the server sent without its amount", () => {
  it("is left to take the rest", () => {
    const line = { choice: "food", amount: null, posted_on: null };
    expect(startRows([line, { ...line, choice: "rent" }], "indian").map((r) => [r.amount, r.touched])).toEqual([
      ["", false],
      ["", false],
    ]);
  });
});

describe("the rows beside the one that changes", () => {
  it("stay as they are when another is chosen, or the last takes the rest", () => {
    const rows = [typed("food", "600"), typed("rent", "300"), typed("fuel", "100")];
    expect(withChoice(rows, rows[0]?.key ?? "", "tea").map((r) => r.choice)).toEqual(["tea", "rent", "fuel"]);
    expect(withTicked(rows, ["food", "rent"])).toMatchObject([
      { amount: "600", touched: true },
      { amount: "", touched: false },
    ]);
  });

  it("a row that is not there has no amount", () => {
    expect(amountOf([], 0, "1000", 2)).toBe("");
  });
});
