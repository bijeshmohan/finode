import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { details } from "../../test/transactions";

import { renderApp, SIGNED_IN } from "../../test/render";
import { scrolling } from "../../test/scroll";
import { row } from "../../test/transactions";
import type { TransactionsView } from "../../components/entries/queries";

function page(overrides: Partial<TransactionsView> = {}): TransactionsView {
  return {
    month: "2026-11",
    is_current: true,
    months: [],
    rows: [row()],
    days: [],
    total: 1,
    summary: null,
    upcoming: [],
    upcoming_total: null,
    error: null,
    applied: [],
    ...overrides,
  };
}

describe("the Transactions page", () => {
  it("says how many entries the month has", async () => {
    renderApp("/transactions", { ...SIGNED_IN, "/api/views/transactions": [200, page({ total: 3 })] });
    await waitFor(() => {
      expect(screen.getByTestId("summary")).toHaveTextContent(/^November · 3 transactions$/);
    });
  });

  it("with a filter, says what the matches come to and offers to remove it", async () => {
    const { router } = renderApp("/transactions?month=2026-11&category=c1", {
      ...SIGNED_IN,
      "/api/views/transactions": [
        200,
        page({
          summary: { count: 2, total: "50", word: "spent" },
          applied: [{ key: "category", label: "Category", name: "Food" }],
        }),
      ],
    });
    await waitFor(() => {
      expect(screen.getByTestId("summary")).toHaveTextContent("2 transactions · 50 spent");
    });
    expect(screen.getByRole("button", { name: "Filter · 1" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("link", { name: "Remove the category filter" }));
    expect(router.state.location.search).toBe("?month=2026-11");
  });

  it("scrolling to the end adds the next page under the list", async () => {
    const scroll = scrolling();
    renderApp("/transactions", {
      ...SIGNED_IN,
      "/api/views/transactions": (url) =>
        url.searchParams.get("offset") === "1"
          ? [200, page({ rows: [row({ id: "b", title: "Zomato", date: "2026-11-12" })], total: 2 })]
          : [200, page({ rows: [row({ id: "a", title: "Swiggy" })], total: 2 })],
    });
    expect(await screen.findByText("Swiggy")).toBeInTheDocument();
    expect(screen.queryByText("Zomato")).not.toBeInTheDocument();
    await waitFor(() => {
      expect(scroll.watching()).toBe(true);
    });
    scroll.reachEnd();
    expect(await screen.findByText("Zomato")).toBeInTheDocument();
    expect(screen.getByText("Swiggy")).toBeInTheDocument();
    expect(screen.getByText("That is all of November · 2 transactions")).toBeInTheDocument();
  });

  it("with nothing recorded at all offers to record a transaction", async () => {
    renderApp("/transactions", { ...SIGNED_IN, "/api/views/transactions": [200, page({ rows: [], total: 0 })] });
    expect(await screen.findByRole("heading", { name: "No transactions yet" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Record a transaction" })).toHaveAttribute("href", "/transactions/new");
  });

  it.each([
    ["2026-11", "2026-10-25", "Nothing in November", "Your last transaction was on 25 October.", "October", "2026-10"],
    [
      "2026-08",
      "2025-12-02",
      "Nothing in August",
      "The last one before it was on 2 December 2025.",
      "December 2025",
      "2025-12",
    ],
    ["2026-01", "2026-03-09", "Nothing in January", "Your first transaction was on 9 March.", "March", "2026-03"],
  ])(
    "a month with nothing in it (%s) leads to where there is something",
    async (month, nearest, title, says, name, to) => {
      renderApp(`/transactions?month=${month}`, {
        ...SIGNED_IN,
        "/api/views/transactions": [200, page({ month, rows: [], total: 0, nearest })],
      });
      expect(await screen.findByRole("heading", { name: title })).toBeInTheDocument();
      expect(screen.getByText(says)).toBeInTheDocument();
      expect(screen.getByRole("link", { name: `Go to ${name}` })).toHaveAttribute("href", `/transactions?month=${to}`);
    },
  );

  it("a filter that finds nothing is named, and can be taken off", async () => {
    const applied = [{ key: "merchant" as const, label: "Merchant", name: "DMart" }];
    renderApp("/transactions?merchant=DMart", {
      ...SIGNED_IN,
      "/api/views/transactions": [200, page({ rows: [], total: 0, applied })],
    });
    expect(await screen.findByRole("heading", { name: "No DMart in November" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Clear filter" })).toHaveAttribute("href", "/transactions?month=2026-11");
  });

  it("a tag's quiet month leads to where the tag was used, and stays on the tag", async () => {
    const applied = [{ key: "tag" as const, label: "Tag", name: "goa-trip" }];
    renderApp("/transactions?tag=goa-trip", {
      ...SIGNED_IN,
      "/api/views/transactions": [200, page({ rows: [], total: 0, applied, nearest: "2026-10-25" })],
    });
    expect(await screen.findByRole("heading", { name: "Nothing in November" })).toBeInTheDocument();
    expect(screen.getByText("The last goa-trip transaction was on 25 October.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to October" })).toHaveAttribute(
      "href",
      "/transactions?month=2026-10&tag=goa-trip",
    );
  });

  it("a search that finds nothing says so", async () => {
    renderApp("/transactions?q=zzz", { ...SIGNED_IN, "/api/views/transactions": [200, page({ rows: [], total: 0 })] });
    expect(await screen.findByRole("heading", { name: "Nothing matches in November" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Clear filter" })).toHaveAttribute("href", "/transactions?month=2026-11");
  });

  it("what is dated ahead waits in its own card", async () => {
    renderApp("/transactions", {
      ...SIGNED_IN,
      "/api/views/transactions": [
        200,
        page({
          upcoming: [
            {
              id: "u1",
              date: "2026-11-20",
              title: "Rent",
              line: [{ text: "Bank", joint: "", icon: "landmark" }],
              amount: "900",
              income: false,
              kind: "expense",
              icon: "tag",
            },
            {
              id: "u2",
              date: "2026-11-25",
              title: "Gym",
              line: [{ text: "Card", joint: "", icon: "credit-card" }],
              amount: "50",
              income: false,
              kind: "expense",
              icon: "tag",
            },
          ],
          upcoming_total: "950",
        }),
      ],
    });
    expect(await screen.findByText("2 upcoming")).toBeInTheDocument();
    expect(screen.getByText("· 950 in all")).toBeInTheDocument();
  });

  it("a filter that does not parse is said above the list", async () => {
    renderApp("/transactions?account=nope", {
      ...SIGNED_IN,
      "/api/views/transactions": [
        200,
        page({ rows: [], total: 0, error: "Invalid filter: badly formed hexadecimal UUID string" }),
      ],
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid filter");
  });

  it("closing a sheet leaves no dead step in the history: Back goes where it went before", async () => {
    const { router } = renderApp("/transactions", {
      ...SIGNED_IN,
      "/api/views/transactions": [200, page()],
      [`/api/views/transactions/${row().id}`]: [200, details()],
    });
    await userEvent.click(await screen.findByRole("button", { name: /Swiggy/ }));
    await waitFor(() => {
      expect(router.state.location.search).toContain("open=");
    });
    // Escape, as a browser sends it to a modal dialog (jsdom does not; the browser tests press the real key).
    fireEvent(
      await screen.findByRole("dialog", { name: "Transaction details" }),
      new Event("cancel", { cancelable: true }),
    );
    await waitFor(() => {
      expect(router.state.location.search).not.toContain("open=");
    });
    expect(router.state.historyAction).toBe("POP");
  });

  it("a list that cannot be loaded says so and offers to try again", async () => {
    renderApp("/transactions", { ...SIGNED_IN, "/api/views/transactions": [500, { detail: "boom" }] });
    expect(await screen.findByRole("alert")).toHaveTextContent("boom");
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(screen.queryByText("No transactions")).not.toBeInTheDocument();
  });

  it("while another month loads, the filters and the line above the list stay", async () => {
    const { router } = renderApp("/transactions?month=2026-11&category=c1", {
      ...SIGNED_IN,
      "/api/views/transactions": (url) =>
        url.searchParams.get("month") === "2026-10"
          ? "never"
          : [
              200,
              page({
                summary: { count: 2, total: "50", word: "spent" },
                applied: [{ key: "category", label: "Category", name: "Food" }],
                months: [
                  { month: "2026-10", amount: "20" },
                  { month: "2026-11", amount: "50" },
                ],
              }),
            ],
    });
    await screen.findByRole("button", { name: "Filter · 1" });
    await userEvent.click(screen.getByRole("button", { name: /^October 2026, / }));
    await userEvent.click(screen.getByRole("button", { name: "Filter · 1" }));
    await userEvent.click(screen.getByRole("button", { name: "Show transactions" }));
    expect(router.state.location.search).toContain("category=c1");
  });
});

describe("nothing that matches", () => {
  const applied: TransactionsView["applied"] = [
    { key: "category", label: "Category", name: "Food" },
    { key: "tag", label: "Tag", name: "goa" },
  ];
  const open = (over: Partial<TransactionsView>, search: string) =>
    renderApp(`/transactions?month=2026-11${search}`, {
      ...SIGNED_IN,
      "/api/views/transactions": [200, page({ rows: [], total: 0, ...over })],
    });

  it("under several filters offers to clear them all, and says whether another month has some", async () => {
    open({ applied, months: [{ month: "2026-10", amount: "20.00" }] }, "&category=c1&tag=goa");
    expect(await screen.findByRole("heading", { name: "Nothing matches in November" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Clear filters" })).toHaveAttribute("href", "/transactions?month=2026-11");
    expect(screen.getByText("Choose another month, or take the filters off.")).toBeInTheDocument();
  });

  it("what matches only ahead of today is open at once", async () => {
    open(
      { applied: applied.slice(0, 1), upcoming: [{ ...row({ title: "Rent", date: "2026-11-20" }), income: false }] },
      "&category=c1",
    );
    expect(await screen.findByText("Rent")).toBeVisible();
  });
});
