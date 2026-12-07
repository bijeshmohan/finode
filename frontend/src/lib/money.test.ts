import { describe, expect, it } from "vitest";

import { amountCases, moneyCases } from "./cases";
import { formatMoney, signedMoney, signOf, withCurrency } from "./money";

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
    ["1200", "indian", "INR", "+", "+₹1,200.00"],
    ["500", "indian", "INR", "−", "−₹500.00"],
    ["-500", "indian", "INR", "−", "−₹500.00"],
    ["250", "indian", "INR", "", "₹250.00"],
    ["5", "western", "USD", "+", "+5.00 USD"],
  ] as const)("%s %s %s %s → %s", (value, grouping, code, sign, expected) => {
    expect(signedMoney(value, grouping, code, sign)).toBe(expected);
  });

  it("signOf reads a balance's own sign, and none at zero", () => {
    expect(signOf("12.5")).toBe("+");
    expect(signOf("-3")).toBe("−");
    expect(signOf("0.00")).toBe("");
    expect(signOf("-0")).toBe("");
  });
});
