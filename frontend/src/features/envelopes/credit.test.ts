import { describe, expect, it } from "vitest";

import { creditLine } from "./credit";

const rupees = (value: string) => `₹${value}`;
const line = (row: Partial<Parameters<typeof creditLine>[0]>) =>
  creditLine({ balance: "0", short: false, owed: "0", ...row }, rupees);

describe("what is said of Credit Dues", () => {
  it.each([
    [{ short: true, balance: "200", owed: "300" }, "Holds ₹200 of ₹300 owed"],
    [{ short: true, balance: "-50", owed: "300" }, "Holds ₹0 of ₹300 owed"],
    [{ short: true, balance: "200", owed: null }, "Holds ₹200 of ₹0 owed"],
    [{ balance: "-50" }, "You have paid more than you owe"],
    [{ balance: "1200" }, "Kept for what you owe on credit"],
    [{ balance: "0.00" }, "Nothing owed on credit"],
  ])("%o reads %s", (row, words) => {
    expect(line(row)).toBe(words);
  });
});
