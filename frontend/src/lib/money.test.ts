import { describe, expect, it } from "vitest";

import { amountCases, moneyCases } from "./cases";
import { balanceSign, formatMoney, signedMoney, withCurrency } from "./money";

describe("formatMoney writes amounts as the server does", () => {
  it.each(moneyCases)("%s (%s) → %s", (value, grouping, expected) => {
    expect(formatMoney(value, grouping)).toBe(expected);
  });
});

describe("withCurrency puts the currency where the server does", () => {
  it.each(amountCases)("%s %s → %s", (text, code, expected) => {
    expect(withCurrency(text, code)).toBe(expected);
  });
});

describe("signedMoney puts the sign before the currency", () => {
  it.each([
    ["1200", "indian", "INR", "+", "+\u202f₹1,200"],
    ["500", "indian", "INR", "−", "−\u202f₹500"],
    ["-500", "indian", "INR", "−", "−\u202f₹500"],
    ["250", "indian", "INR", "", "₹250"],
    ["5", "western", "USD", "+", "+5 USD"],
  ] as const)("%s %s %s %s → %s", (value, grouping, code, sign, expected) => {
    expect(signedMoney(value, grouping, code, sign)).toBe(expected);
  });

  it("a balance, held or owed, has a sign only once it is past zero", () => {
    expect(balanceSign("12.5")).toBe("");
    expect(balanceSign("-3")).toBe("−");
    expect(balanceSign("-0")).toBe("");
    expect(balanceSign("300", true)).toBe("");
    expect(balanceSign("-3", true)).toBe("+");
  });
});
