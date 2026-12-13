import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { type Answers, renderApp, SIGNED_IN } from "../../test/render";
import { row } from "../transactions/fixtures";
import { budget } from "./fixtures";

const NONE_COMING = {
  "/api/budget/coming-up": [200, { through: "2026-11-30", count: 0, total: null, items: [] }],
} as Answers;
const FOOD = "11111111-1111-4111-8111-111111111111";
const FUEL = "22222222-2222-4222-8222-222222222222";

function sheet(ids: string[]) {
  return {
    summary: { count: ids.length, spent: "486.00", earned: "0.00" },
    entries: ids.map((id) => ({
      row: row({ id, title: "Swiggy" }),
      kind: "spending",
      amount: "486.00",
      suggested: [FOOD],
    })),
    categories: [
      { id: FOOD, name: "Food", kind: "spending", icon: "utensils", tint: null },
      { id: FUEL, name: "Fuel", kind: "spending", icon: "fuel", tint: null },
      { id: "33333333-3333-4333-8333-333333333333", name: "Salary", kind: "earning", icon: "briefcase", tint: null },
    ],
  };
}

describe("entries saved without a category", () => {
  it("show no card while nothing waits", async () => {
    renderApp("/budget", { ...SIGNED_IN, ...NONE_COMING, "/api/views/budget": [200, budget()] });
    await screen.findByText("Ready to assign");
    expect(screen.queryByText(/to categorise/)).toBeNull();
  });

  it("are filed one tap at a time from the card, the payee's category first", async () => {
    const view = budget({ to_categorise: { count: 2, spent: "972.00", earned: "0.00" } });
    const { fetch } = renderApp("/budget", {
      ...SIGNED_IN,
      ...NONE_COMING,
      "/api/views/budget": [200, view],
      "/api/views/to-categorise": [200, sheet(["t1", "t2"])],
      "/api/transactions/t1/categorise": [200, { count: 1, spent: "486.00", earned: "0.00" }],
    });
    await userEvent.click(await screen.findByRole("button", { name: /2 entries to categorise/ }));
    expect(await screen.findByText("Swiggy usually goes to Food")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Salary" })).toBeNull(); // only categories of its kind
    expect(screen.getByText("1 of 2")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Food" }));
    await waitFor(() => {
      expect(screen.getByText("2 of 2")).toBeInTheDocument();
    });
    const call = fetch.mock.calls.find(([r]) => new URL(r.url).pathname === "/api/transactions/t1/categorise");
    expect(await call?.[0].clone().json()).toEqual({ category_id: FOOD });
  });
});
