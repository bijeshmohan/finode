import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { account, ids } from "../test/accounts";
import { renderApp, SIGNED_IN } from "../test/render";

describe("the layout", () => {
  it("has a tab bar with the four pages and the plus button", async () => {
    renderApp("/");
    const tabs = await screen.findByRole("navigation", { name: "Tab bar" });
    // The owner's order (2026-12-23); Home is put off for the first release.
    const names = within(tabs)
      .getAllByRole("link")
      .map((link) => link.textContent);
    expect(names).toEqual(["Envelopes", "Accounts", "Categories", "Tags"]);
    expect(within(tabs).getByRole("button", { name: "New transaction" })).toBeInTheDocument();
  });

  it("has a sidebar with every page for wide screens", async () => {
    renderApp("/");
    const side = await screen.findByRole("navigation", { name: "Sidebar" });
    const names = within(side)
      .getAllByRole("link")
      .map((link) => link.textContent);
    expect(names).toEqual(["Envelopes", "Accounts", "Categories", "Tags", "Transactions", "Contacts", "Settings"]);
  });

  it("opens on Envelopes", async () => {
    const { router } = renderApp("/");
    const tabs = await screen.findByRole("navigation", { name: "Tab bar" });
    await waitFor(() => {
      expect(within(tabs).getByRole("link", { name: "Envelopes" })).toHaveAttribute("aria-current", "page");
    });
    expect(router.state.location.pathname).toBe("/envelopes");
  });

  it("marks the current page", async () => {
    renderApp("/accounts");
    const tabs = await screen.findByRole("navigation", { name: "Tab bar" });
    expect(within(tabs).getByRole("link", { name: "Accounts" })).toHaveAttribute("aria-current", "page");
    expect(within(tabs).getByRole("link", { name: "Envelopes" })).not.toHaveAttribute("aria-current");
  });
});

describe("the plus", () => {
  it("opens the form at once, with nothing asked first", async () => {
    const { router } = renderApp("/accounts");
    const tabs = await screen.findByRole("navigation", { name: "Tab bar" });
    await userEvent.click(within(tabs).getByRole("button", { name: "New transaction" }));
    await waitFor(() => {
      expect(`${router.state.location.pathname}${router.state.location.search}`).toBe("/transactions/new");
    });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("on an account's page starts an entry for that account and comes back to it", async () => {
    const { router } = renderApp(`/accounts/${ids.hdfc}`, {
      ...SIGNED_IN,
      [`/api/views/accounts/${ids.hdfc}`]: [200, account()],
    });
    await screen.findByRole("heading", { level: 1, name: "HDFC" });
    const tabs = screen.getByRole("navigation", { name: "Tab bar" });
    await userEvent.click(within(tabs).getByRole("button", { name: "New transaction" }));
    await waitFor(() => {
      expect(`${router.state.location.pathname}${router.state.location.search}`).toBe(
        `/transactions/new?account=${ids.hdfc}&back=/accounts/${ids.hdfc}`,
      );
    });
  });
});

/** Where the + goes from the page on screen. */
async function plusGoesTo(router: ReturnType<typeof renderApp>["router"]) {
  const tabs = screen.getByRole("navigation", { name: "Tab bar" });
  await userEvent.click(within(tabs).getByRole("button", { name: "New transaction" }));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe("/transactions/new");
  });
  return Object.fromEntries(new URLSearchParams(router.state.location.search));
}

describe("the plus on an envelope's page", () => {
  const FOOD = "11111111-1111-4111-8111-111111111111";
  const open = async (over: object = {}) => {
    const { router } = renderApp(`/envelopes/${FOOD}`, {
      ...SIGNED_IN,
      [`/api/views/envelope/${FOOD}`]: [
        200,
        {
          envelope: {
            envelope_id: FOOD,
            name: "Food",
            balance: "0.00",
            short: false,
            to_cover: "0.00",
            last_kind: null,
            last_amount: null,
            last_date: null,
          },
          month: {
            month: "2026-11",
            current: true,
            opening: "0.00",
            closing: "0.00",
            filled: "0.00",
            spent: "0.00",
            moved_out: "0.00",
          },
          closed: false,
          system: false,
          others: [],
          lines: [],
          ...over,
        },
      ],
    });
    await screen.findByRole("heading", { level: 1, name: "Food" });
    return router;
  };

  it("starts an entry with that envelope and comes back to it", async () => {
    expect(await plusGoesTo(await open())).toEqual({ envelope: FOOD, back: `/envelopes/${FOOD}` });
  });

  it.each([{ closed: true }, { system: true }])("fills in nothing where nothing can be taken: %o", async (over) => {
    expect(await plusGoesTo(await open(over))).toEqual({});
  });
});

