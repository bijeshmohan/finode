import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { calledPaths, renderApp, SIGNED_IN } from "../../test/render";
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
  it("a sliding switch picks Income or Expense; each list has no notes, no figures and a line after it that adds one", async () => {
    renderApp("/categories", { ...SIGNED_IN, ...INR, "/api/views/categories": [200, categories()] });
    const income = await screen.findByRole("radio", { name: "Income" });
    expect(income).toHaveAttribute("aria-checked", "true");
    const [rent] = await screen.findAllByRole("button", { name: /Rent/ });
    if (!rent) throw new Error("no Rent");
    expect(rent).toHaveTextContent(/^Rent$/);
    expect(screen.getAllByRole("button", { name: /Food/ })[0]).toHaveTextContent(/^Food$/);
    expect(screen.queryByText(/%|Spent so far|₹/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /November|month/i })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add income category" })).toHaveAttribute(
      "href",
      "/categories/new?root=income&back=%2Fcategories",
    );
    expect(screen.queryByRole("link", { name: "Add expense category" })).not.toBeInTheDocument();
    // No explanation under the switch (the owner's choice, 2026-12-23).
    expect(screen.queryByText(/What money came in as/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "Expense" }));
    expect(await screen.findByRole("link", { name: "Add expense category" })).toHaveAttribute(
      "href",
      "/categories/new?root=expense&back=%2Fcategories%3Fkind%3Dexpense",
    );
    expect(screen.queryByRole("link", { name: "Add income category" })).not.toBeInTheDocument();
  });

  it("leads each category with its icon", async () => {
    renderApp("/categories", { ...SIGNED_IN, ...INR, "/api/views/categories": [200, categories()] });
    const icon = (await screen.findAllByRole("button", { name: /Food/ }))[0]?.querySelector("svg");
    expect(icon?.parentElement?.className).toMatch(/tile/);
  });

  it("a row opens its sheet: the icon, name and kind, then Edit and Delete (option B)", async () => {
    renderApp("/categories", { ...SIGNED_IN, "/api/views/categories": [200, categories()] });
    const [rent] = await screen.findAllByRole("button", { name: /Rent/ });
    if (!rent) throw new Error("no Rent");
    await userEvent.click(rent);
    const sheet = await screen.findByRole("dialog", { name: "Rent" });
    expect(within(sheet).getByRole("heading", { name: "Rent" })).toBeInTheDocument();
    expect(sheet).toHaveTextContent("Income");
    expect(within(sheet).queryByText("Note")).not.toBeInTheDocument();
    expect(within(sheet).getByRole("link", { name: "Edit" })).toHaveAttribute(
      "href",
      `/categories/${ids.rent}/edit?back=%2Fcategories`,
    );
    expect(within(sheet).getByRole("button", { name: "Delete" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Rent/ })).not.toBeInTheDocument();
  });

  it("Delete asks first, deletes and closes the sheet", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    const { fetch } = renderApp("/categories", {
      ...SIGNED_IN,
      "/api/views/categories": [200, categories()],
      [`/api/categories/${ids.rent}/delete`]: [200, { outcome: "closed" }],
    });
    await userEvent.click(await screen.findByRole("button", { name: /Rent/ }));
    await userEvent.click(
      within(await screen.findByRole("dialog", { name: "Rent" })).getByRole("button", { name: "Delete" }),
    );
    expect(confirm).toHaveBeenCalledWith(
      "Delete Rent? If there are entries, they stay in your history and reports, but it leaves your lists and pickers.",
    );
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain(`/api/categories/${ids.rent}/delete`);
    });
    expect(await screen.findByText("Category deleted")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Rent" })).not.toBeInTheDocument();
    });
  });

  it("Delete said no to sends nothing; a refusal stays in the sheet", async () => {
    vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    const { fetch } = renderApp("/categories", {
      ...SIGNED_IN,
      "/api/views/categories": [200, categories()],
      [`/api/categories/${ids.rent}/delete`]: [400, { detail: "Rent could not be deleted" }],
    });
    await userEvent.click(await screen.findByRole("button", { name: /Rent/ }));
    const sheet = await screen.findByRole("dialog", { name: "Rent" });
    await userEvent.click(within(sheet).getByRole("button", { name: "Delete" }));
    expect(calledPaths(fetch)).not.toContain(`/api/categories/${ids.rent}/delete`);
    await userEvent.click(within(sheet).getByRole("button", { name: "Delete" }));
    expect(await within(sheet).findByRole("alert")).toHaveTextContent("Rent could not be deleted");
  });

  it("the built-in Uncategorised has no Delete", async () => {
    renderApp("/categories", { ...SIGNED_IN, "/api/views/categories": [200, categories()] });
    await userEvent.click(await screen.findByRole("button", { name: /Uncategorised/ }));
    const sheet = await screen.findByRole("dialog", { name: "Uncategorised" });
    expect(within(sheet).getByRole("link", { name: "Edit" })).toBeInTheDocument();
    expect(within(sheet).queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
  });

  it("a category's page leads with its icon in the row's tile (option A)", async () => {
    renderApp(`/categories/${ids.food}`, {
      ...SIGNED_IN,
      ...INR,
      [`/api/views/categories/${ids.food}`]: [200, category()],
    });
    const heading = await screen.findByRole("heading", { level: 1, name: /Food/ });
    expect(heading.closest("header")?.querySelector("[data-icon-tile] svg[data-icon]")).not.toBeNull();
  });

  it("asks for the list the switch shows: Income first, Expense when the address says so", async () => {
    const asked: string[] = [];
    renderApp("/categories?kind=expense", {
      ...SIGNED_IN,
      "/api/views/categories": (url) => {
        asked.push(url.search);
        return [200, categories({ tab: "income" })];
      },
    });
    await screen.findAllByRole("button", { name: /Rent/ });
    expect(asked).toEqual(["?tab=expense"]);
    expect(screen.getByRole("radio", { name: "Expense" })).toHaveAttribute("aria-checked", "true");
  });
});

