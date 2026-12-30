import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { pressEscape } from "../../test/escape";
import { type Answers, renderApp, SIGNED_IN } from "../../test/render";

const LIST = {
  month: "2026-11",
  is_current: true,
  months: [],
  rows: [],
  days: [],
  total: 0,
  summary: null,
  upcoming: [],
  upcoming_total: null,
  error: null,
  applied: [],
};
const OPTIONS = {
  accounts: [{ id: "a1", name: "HDFC", sub: "Cash" }],
  categories: [
    { id: "c1", name: "Food", sub: "Expense" },
    { id: "c2", name: "Salary", sub: null },
  ],
  merchants: ["Swiggy"],
};

async function openFilter(search = "", more: Answers = {}) {
  const applied = search.includes("category") ? [{ key: "category", label: "Category", name: "Food" }] : [];
  const app = renderApp(`/transactions${search}`, {
    ...SIGNED_IN,
    "/api/views/transactions": [200, { ...LIST, applied }],
    "/api/views/transaction-filters": [200, OPTIONS],
    "/api/tags/": [200, [{ tag: "goa-trip", uses: 1 }]],
    ...more,
  });
  await userEvent.click(await screen.findByRole("button", { name: /^Filter/ }));
  const sheet = within(await screen.findByRole("dialog"));
  return { ...app, sheet };
}

describe("the filter", () => {
  it.each([
    ["Account", "HDFC", "account=a1"],
    ["Category", "Food", "category=c1"],
    ["Merchant", "Swiggy", "merchant=Swiggy"],
    ["Tag", "goa-trip", "tag=goa-trip"],
  ])("by %s", async (label, name, query) => {
    const { router, sheet } = await openFilter();
    await userEvent.click(sheet.getByRole("button", { name: `${label}Any` }));
    await userEvent.click(await sheet.findByRole("button", { name: new RegExp(`^${name}`) }));
    expect(sheet.getByRole("button", { name: `${label}${name}` })).toBeInTheDocument();
    await userEvent.click(sheet.getByRole("button", { name: "Show transactions" }));
    await waitFor(() => {
      expect(router.state.location.search).toContain(query);
    });
  });

  it("a long list is searched by name", async () => {
    const { sheet } = await openFilter();
    await userEvent.click(sheet.getByRole("button", { name: "CategoryAny" }));
    await userEvent.type(await sheet.findByLabelText("Search category"), "sal");
    expect(sheet.getByRole("button", { name: "Salary" })).toBeInTheDocument();
    expect(sheet.queryByRole("button", { name: /^Food/ })).not.toBeInTheDocument();
    await userEvent.type(sheet.getByLabelText("Search category"), "x");
    expect(sheet.getByText("No match for “salx”.")).toBeInTheDocument();
    await userEvent.click(sheet.getByRole("button", { name: "‹ Filter" }));
    expect(sheet.getByRole("button", { name: "CategoryAny" })).toBeInTheDocument();
  });

  it("a choice is taken off again with Any", async () => {
    const { router, sheet } = await openFilter("?month=2026-11&category=c1");
    await userEvent.click(sheet.getByRole("button", { name: "CategoryFood" }));
    await userEvent.click(await sheet.findByRole("button", { name: "Any category" }));
    expect(sheet.getByRole("button", { name: "CategoryAny" })).toBeInTheDocument();
    await userEvent.click(sheet.getByRole("button", { name: "Show transactions" }));
    await waitFor(() => {
      expect(router.state.location.search).toBe("?month=2026-11");
    });
  });

  it("Clear all takes every filter off and keeps the month", async () => {
    const { router, sheet } = await openFilter("?month=2026-11&category=c1&tag=goa");
    await userEvent.click(sheet.getByRole("button", { name: "Clear all" }));
    await waitFor(() => {
      expect(router.state.location.search).toBe("?month=2026-11");
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("with nothing to choose from says why, with no search", async () => {
    const { sheet } = await openFilter("", {
      "/api/views/transaction-filters": [200, { accounts: [], categories: [], merchants: [] }],
      "/api/tags/": [500, {}],
    });
    await userEvent.click(sheet.getByRole("button", { name: "TagAny" }));
    expect(await sheet.findByText("No tags yet. A tag you add to a transaction shows here.")).toBeInTheDocument();
    expect(sheet.queryByRole("searchbox")).not.toBeInTheDocument();
    expect(sheet.queryByRole("button", { name: "Any tag" })).not.toBeInTheDocument();
  });

  it("closing it changes nothing", async () => {
    const { router, sheet } = await openFilter("", { "/api/views/transaction-filters": "never" });
    await userEvent.click(sheet.getByRole("button", { name: "AccountAny" }));
    expect(sheet.getByLabelText("Search account")).toBeInTheDocument();
    await pressEscape();
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(router.state.location.search).toBe("");
  });
});
