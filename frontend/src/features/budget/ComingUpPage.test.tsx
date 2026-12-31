import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { type Answers, renderApp, SIGNED_IN } from "../../test/render";
import type { ComingUpView } from "./queries";

const INR: Answers = { "/api/profile/": [200, { default_currency: "INR" }] };
const RENT = "00000000-0000-4000-8000-000000000201";
const ENTRY = "00000000-0000-4000-8000-000000000202";
const PAY = "00000000-0000-4000-8000-000000000203";

function coming(over: Partial<ComingUpView> = {}): ComingUpView {
  return {
    through: "2026-11-30",
    count: 3,
    total: "1600",
    days: [
      {
        date: "2026-11-14",
        total: "1600",
        rows: [
          {
            title: "Landlord",
            line: [
              { text: "Bank", joint: "", icon: "landmark" },
              { text: "Rent", joint: " · ", icon: null },
            ],
            amount: "1500",
            income: false,
            kind: "expense",
            icon: "tag",
            transaction_id: RENT,
          },
          {
            title: "Cab",
            line: [
              { text: "Bank", joint: "", icon: "landmark" },
              { text: "Taxi", joint: " · ", icon: null },
            ],
            amount: "100",
            income: false,
            kind: "expense",
            icon: "tag",
            transaction_id: ENTRY,
          },
        ],
      },
      {
        date: "2026-11-20",
        total: null,
        rows: [
          {
            title: "Work",
            line: [
              { text: "Bank", joint: "", icon: "landmark" },
              { text: "Salary", joint: " · ", icon: null },
            ],
            amount: "500",
            income: true,
            kind: "income",
            icon: "tag",
            transaction_id: PAY,
          },
        ],
      },
    ],
    ...over,
  };
}

function open(view: ComingUpView) {
  return renderApp("/budget/coming-up", { ...SIGNED_IN, ...INR, "/api/views/coming-up": [200, view] });
}

describe("Coming up", () => {
  it("says until when, what it comes to and how many", async () => {
    open(coming());
    expect(await screen.findByRole("heading", { level: 1, name: "Coming up" })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Envelopes" }).map((l) => l.getAttribute("href"))).toContain(
      "/envelopes",
    );
    expect(await screen.findByText("Until Mon, 30 Nov")).toBeInTheDocument();
    expect(screen.getByText("3 payments that touch your budget accounts")).toBeInTheDocument();
    expect(screen.getByTestId("coming-figure")).toHaveTextContent("₹1,600");
  });

  it("one payment reads in the singular, and no total means no figure", async () => {
    open(coming({ count: 1, total: null }));
    expect(await screen.findByText("1 payment that touches your budget accounts")).toBeInTheDocument();
    expect(screen.queryByTestId("coming-figure")).not.toBeInTheDocument();
  });

  it("lists the days with their totals and the rows with their links", async () => {
    open(coming());
    const first = (await screen.findByText("Sat, 14 Nov")).closest("section");
    if (!first) throw new Error("no day");
    expect(within(first).getByText("1,600")).toBeInTheDocument();
    const rent = within(first).getByRole("link", { name: /Landlord/ });
    expect(rent).toHaveAttribute("href", `/transactions/${RENT}/edit?back=/budget/coming-up`);
    // Two lines: the account (its type's icon beside it), then the category.
    expect(rent).toHaveTextContent("Bank · Rent");
    expect(rent.querySelector('[data-icon="landmark"]')).not.toBeNull();
    expect(within(first).getByRole("link", { name: /Cab/ })).toHaveAttribute(
      "href",
      `/transactions/${ENTRY}/edit?back=/budget/coming-up`,
    );
    const later = screen.getByText("Fri, 20 Nov").closest("section");
    if (!later) throw new Error("no day");
    const pay = within(later).getByRole("link", { name: /Work/ });
    expect(pay).toHaveTextContent("+ ₹500");
    expect(rent).toHaveTextContent("₹1,500");
    expect(pay).toHaveTextContent("Bank · Salary");
  });

  it("says when nothing is coming up", async () => {
    open(coming({ count: 0, total: null, days: [] }));
    expect(await screen.findByRole("heading", { name: "Nothing is coming up" })).toBeInTheDocument();
  });
});

describe("what is coming up with nothing more to say", () => {
  it("is only its name and amount", async () => {
    const view = coming();
    const row = view.days[0]?.rows[0];
    if (!row) throw new Error("no row");
    renderApp("/budget/coming-up", {
      ...SIGNED_IN,
      ...INR,
      "/api/views/coming-up": [
        200,
        { ...view, count: 1, days: [{ date: "2026-11-14", total: null, rows: [{ ...row, line: [] }] }] },
      ],
    });
    expect(await screen.findByText("Landlord")).toBeInTheDocument();
    expect(screen.queryByText("Bank")).not.toBeInTheDocument();
  });
});
