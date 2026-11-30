import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { calledPaths, renderApp, SIGNED_IN, figureText } from "../../test/render";
import { categories, category, categoryForm, ids } from "./fixtures";

const INR = { "/api/profile/": [200, { default_currency: "INR" }] as [number, unknown] };

async function sent(fetch: ReturnType<typeof renderApp>["fetch"], path: string, method: string) {
  await waitFor(() => {
    expect(fetch.mock.calls.some(([r]) => new URL(r.url).pathname === path && r.method === method)).toBe(true);
  });
  const call = fetch.mock.calls.find(([r]) => new URL(r.url).pathname === path && r.method === method);
  if (!call) throw new Error("nothing sent");
  return (await call[0].clone().json()) as Record<string, unknown>;
}

describe("the Categories page", () => {
  it("lists the categories with their note and no figures; the + by the title adds one", async () => {
    renderApp("/categories", { ...SIGNED_IN, ...INR, "/api/views/categories": [200, categories()] });
    const rent = await screen.findByRole("link", { name: /Rent/ });
    expect(rent).toHaveTextContent("Flat in Indiranagar, paid on the 5th");
    expect(rent).toHaveAttribute("href", `/categories/${ids.rent}?back=%2Fcategories`);
    expect(screen.getByRole("link", { name: /Food/ })).toHaveTextContent(/^Food$/);
    expect(screen.queryByText(/%|Spent so far|₹/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /November|month/i })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add category" })).toHaveAttribute("href", "/categories/new?root=expense");
  });

  it("leads each category with its icon", async () => {
    renderApp("/categories", { ...SIGNED_IN, ...INR, "/api/views/categories": [200, categories()] });
    const icon = (await screen.findByRole("link", { name: /Food/ })).querySelector("svg");
    expect(icon?.parentElement?.className).toMatch(/tile/);
  });

  it("a category's page shows its icon beside its name", async () => {
    renderApp(`/categories/${ids.food}`, {
      ...SIGNED_IN,
      ...INR,
      [`/api/views/categories/${ids.food}`]: [200, category()],
    });
    const heading = await screen.findByRole("heading", { level: 1, name: /Food/ });
    expect(heading.parentElement?.querySelector("svg")).not.toBeNull();
  });

  it("the tab lives in the address, and a row comes back to it", async () => {
    const asked: string[] = [];
    const { router } = renderApp("/categories?tab=income", {
      ...SIGNED_IN,
      "/api/views/categories": (url) => {
        asked.push(url.search);
        return [200, categories({ tab: "income" })];
      },
    });
    expect(await screen.findByRole("link", { name: /Rent/ })).toHaveAttribute(
      "href",
      `/categories/${ids.rent}?back=%2Fcategories%3Ftab%3Dincome`,
    );
    expect(asked[0]).toBe("?tab=income");
    expect(screen.getByRole("link", { name: "Add category" })).toHaveAttribute("href", "/categories/new?root=income");
    await userEvent.click(screen.getByRole("radio", { name: "Spending" }));
    await waitFor(() => {
      expect(router.state.location.search).toBe("?tab=expense");
    });
  });
});

function budgetOf() {
  const { budget } = category();
  if (!budget) throw new Error("the fixture has a budget");
  return budget;
}

