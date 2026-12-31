import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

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
    // The + asks which kind first (2026-12-13), then opens that kind's page.
    await userEvent.click(within(tabs).getByRole("button", { name: "New transaction" }));
    for (const name of ["Income", "Transfer", "Expense"]) {
      expect(await screen.findByRole("button", { name })).toBeInTheDocument();
    }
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
  it("on an account's page starts an entry for that account and comes back to it", async () => {
    const { router } = renderApp(`/accounts/${ids.hdfc}`, {
      ...SIGNED_IN,
      [`/api/views/accounts/${ids.hdfc}`]: [200, account()],
    });
    await screen.findByRole("heading", { level: 1, name: "HDFC" });
    const tabs = screen.getByRole("navigation", { name: "Tab bar" });
    await userEvent.click(within(tabs).getByRole("button", { name: "New transaction" }));
    await userEvent.click(await screen.findByRole("button", { name: "Income" }));
    await waitFor(() => {
      expect(`${router.state.location.pathname}${router.state.location.search}`).toBe(
        `/transactions/new?account=${ids.hdfc}&back=/accounts/${ids.hdfc}&kind=income`,
      );
    });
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

describe("holding the plus", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("goes straight to an expense, and the tap that ends it asks nothing", async () => {
    const { router } = renderApp("/accounts");
    const tabs = await screen.findByRole("navigation", { name: "Tab bar" });
    const plus = within(tabs).getByRole("button", { name: "New transaction" });
    expect(fireEvent.contextMenu(plus)).toBe(false);
    vi.useFakeTimers();
    fireEvent.pointerDown(plus);
    act(() => {
      vi.advanceTimersByTime(450);
    });
    fireEvent.click(plus);
    vi.useRealTimers();
    await waitFor(() => {
      expect(`${router.state.location.pathname}${router.state.location.search}`).toBe("/transactions/new?kind=expense");
    });
    expect(screen.queryByRole("dialog", { name: "What are you adding?" })).toBeNull();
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
