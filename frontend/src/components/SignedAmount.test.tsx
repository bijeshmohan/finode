import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { type Answers, renderInApp, SIGNED_IN } from "../test/render";
import { SignedAmount } from "./SignedAmount";

const INR: Answers = { ...SIGNED_IN, "/api/profile/": [200, { default_currency: "INR" }] };

describe("SignedAmount", () => {
  it("draws the sign, a narrow space and the rupee in the text face, then the digits", async () => {
    renderInApp(
      <p data-testid="amount">
        <SignedAmount value="-40" sign="−" />
      </p>,
      INR,
    );
    const prefix = await screen.findByText("− ₹");
    expect(prefix.className).toMatch(/prefix/);
    expect(screen.getByTestId("amount")).toHaveTextContent(/^− ₹40$/);
  });

  it("puts any other currency's code after the digits", async () => {
    renderInApp(
      <p data-testid="amount">
        <SignedAmount value="5" sign="+" />
      </p>,
      { ...SIGNED_IN, "/api/profile/": [200, { default_currency: "USD" }] },
    );
    expect(await screen.findByText("+5 USD")).toBeInTheDocument();
  });
});