describe("a category's page", () => {
  const path = `/api/views/categories/${ids.food}`;
  const assign = `/api/budget/categories/${ids.food}`;

  it("a spending category shows what is left, its bar and what was spent of what there was", async () => {
    renderApp(`/categories/${ids.food}`, { ...SIGNED_IN, ...INR, [path]: [200, category()] });
    expect(await screen.findByText("Left in November")).toBeInTheDocument();
    expect(screen.getByText(figureText("₹150.00"))).toBeInTheDocument();
    expect(screen.getByTestId("budget-spent")).toHaveTextContent("350.00 spent of 500.00");
    expect(screen.getByTestId("budget-bar").querySelector("i")).toHaveStyle({ width: "70%" });
    expect(screen.getByLabelText("Assigned in November")).toHaveValue("500.00");
  });

  it("Save sends the month's amount and stays on the page", async () => {
    let saved = false;
    const { fetch, router } = renderApp(`/categories/${ids.food}?month=2026-11`, {
      ...SIGNED_IN,
      ...INR,
      // The page reads the new amount back after saving: the form stays the one that sent it, so the toast shows.
      [path]: () => [200, saved ? category({ budget: { ...budgetOf(), assigned: "800.00" } }) : category()],
      [assign]: () => {
        saved = true;
        return [200, {}];
      },
    });
    const field = await screen.findByLabelText("Assigned in November");
    await userEvent.clear(field);
    await userEvent.type(field, "800");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await sent(fetch, assign, "PUT")).toEqual({ month: "2026-11-01", amount: "800.00" });
    expect(await screen.findByText("Budget saved")).toBeInTheDocument();
    expect(fetch.mock.calls.filter(([r]) => new URL(r.url).pathname === path)).toHaveLength(2);
    expect(router.state.location.pathname).toBe(`/categories/${ids.food}`);
  });

  it("a budget below zero (money moved out) opens as it is, and Save keeps it", async () => {
    const budget = {
      assigned: "-100.00",
      activity: "0.00",
      available: "-100.00",
      overspent_last_month: "0.00",
      of: "0.00",
      percent: 100,
      over: true,
    };
    const { fetch } = renderApp(`/categories/${ids.food}`, {
      ...SIGNED_IN,
      ...INR,
      [path]: [200, category({ budget })],
      [assign]: [200, {}],
    });
    expect(await screen.findByLabelText("Assigned in November")).toHaveValue("-100.00");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await sent(fetch, assign, "PUT")).toEqual({ month: "2026-11-01", amount: "-100.00" });
  });

  it("a refusal stays on the page, and Move money comes back here", async () => {
    renderApp(`/categories/${ids.food}?month=2026-11`, {
      ...SIGNED_IN,
      ...INR,
      [path]: [200, category()],
      [assign]: [400, { detail: "too many decimals for INR" }],
    });
    await userEvent.click(await screen.findByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("too many decimals for INR");
    const back = encodeURIComponent(`/categories/${ids.food}?month=2026-11`);
    expect(screen.getByRole("link", { name: "Move money" })).toHaveAttribute(
      "href",
      `/budget/move?month=2026-11&source=${ids.food}&back=${back}`,
    );
  });

  it("opened from Budgets it goes back there; otherwise to Categories", async () => {
    renderApp(`/categories/${ids.food}?month=2026-12&back=${encodeURIComponent("/budget?month=2026-12")}`, {
      ...SIGNED_IN,
      [path]: [200, category({ month: "2026-12", is_current: false })],
    });
    await screen.findByRole("heading", { level: 1, name: "Food" });
    expect(within(screen.getByRole("main")).getByRole("link", { name: "Budgets" })).toHaveAttribute(
      "href",
      "/budget?month=2026-12",
    );
  });

  it("an earning category shows what came in and nothing to assign", async () => {
    renderApp(`/categories/${ids.food}`, {
      ...SIGNED_IN,
      ...INR,
      [path]: [200, category({ name: "Salary", kind: "earning", total: "5000.00", budget: null })],
    });
    expect(await screen.findByText("Earned in November")).toBeInTheDocument();
    expect(within(screen.getByRole("main")).getByRole("link", { name: "Categories" })).toHaveAttribute(
      "href",
      "/categories?tab=income",
    );
    expect(screen.queryByLabelText(/Assigned/)).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Move money" })).not.toBeInTheDocument();
  });

  it("a category with nothing in the month says so", async () => {
    renderApp(`/categories/${ids.food}`, {
      ...SIGNED_IN,
      [path]: [200, category({ total: "0.00", month: "2026-10", is_current: false })],
    });
    expect(await screen.findByText("Nothing in October.")).toBeInTheDocument();
  });

  it("delete asks first and goes back to the Categories page", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    const { router } = renderApp(`/categories/${ids.food}`, {
      ...SIGNED_IN,
      [path]: [200, category()],
      [`/api/categories/${ids.food}/delete`]: [200, { deleted: true }],
      "/api/views/categories": [200, categories()],
    });
    await userEvent.click(await screen.findByLabelText("More actions"));
    await userEvent.click(screen.getByRole("button", { name: "Delete category" }));
    expect(confirm).toHaveBeenCalledWith(
      "Delete Food? If there are entries, they stay in your history and reports, but it leaves your lists and pickers.",
    );
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/categories");
    });
  });

  it("deleting an unused category does not ask for its page again", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    let deleted = false;
    let asked = 0;
    const { router } = renderApp(`/categories/${ids.food}`, {
      ...SIGNED_IN,
      [path]: () => {
        asked += 1;
        return deleted ? [404, { detail: "category not found" }] : [200, category()];
      },
      [`/api/categories/${ids.food}/delete`]: () => {
        deleted = true;
        return [200, { outcome: "deleted" }];
      },
      "/api/views/categories": [200, categories()],
    });
    await userEvent.click(await screen.findByLabelText("More actions"));
    await userEvent.click(screen.getByRole("button", { name: "Delete category" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/categories");
    });
    expect(asked).toBe(1);
  });

  it("the + starts an entry for the category as the server says", async () => {
    renderApp(`/categories/${ids.food}`, {
      ...SIGNED_IN,
      [path]: [200, category({ new_transaction_url: "/transactions/new?category=x&back=/categories/x" })],
    });
    await screen.findByRole("heading", { level: 1, name: "Food" });
    const tabs = screen.getByRole("navigation", { name: "Tab bar" });
    expect(within(tabs).getByRole("link", { name: "New transaction" })).toHaveAttribute(
      "href",
      "/transactions/new?category=x&back=/categories/x",
    );
  });

  it("a deleted category can be restored", async () => {
    const { fetch } = renderApp(`/categories/${ids.food}`, {
      ...SIGNED_IN,
      [path]: [200, category({ closed_on: "2026-11-02", can_delete: false })],
      [`/api/categories/${ids.food}/reopen`]: [200, {}],
    });
    expect(await screen.findByText(/Closed on 02 Nov 2026/)).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("More actions"));
    await userEvent.click(screen.getByRole("button", { name: "Restore category" }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain(`/api/categories/${ids.food}/reopen`);
    });
    expect(await screen.findByText("Category restored")).toBeInTheDocument();
  });
});

