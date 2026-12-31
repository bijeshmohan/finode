import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { entry } from "../../test/accounts";
import { type Answers, calledPaths, renderApp, SIGNED_IN } from "../../test/render";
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
    const [rent] = await screen.findAllByRole("link", { name: /Rent/ });
    if (!rent) throw new Error("no Rent");
    expect(rent).toHaveTextContent(/^Rent$/);
    expect(screen.getAllByRole("link", { name: /Food/ })[0]).toHaveTextContent(/^Food$/);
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
    const icon = (await screen.findAllByRole("link", { name: /Food/ }))[0]?.querySelector("svg");
    expect(icon?.parentElement?.className).toMatch(/tile/);
  });

  it("a row leads to the category's own page and changes nothing itself (the owner's choice, 2026-12-24)", async () => {
    const { router } = renderApp("/categories?kind=expense", {
      ...SIGNED_IN,
      ...INR,
      "/api/views/categories": [200, categories()],
      [`/api/views/categories/${ids.food}`]: [200, category()],
    });
    await userEvent.click(await screen.findByRole("link", { name: /Food/ }));
    expect(router.state.location.pathname).toBe(`/categories/${ids.food}`);
    expect(await screen.findByRole("heading", { level: 1, name: /Food/ })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("More actions"));
    expect(screen.getByRole("link", { name: "Edit" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete category" })).toBeInTheDocument();
  });

  it("a category's page is a tag's list: its name, the month and what it came to, no card", async () => {
    renderApp(`/categories/${ids.food}`, {
      ...SIGNED_IN,
      ...INR,
      [`/api/views/categories/${ids.food}`]: [200, category({ entries: [entry("t1")] })],
    });
    const heading = await screen.findByRole("heading", { level: 1, name: /Food/ });
    expect(heading.closest("header")?.querySelector("[data-icon-tile]")).toBeNull();
    expect(screen.getByTestId("summary")).toHaveTextContent(/^November · 1 transaction · 350 spent$/);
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
    await screen.findAllByRole("link", { name: /Rent/ });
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
      [path]: [
        200,
        category({
          name: "Salary",
          kind: "income",
          total: "5000.00",
          budget: null,
          entries: [entry("t1", { title: "Pay" })],
        }),
      ],
    });
    expect(await screen.findByTestId("summary")).toHaveTextContent("1 transaction · 5,000 earned");
    expect(
      within(screen.getByRole("banner", { name: "Top bar" })).getByRole("link", { name: "Categories" }),
    ).toHaveAttribute("href", "/categories");
    expect(screen.queryByLabelText(/Assigned/)).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Fill or move money" })).not.toBeInTheDocument();
  });

  it("a category with nothing in the month says so", async () => {
    renderApp(`/categories/${ids.food}`, {
      ...SIGNED_IN,
      [path]: [200, category({ total: "0.00", month: "2026-10", is_current: false, nearest: "2026-08-12" })],
    });
    expect(await screen.findByRole("heading", { name: "Nothing in October" })).toBeInTheDocument();
    expect(screen.getByText("The last one before it was on 12 August.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to August" })).toHaveAttribute(
      "href",
      `/categories/${ids.food}?month=2026-08`,
    );
    expect(screen.getByTestId("summary")).toHaveTextContent(/^October$/);
  });

  it("a category never used says what will show there and offers the first entry, with no month to choose", async () => {
    renderApp(`/categories/${ids.food}`, {
      ...SIGNED_IN,
      [path]: [200, category({ total: "0.00", new_transaction_url: "/transactions/new?category=x" })],
    });
    expect(await screen.findByRole("heading", { name: "No transactions yet" })).toBeInTheDocument();
    expect(screen.getByText("What you spend on Food shows here, month by month.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Record an expense" })).toHaveAttribute(
      "href",
      "/transactions/new?category=x",
    );
    expect(screen.queryByRole("group", { name: "Months" })).not.toBeInTheDocument();
    expect(screen.queryByTestId("summary")).not.toBeInTheDocument();
  });

  it("an income category never used speaks of what is earned", async () => {
    renderApp(`/categories/${ids.food}`, {
      ...SIGNED_IN,
      [path]: [200, category({ name: "Salary", kind: "income", total: "0.00", new_transaction_url: "/x" })],
    });
    expect(await screen.findByText("What you earn as Salary shows here, month by month.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Record an income" })).toBeInTheDocument();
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
      expect(router.state.location.pathname + router.state.location.search).toBe("/categories?kind=expense");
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

describe("what else a category's page says", () => {
  const PATH = `/api/views/categories/${ids.food}`;
  const open = (over: Parameters<typeof category>[0], more: Answers = {}, search = "") =>
    renderApp(`/categories/${ids.food}${search}`, { ...SIGNED_IN, ...INR, [PATH]: [200, category(over)], ...more });
  const MONTHS = [
    { month: "2026-10", amount: "20.00" },
    { month: "2026-11", amount: "350.00" },
  ];

  it("another month is chosen by its bar, and the way back stays in the address", async () => {
    const { router, fetch } = open({ months: MONTHS, entries: [entry("t1")] }, {}, "?back=/tags");
    expect(await screen.findByRole("link", { name: "Back" })).toHaveAttribute("href", "/tags");
    await userEvent.click(screen.getByRole("button", { name: /^October 2026, / }));
    expect(router.state.location.search).toBe("?month=2026-10&back=%2Ftags");
    await waitFor(() => {
      expect(fetch.mock.calls.some(([r]) => r.url.includes("month=2026-10"))).toBe(true);
    });
  });

  it("without a way back the month is all the address has", async () => {
    const { router } = open({ months: MONTHS, entries: [entry("t1")] });
    await userEvent.click(await screen.findByRole("button", { name: /^October 2026, / }));
    expect(router.state.location.search).toBe("?month=2026-10");
  });

  it("an empty month keeps the way back on its way to the nearest", async () => {
    open({ months: MONTHS, nearest: "2026-10-03" }, {}, "?back=/tags");
    expect(await screen.findByRole("link", { name: "Go to October" })).toHaveAttribute(
      "href",
      `/categories/${ids.food}?month=2026-10&back=%2Ftags`,
    );
  });

  it.each([
    ["expense", "Spending with no category shows here, month by month."],
    ["income", "Income with no category shows here, month by month."],
  ] as const)("the built-in one for %s says what lands on it", async (kind, words) => {
    open({ built_in: true, kind });
    expect(await screen.findByText(words)).toBeInTheDocument();
    expect(screen.getByText("built in")).toBeInTheDocument();
  });

  it("an entry opens over the page", async () => {
    const { router } = open({ entries: [entry("t1")] }, { "/api/views/transactions/t1": "never" });
    await userEvent.click(await screen.findByRole("button", { name: /Swiggy/ }));
    expect(router.state.location.search).toContain("t1");
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });

  it("says when it could not be restored", async () => {
    open(
      { closed_on: "2026-11-05" },
      { [`/api/categories/${ids.food}/reopen`]: [409, { detail: "another is called Food!" }] },
    );
    expect(await screen.findByText(/^Closed on 05 Nov 2026\./)).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("More actions"));
    await userEvent.click(screen.getByRole("button", { name: "Restore category" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("another is called Food!");
  });

  it("deletes nothing unless confirmed, and says a refusal on the page", async () => {
    vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true);
    const path = `/api/categories/${ids.food}/delete`;
    const { fetch } = open({}, { [path]: [409, { detail: "not now!" }] });
    await userEvent.click(await screen.findByLabelText("More actions"));
    await userEvent.click(screen.getByRole("button", { name: "Delete category" }));
    expect(calledPaths(fetch)).not.toContain(path);
    await userEvent.click(screen.getByRole("button", { name: "Delete category" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("not now!");
  });
});

describe("the category form", () => {
  const FORM = "/api/views/category-form";
  const API = `/api/categories/${ids.food}`;
  const food = categoryForm({ editing: true, name: "Food", icon: "utensils" });
  const open = (path: string, more: Answers) => renderApp(path, { ...SIGNED_IN, ...INR, ...more });

  it("asks for the kind the address names", async () => {
    const { fetch } = open("/categories/new?root=income", { [FORM]: [200, categoryForm({ kind: "income" })] });
    expect(await screen.findByPlaceholderText("e.g. Salary")).toBeInTheDocument();
    expect(fetch.mock.calls.some(([r]) => r.url.includes("root=income"))).toBe(true);
    expect(screen.getAllByRole("link", { name: "Categories" }).map((a) => a.getAttribute("href"))).toContain(
      "/categories",
    );
  });

  it("with nothing changed sends nothing and goes back where it came from, by its name", async () => {
    const { fetch, router } = open(`/categories/${ids.food}/edit?back=/categories/${ids.food}`, {
      [FORM]: [200, food],
    });
    expect(await screen.findByRole("link", { name: "Food" })).toHaveAttribute("href", `/categories/${ids.food}`);
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/categories/${ids.food}`);
    });
    expect(fetch.mock.calls.some(([r]) => r.method === "PATCH")).toBe(false);
  });

  it("a refusal is said on the form", async () => {
    open(`/categories/${ids.food}/edit`, { [FORM]: [200, food], [API]: [409, { detail: "another is called Rent!" }] });
    await userEvent.clear(await screen.findByLabelText("Name"));
    await userEvent.type(screen.getByLabelText("Name"), "Rent");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("another is called Rent!");
  });

  it("deletes after asking, and goes to the list", async () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true);
    const { fetch, router } = open(`/categories/${ids.food}/edit`, {
      [FORM]: [200, food],
      [`${API}/delete`]: [200, {}],
      "/api/views/categories": [200, categories()],
    });
    const button = await screen.findByRole("button", { name: "Delete category" });
    await userEvent.click(button);
    expect(ask).toHaveBeenCalledWith("Delete category 'Food'?");
    expect(calledPaths(fetch)).not.toContain(`${API}/delete`);
    await userEvent.click(button);
    expect(await screen.findByText("Category deleted")).toBeInTheDocument();
    expect(router.state.location.pathname + router.state.location.search).toBe("/categories?kind=expense");
  });

  it("says why it could not be deleted", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    open(`/categories/${ids.food}/edit`, { [FORM]: [200, food], [`${API}/delete`]: [409, { detail: "not now!" }] });
    await userEvent.click(await screen.findByRole("button", { name: "Delete category" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("not now!");
  });
});

describe("a list of categories with none in it", () => {
  it.each([
    ["income", "Say where money comes from, such as Salary."],
    ["expense", "Say what money went on, such as Food."],
  ] as const)("says what %s categories are for", async (kind, words) => {
    const { router } = renderApp(`/categories?kind=${kind}`, {
      ...SIGNED_IN,
      "/api/views/categories": [200, categories({ tab: kind, rows: [] })],
    });
    expect(await screen.findByRole("heading", { name: `No ${kind} categories` })).toBeInTheDocument();
    expect(screen.getByText(words)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "Income" }));
    expect(router.state.location.search).toBe("");
  });
});
