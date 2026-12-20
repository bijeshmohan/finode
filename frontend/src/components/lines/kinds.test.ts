import { describe, expect, it } from "vitest";

import { groups, ids } from "./fixtures";
import { canSwap, KINDS, keepsChoice, offered, screenOrder } from "./kinds";
import { linesBody } from "./Lines";
import { blankRow } from "./rows";

const titles = (kind: Parameters<typeof offered>[0], side: "credit" | "debit") =>
  offered(kind, side, groups).map((g) => g.title);

describe("what each kind offers", () => {
  it("an expense is paid from accounts and spent on categories", () => {
    expect([KINDS.expense.credit.title, KINDS.expense.debit.title]).toEqual(["Paid from", "Spent on"]);
    expect(titles("expense", "credit")).toEqual(["Cash", "Credit", "Reserve", "Loan"]);
    expect(titles("expense", "debit")).toEqual(["Expenses"]);
  });

  it("income is earned from categories and paid into accounts, the category last on screen", () => {
    expect([KINDS.income.credit.title, KINDS.income.debit.title]).toEqual(["Earned from", "Paid into"]);
    expect(titles("income", "credit")).toEqual(["Income"]);
    expect(screenOrder("income")).toEqual(["debit", "credit"]);
    expect(screenOrder("expense")).toEqual(["credit", "debit"]);
  });

  it("a transfer moves between accounts and people; other offers everything", () => {
    expect(titles("transfer", "debit")).toEqual(["Cash", "Credit", "Reserve", "Loan", "People"]);
    expect(titles("other", "credit")).toEqual(groups.map((g) => g.title));
  });

  it("only a transfer or other can swap its sides", () => {
    expect([canSwap("expense"), canSwap("income"), canSwap("transfer"), canSwap("other")]).toEqual([
      false,
      false,
      true,
      true,
    ]);
  });

  it("a choice survives a kind that still offers it, and not one that does not", () => {
    expect(keepsChoice("transfer", "credit", ids.bank, groups)).toBe(true);
    expect(keepsChoice("income", "credit", ids.bank, groups)).toBe(false);
    expect(keepsChoice("income", "credit", null, groups)).toBe(true);
  });
});

describe("money that stays outside the budget", () => {
  const rows = (choice: string | null) => [{ ...blankRow(), choice }];
  const state = (kind: "expense" | "income", account: string, category: string | null = null) => ({
    kind,
    total: "750",
    date: "2026-12-06",
    credit: kind === "expense" ? rows(account) : rows(category),
    debit: kind === "expense" ? rows(category) : rows(account),
  });

  it("an expense paid from a Loan, or income paid into a Reserve, may wait for a category like any other", () => {
    expect(linesBody(state("expense", ids.home), 2).rows).toEqual([
      { choice: ids.home, side: "credit", amount: "750.00", category_id: null, posted_on: null },
      { choice: null, side: "debit", amount: "750.00", category_id: null, posted_on: null },
    ]);
    expect(linesBody(state("income", ids.fund), 2).rows?.[0]).toEqual({
      choice: null,
      side: "credit",
      amount: "750.00",
      category_id: null,
      posted_on: null,
    });
  });

  it("a category is kept: loan interest may go to Interest (2026-12-19)", () => {
    expect(linesBody(state("expense", ids.home, ids.emi), 2).rows?.[1]?.choice).toBe(ids.emi);
  });

  it("spending from the budget can leave its category for later: it is sent blank, to wait as Uncategorised", () => {
    expect(linesBody(state("expense", ids.bank), 2).rows?.[1]).toEqual({
      choice: null,
      side: "debit",
      amount: "750.00",
      category_id: null,
      posted_on: null,
    });
    expect(linesBody(state("expense", null as unknown as string), 2).problem).toBe("every posting needs an account!");
  });
});
