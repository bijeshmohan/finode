import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { type Answers, renderApp, SIGNED_IN } from "../../test/render";
import { row } from "../../test/transactions";

const INR: Answers = { "/api/profile/": [200, { default_currency: "INR" }] };
const A = "00000000-0000-4000-8000-0000000000a1";
const B = "00000000-0000-4000-8000-0000000000a2";

const open = (entries: object[]) =>
  renderApp("/envelopes/to-sort", {
    ...SIGNED_IN,
    ...INR,
    "/api/views/to-sort": [200, { entries }],
    [`/api/views/transactions/${A}`]: "never",
  });

describe("To sort", () => {
  it("says what each entry still needs, and a row opens the entry", async () => {
    const { router } = open([
      { row: row({ id: A, title: "Big Bazaar", amount: "900" }), envelope_left: "400", category_left: "0" },
      { row: row({ id: B, title: "Salary", amount: "5000" }), envelope_left: "0", category_left: "5000" },
    ]);
    const bazaar = await screen.findByRole("button", { name: /Big Bazaar/ });
    expect(await within(bazaar).findByText("Envelope · ₹400")).toBeInTheDocument();
    expect(within(bazaar).queryByText(/^Category/)).not.toBeInTheDocument();
    const salary = screen.getByRole("button", { name: /Salary/ });
    expect(within(salary).getByText("Category · ₹5,000")).toBeInTheDocument();
    expect(within(salary).queryByText(/^Envelope/)).not.toBeInTheDocument();
    expect(screen.getByText(/What each entry still needs/)).toBeInTheDocument();
    await userEvent.click(bazaar);
    expect(router.state.location.search).toContain(A);
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });

  it("with nothing left says so, and explains no list", async () => {
    open([]);
    expect(await screen.findByRole("heading", { name: "Everything is sorted" })).toBeInTheDocument();
    expect(screen.queryByText(/What each entry still needs/)).not.toBeInTheDocument();
  });
});
