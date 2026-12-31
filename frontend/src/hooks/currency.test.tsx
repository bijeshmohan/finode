import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderInApp, SIGNED_IN } from "../test/render";
import { usePlaces } from "./currency";

function Places() {
  return <p>{usePlaces()} places</p>;
}

describe("how many decimals an amount keeps", () => {
  it("is the currency's own, and two until it is known", async () => {
    renderInApp(<Places />, {
      ...SIGNED_IN,
      "/api/profile/": [200, { default_currency: "JPY" }],
      "/api/profile/currencies": [
        200,
        [
          { code: "INR", name: "Indian rupee", decimals: 2 },
          { code: "JPY", name: "Yen", decimals: 0 },
        ],
      ],
    });
    expect(await screen.findByText("2 places")).toBeInTheDocument();
    expect(await screen.findByText("0 places")).toBeInTheDocument();
  });
});