describe("the category form", () => {
  it("changes a category's icon and sends only that", async () => {
    const { fetch } = renderApp(`/categories/${ids.food}/edit`, {
      ...SIGNED_IN,
      "/api/views/category-form": [200, categoryForm({ editing: true, name: "Food", icon: "utensils" })],
      [`/api/categories/${ids.food}`]: [200, { id: ids.food }],
    });
    await userEvent.click(await screen.findByRole("button", { name: /utensils.*Change/ }));
    await userEvent.click(
      within(await screen.findByRole("dialog", { name: "Icon" })).getByRole("button", { name: "pizza" }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await sent(fetch, `/api/categories/${ids.food}`, "PATCH")).toEqual({ icon: "pizza" });
  });

  it("the built-in Uncategorised offers no icon to choose", async () => {
    renderApp(`/categories/${ids.food}/edit`, {
      ...SIGNED_IN,
      "/api/views/category-form": [
        200,
        categoryForm({ editing: true, name: "Uncategorised", icon: "circle-dashed", icon_fixed: true }),
      ],
    });
    expect(await screen.findByLabelText("Name")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Change|Choose an icon/ })).not.toBeInTheDocument();
  });

  it("adds a category; there is no group to choose", async () => {
    const { fetch, router } = renderApp("/categories/new", {
      ...SIGNED_IN,
      "/api/views/category-form": [200, categoryForm()],
      "/api/categories/": [201, { id: ids.groceries }],
    });
    await userEvent.type(await screen.findByLabelText("Name"), "Groceries");
    expect(screen.queryByRole("button", { name: /^Under/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add category" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose an icon");
    expect(calledPaths(fetch)).not.toContain("/api/categories/");
    await userEvent.click(screen.getByRole("button", { name: /Choose an icon/ }));
    await userEvent.click(
      within(await screen.findByRole("dialog", { name: "Icon" })).getByRole("button", { name: "shopping cart" }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Add category" }));
    expect(await sent(fetch, "/api/categories/", "POST")).toEqual({
      name: "Groceries",
      kind: "spending",
      icon: "shopping-cart",
      details: null,
    });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/categories/${ids.groceries}`);
    });
  });
});
