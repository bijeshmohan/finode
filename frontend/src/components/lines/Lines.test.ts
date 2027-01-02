import { describe, expect, it } from "vitest";

import { groups, ids } from "./fixtures";
import type { LinesState } from "./layout";
import { withKindChosen } from "./Lines";
import { rowFor } from "./rows";

const transfer = (credit: string[], debit: string[]): LinesState => ({
  kind: "transfer",
  total: "30",
  date: "2026-11-13",
  credit: credit.map(rowFor),
  debit: debit.map(rowFor),
  envelopes: [],
});
const choices = (now: LinesState) => [now.credit.map((r) => r.choice), now.debit.map((r) => r.choice)];

describe("a transfer made an expense or an income", () => {
  it("takes its only account along to the side the new kind has it on", () => {
    expect(choices(withKindChosen(transfer([], [ids.bank]), "expense", groups))).toEqual([[ids.bank], []]);
    expect(choices(withKindChosen(transfer([ids.bank], []), "income", groups))).toEqual([[], [ids.bank]]);
  });

  it("keeps the side it has, and takes no contact along", () => {
    const both = transfer([ids.card], [ids.bank]);
    expect(choices(withKindChosen(both, "expense", groups))).toEqual([[ids.card], []]);
    expect(choices(withKindChosen(both, "income", groups))).toEqual([[], [ids.bank]]);
    expect(choices(withKindChosen(transfer([], [ids.ada]), "expense", groups))).toEqual([[], []]);
  });
});