describe("the plus on a list of entries", () => {
  const TAG = { key: "tag", label: "Tag", name: "goa-trip" };
  const FOOD = { key: "category", label: "Category", name: "Food" };
  const open = async (address: string, applied: object[]) => {
    const { router } = renderApp(address, {
      ...SIGNED_IN,
      "/api/views/transactions": [
        200,
        {
          month: "2026-10",
          is_current: false,
          months: [],
          rows: [],
          days: [],
          total: 0,
          summary: null,
          upcoming: [],
          upcoming_total: null,
          error: null,
          nearest: "2026-11-02",
          applied,
        },
      ],
    });
    await screen.findByRole("heading", { level: 2, name: /^(Nothing|No) / });
    return router;
  };

  it("a tag's starts an entry with the tag and comes back to the same month of it", async () => {
    const address = "/transactions?month=2026-10&tag=goa-trip";
    expect(await plusGoesTo(await open(address, [TAG]))).toEqual({ tag: "goa-trip", back: address });
  });

  it("every other list fills in nothing", async () => {
    expect(await plusGoesTo(await open("/transactions?month=2026-10&tag=goa-trip&category=c1", [TAG, FOOD]))).toEqual(
      {},
    );
  });
});

describe("the top bar (option B, the owner's choice, 2026-12-01)", () => {
  it("holds a main page's title alone, not the name finode, which stays in the sidebar", async () => {
    renderApp("/accounts");
    await waitFor(() => {
      const bar = screen.getByRole("banner", { name: "Top bar" });
      expect(within(bar).getByRole("heading", { level: 1, name: "Accounts" })).toBeInTheDocument();
    });
    const bar = screen.getByRole("banner", { name: "Top bar" });
    expect(within(bar).queryByRole("link", { name: "Add account" })).toBeNull();
    expect(within(bar).queryByRole("link", { name: "finode" })).toBeNull();
    const side = screen.getByRole("complementary");
    expect(within(side).getByRole("link", { name: "finode" })).toHaveAttribute("href", "/envelopes");
  });

  it("holds the back link of a page opened from another, the page keeping its own title", async () => {
    renderApp(`/accounts/${ids.hdfc}`, { ...SIGNED_IN, [`/api/views/accounts/${ids.hdfc}`]: [200, account()] });
    const heading = await screen.findByRole("heading", { level: 1, name: "HDFC" });
    const bar = screen.getByRole("banner", { name: "Top bar" });
    expect(within(bar).getByRole("link", { name: "Accounts" })).toHaveAttribute("href", "/accounts");
    expect(bar).not.toContainElement(heading);
    expect(screen.getByRole("main")).toContainElement(heading);
  });
});

describe("the Settings button", () => {
  const session = (email: string | null) =>
    [200, { email, today: "2026-11-13", feedback_url: null, can_delete_login: false }] as [number, unknown];

  it.each([
    ["Bijesh", "ada@example.com", "B"],
    ["", "ada@example.com", "A"],
  ])("has the first letter of the name, else of the email", async (first_name, email, letter) => {
    renderApp("/accounts", {
      "/api/auth/session": session(email),
      "/api/profile/": [200, { first_name, currency: "INR" }],
    });
    const bar = await screen.findByRole("banner", { name: "Top bar" });
    expect(await within(bar).findByText(letter)).toBeInTheDocument();
  });

  it("has the gear when there is neither", async () => {
    renderApp("/accounts", { "/api/auth/session": session(null) });
    const bar = await screen.findByRole("banner", { name: "Top bar" });
    expect(within(bar).getByRole("link", { name: "Settings" }).querySelector("svg")).not.toBeNull();
  });
});