describe("a category's page", () => {
  const path = `/api/views/categories/${ids.food}`;

  it("an earning category shows what came in and nothing to assign", async () => {
    renderApp(`/categories/${ids.food}`, {
      ...SIGNED_IN,
      ...INR,
      [path]: [200, category({ name: "Salary", kind: "income", total: "5000.00", budget: null })],
    });
    expect(await screen.findByText("Earned in November")).toBeInTheDocument();
    expect(
      within(screen.getByRole("banner", { name: "Top bar" })).getByRole("link", { name: "Categories" }),
    ).toHaveAttribute("href", "/categories");
    expect(screen.queryByLabelText(/Assigned/)).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Fill or move money" })).not.toBeInTheDocument();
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
    const { router } = renderApp(`/categories/${ids.food}`, {
      ...SIGNED_IN,
      [path]: [200, category({ new_transaction_url: "/transactions/new?category=x&back=/categories/x" })],
    });
    await screen.findByRole("heading", { level: 1, name: "Food" });
    const tabs = screen.getByRole("navigation", { name: "Tab bar" });
    await userEvent.click(within(tabs).getByRole("button", { name: "New transaction" }));
    await userEvent.click(await screen.findByRole("button", { name: "Expense" }));
    await waitFor(() => {
      expect(`${router.state.location.pathname}${router.state.location.search}`).toBe(
        "/transactions/new?category=x&back=/categories/x&kind=expense",
      );
    });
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

  it("picks a colour for a category, or goes back to the icon's own", async () => {
    const { fetch } = renderApp(`/categories/${ids.food}/edit`, {
      ...SIGNED_IN,
      "/api/views/category-form": [
        200,
        categoryForm({ editing: true, name: "Food", icon: "shopping-cart", tint: "rose" }),
      ],
      [`/api/categories/${ids.food}`]: [200, { id: ids.food }],
    });
    const colours = await screen.findByRole("radiogroup", { name: "Colour" });
    expect(within(colours).getAllByRole("radio")).toHaveLength(9);
    expect(within(colours).getByRole("radio", { name: "Rose" })).toBeChecked();
    expect(within(colours).getByRole("radio", { name: "Automatic (Amber)" })).not.toBeChecked();
    await userEvent.click(within(colours).getByRole("radio", { name: "Automatic (Amber)" }));
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await sent(fetch, `/api/categories/${ids.food}`, "PATCH")).toEqual({ tint: null });
  });

  it("adds an expense category; there is no group to choose", async () => {
    const { fetch, router } = renderApp("/categories/new", {
      ...SIGNED_IN,
      "/api/views/category-form": [200, categoryForm()],
      "/api/categories/": [201, { id: ids.groceries }],
    });
    await userEvent.type(await screen.findByLabelText("Name"), "Groceries");
    // A name, an icon and a colour: no note (the owner's choice, 2026-12-24).
    expect(screen.queryByText(/note/i)).not.toBeInTheDocument();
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
      kind: "expense",
      icon: "shopping-cart",
      tint: null,
    });
    await waitFor(() => {
      expect(router.state.location.pathname + router.state.location.search).toBe("/categories");
    });
  });

  it("an edit opened from the sheet goes back to Categories, saved or not", async () => {
    const back = encodeURIComponent("/categories?tab=income");
    const { router } = renderApp(`/categories/${ids.food}/edit?back=${back}`, {
      ...SIGNED_IN,
      "/api/views/category-form": [
        200,
        categoryForm({ editing: true, kind: "income", name: "Salary", icon: "briefcase" }),
      ],
      [`/api/categories/${ids.food}`]: [200, { id: ids.food }],
      "/api/views/categories": [200, categories({ tab: "income" })],
    });
    await screen.findByLabelText("Name");
    expect(
      within(screen.getByRole("banner", { name: "Top bar" })).getByRole("link", { name: "Categories" }),
    ).toHaveAttribute("href", "/categories?tab=income");
    await userEvent.type(screen.getByLabelText("Name"), " (Acme)");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => {
      expect(router.state.location.pathname + router.state.location.search).toBe("/categories?tab=income");
    });
  });
});
