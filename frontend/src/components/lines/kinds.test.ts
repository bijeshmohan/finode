import { describe, expect, it } from "vitest";

import { groups, ids } from "./fixtures";
import { canSwap, categoryOptional, KINDS, keepsChoice, offered, rowCategoryShown, screenOrder } from "./kinds";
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

describe("money across the budget's edge", () => {
  it("a row on a Reserve or a Loan says what for when the other side is Cash or Credit", () => {
    expect(rowCategoryShown(ids.fund, ids.bank, groups)).toBe(true);
    expect(rowCategoryShown(ids.home, ids.card, groups)).toBe(true);
  });

  it("not on a budget account, nor between two accounts outside the budget, nor with nothing chosen", () => {
    expect(rowCategoryShown(ids.bank, ids.fund, groups)).toBe(false);
    expect(rowCategoryShown(ids.fund, ids.home, groups)).toBe(false);
    expect(rowCategoryShown(ids.fund, null, groups)).toBe(false);
    expect(rowCategoryShown(ids.fund, ids.ada, groups)).toBe(false);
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

  it("an expense paid from a Loan, or income paid into a Reserve, needs no category", () => {
    expect(categoryOptional("expense", [ids.home], groups)).toBe(true);
    expect(categoryOptional("income", [ids.fund], groups)).toBe(true);
    expect(linesBody(state("expense", ids.home), groups, 2).rows).toEqual([
      { choice: ids.home, side: "credit", amount: "750.00", category_id: null, posted_on: null },
      { choice: null, side: "debit", amount: "750.00", category_id: null, posted_on: null },
    ]);
    expect(linesBody(state("income", ids.fund), groups, 2).rows?.[0]).toEqual({
      choice: null,
      side: "credit",
      amount: "750.00",
      category_id: null,
      posted_on: null,
    });
  });

  it("a category can still be chosen there", () => {
    expect(linesBody(state("expense", ids.home, ids.emi), groups, 2).rows?.[1]?.choice).toBe(ids.emi);
  });

  it("spending from the budget, a transfer or nothing chosen still needs one", () => {
    expect(categoryOptional("expense", [ids.bank], groups)).toBe(false);
    expect(categoryOptional("expense", [ids.home, ids.bank], groups)).toBe(false);
    expect(categoryOptional("expense", [null], groups)).toBe(false);
    expect(categoryOptional("transfer", [ids.home], groups)).toBe(false);
    expect(linesBody(state("expense", ids.bank), groups, 2).problem).toBe("every posting needs an account!");
  });
});
