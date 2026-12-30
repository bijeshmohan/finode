import { describe, expect, it } from "vitest";

import { expenseBody, incomeBody, startExpense, startIncome } from "./share";

const bill = {
  contacts: [{ contactId: "ada", value: "1" }],
};

describe("what a Split sends", () => {
  it("keeps the decimals of shares and percentages, whatever the currency's places", () => {
    const sent = expenseBody({ ...bill, method: "shares", selfValue: "1.5" });
    expect(sent).toMatchObject({ self_value: "1.5", contacts: [{ contact_id: "ada", value: "1" }] });
    expect(expenseBody({ ...bill, method: "percentage", selfValue: "33.333" })).toMatchObject({
      self_value: "33.333",
    });
  });

  it("sends a typed amount as plain digits, and nothing for an empty box", () => {
    expect(expenseBody({ ...bill, method: "exact", selfValue: "1,500.5" })).toMatchObject({
      self_value: "1500.5",
    });
    expect(
      incomeBody({
        categoryId: null,
        accountId: null,
        contacts: [{ contactId: "ada", theirs: "−4,000", received: "" }],
      }),
    ).toMatchObject({ contacts: [{ contact_id: "ada", theirs: "-4000", received: null }] });
  });
});

describe("a Split opened again", () => {
  it("starts from what was recorded, with nothing for what was never typed", () => {
    expect(
      startExpense(
        { kind: "expense", method: "exact", self_value: "1500", contacts: [{ contact_id: "ada", value: null }] },
        "indian",
      ),
    ).toEqual({ method: "exact", selfValue: "1,500", contacts: [{ contactId: "ada", value: "" }] });
    expect(
      startIncome(
        {
          kind: "income",
          category_id: "salary",
          account_id: "bank",
          contacts: [{ contact_id: "ada", theirs: "4000", received: null }],
        },
        "indian",
      ),
    ).toEqual({
      categoryId: "salary",
      accountId: "bank",
      contacts: [{ contactId: "ada", theirs: "4,000", received: "" }],
    });
  });

  it("starts with nobody when the server names nobody", () => {
    expect(startExpense({ kind: "expense", method: "equal" }, "indian")).toEqual({
      method: "equal",
      selfValue: "",
      contacts: [],
    });
    expect(startIncome({ kind: "income" }, "indian")).toEqual({ categoryId: null, accountId: null, contacts: [] });
  });
});
