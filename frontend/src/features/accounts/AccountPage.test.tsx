import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { type Answers, renderApp, SIGNED_IN } from "../../test/render";
import { sentTo } from "../../test/sent";
import { row } from "../../test/transactions";
import { scrolling } from "../../test/scroll";
import { account, card, entry, ids } from "../../test/accounts";

const PAGE = `/api/views/accounts/${ids.hdfc}`;

describe("an account's page", () => {
  it("shows its name, kind, balance and entries with the running balance", async () => {
    renderApp(`/accounts/${ids.hdfc}`, {
      ...SIGNED_IN,
      [PAGE]: [
        200,
        account({ entries: [entry("t1"), entry("t2", { title: "Salary", inflow: true, balance: "5000" })] }),
      ],
    });
    expect(await screen.findByRole("heading", { level: 1, name: "HDFC" })).toBeInTheDocument();
    expect(screen.getByText("Cash")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Salary/ })).toHaveTextContent("+30");
    expect(screen.getByRole("button", { name: /Swiggy/ })).toHaveTextContent("4,970");
    // The back link and the tab bar both go to the Accounts page.
    expect(screen.getAllByRole("link", { name: "Accounts" }).every((l) => l.getAttribute("href") === "/accounts")).toBe(
      true,
    );
  });

  it("a card's bill offers to pay it", async () => {
    renderApp(`/accounts/${ids.visa}`, {
      ...SIGNED_IN,
      [`/api/views/accounts/${ids.visa}`]: [
        200,
        account({
          id: ids.visa,
          name: "Visa",
          bill: {
            account_id: ids.visa,
            statement_day: 1,
            due_day: 20,
            owed_total: "700",
            statement_due: "700",
            statement_date: "2026-11-01",
            due_date: "2026-11-20",
            next_statement_date: "2026-12-01",
            statement_balance: "700",
            paid_since: "0",
            spent_since: "0",
            rounded_by: "0",
            bill: "700",
            days_to_due: 7,
          },
        }),
      ],
    });
    expect(await screen.findByText(/bill due 20 Nov/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Pay bill" })).toHaveAttribute(
      "href",
      `/transactions/new?pay=${ids.visa}&amount=700&back=/accounts/${ids.visa}`,
    );
  });

  it("closing asks first, then goes back to the Accounts page", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    const { router } = renderApp(`/accounts/${ids.hdfc}`, {
      ...SIGNED_IN,
      [PAGE]: [200, account({ balance: "0" })],
      [`/api/accounts/${ids.hdfc}/close`]: [200, {}],
      "/api/views/accounts": [200, { net_worth: "0", has_budget_accounts: false, kinds: [], has_closed: false }],
    });
    await userEvent.click(await screen.findByLabelText("More actions"));
    expect(screen.getByText(/Done with HDFC\? Closing it removes it from your lists and pickers/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Close account" }));
    expect(confirm).toHaveBeenCalledWith("Close HDFC? You can reopen it later.");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/accounts");
    });
  });

  it("a refusal to close shows on the page", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    renderApp(`/accounts/${ids.hdfc}`, {
      ...SIGNED_IN,
      [PAGE]: [200, account()],
      [`/api/accounts/${ids.hdfc}/close`]: [400, { detail: "HDFC still holds 5,000: empty it first!" }],
    });
    await userEvent.click(await screen.findByLabelText("More actions"));
    expect(screen.getByText(/It has to be empty first: it still holds 5,000/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Close account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("empty it first!");
  });

  it("scrolling to the end appends the next chunk without repeating an entry", async () => {
    const scroll = scrolling();
    renderApp(`/accounts/${ids.hdfc}`, {
      ...SIGNED_IN,
      [PAGE]: (url) =>
        url.searchParams.get("offset") === "1"
          ? [200, account({ entries: [entry("t2", { title: "Rent" })], has_more: false, next_offset: 2 })]
          : [200, account({ entries: [entry("t1")], has_more: true, next_offset: 1 })],
    });
    await waitFor(() => {
      expect(scroll.watching()).toBe(true);
    });
    scroll.reachEnd();
    expect(await screen.findByRole("button", { name: /Rent/ })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /Swiggy/ })).toHaveLength(1);
    expect(scroll.watching()).toBe(false);
  });

  it("an account with no entries offers to record one", async () => {
    renderApp(`/accounts/${ids.hdfc}`, { ...SIGNED_IN, [PAGE]: [200, account()] });
    expect(await screen.findByText(/^No transactions yet/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Record a transaction" })).toHaveAttribute(
      "href",
      `/transactions/new?account=${ids.hdfc}&back=/accounts/${ids.hdfc}`,
    );
  });

  it("an account that is not there says so", async () => {
    renderApp(`/accounts/${ids.hdfc}`, { ...SIGNED_IN, [PAGE]: [404, { detail: "account not found" }] });
    expect(await screen.findByRole("heading", { name: "This account is gone" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to Accounts" })).toHaveAttribute("href", "/accounts");
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });
});

describe("a closed account", () => {
  const REOPEN = `/api/accounts/${ids.hdfc}/reopen`;
  const open = (over: Parameters<typeof account>[0], more: Answers) =>
    renderApp(`/accounts/${ids.hdfc}`, {
      ...SIGNED_IN,
      [PAGE]: [200, account({ closed_on: "2026-11-05", ...over })],
      ...more,
    });

  it("says when it was closed, and opens again from its menu", async () => {
    const { fetch } = open({}, { [REOPEN]: [200, {}] });
    expect(await screen.findByText(/^Closed on 05 Nov 2026\./)).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("More actions"));
    expect(screen.getByText("Reopen HDFC to use it again.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reopen account" }));
    expect(await screen.findByText("Account reopened")).toBeInTheDocument();
    await sentTo(fetch, "POST", REOPEN);
  });

  it("with others inside speaks of them all, and says a refusal", async () => {
    open({ has_children: true }, { [REOPEN]: [400, { detail: "reopen Cash first!" }] });
    await userEvent.click(await screen.findByLabelText("More actions"));
    expect(screen.getByText("Reopen HDFC and everything inside it to use them again.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reopen account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("reopen Cash first!");
  });
});

describe("what else an account's page says", () => {
  const open = (view: ReturnType<typeof account>, more: Answers = {}) =>
    renderApp(`/accounts/${ids.hdfc}`, { ...SIGNED_IN, [PAGE]: [200, view], ...more });

  it("closing one with others inside names them, and not confirming closes nothing", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(false);
    const { fetch } = open(account({ has_children: true, balance: "0" }));
    await userEvent.click(await screen.findByLabelText("More actions"));
    expect(screen.getByText(/Closing it and everything inside it removes them from your lists/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Close account" }));
    expect(fetch.mock.calls.some(([r]) => r.method === "POST")).toBe(false);
  });

  it("its note opens beside the name", async () => {
    open(account({ details: "Salary comes here", badge: "closed" }));
    await userEvent.click(await screen.findByLabelText("About HDFC"));
    expect(screen.getByText("Salary comes here")).toBeInTheDocument();
    expect(screen.getByText("closed")).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("About HDFC"));
    await waitFor(() => {
      expect(screen.getByText("Salary comes here").closest("details")?.open).toBe(false);
    });
  });

  it("with others under it lists them, and says what is on itself and what is coming up", async () => {
    open(
      account({
        is_group: true,
        cards: [card()],
        direct: "120.00",
        balance_after: "4700.00",
        upcoming: [{ ...row({ id: "u1", title: "Rent", date: "2026-11-20" }), income: false }],
        upcoming_total: "-300.00",
      }),
    );
    expect(await screen.findByText(/120 posted directly to HDFC/)).toBeInTheDocument();
    expect(screen.getByText(/4,700 after the 1 coming/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Accounts" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /HDFC/ })).toHaveAttribute("href", `/accounts/${ids.hdfc}`);
  });

  it("a card without its bill days offers to add them", async () => {
    open(account({ can_set_days: true }));
    expect(await screen.findByRole("link", { name: "Add the bill days" })).toHaveAttribute(
      "href",
      `/accounts/${ids.hdfc}/edit`,
    );
  });

  it("an entry opens over the page, and a closed way in offers nothing to record", async () => {
    const { router } = open(account({ entries: [entry("t1")] }), { "/api/views/transactions/t1": "never" });
    await userEvent.click(await screen.findByRole("button", { name: /Swiggy/ }));
    expect(router.state.location.search).toContain("t1");
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });

  it("one that never had an entry, and has no icon, shows no figure", async () => {
    const month = {
      month: "2026-11",
      current: true,
      owed: false,
      opening: "0",
      closing: "0",
      money_in: "0",
      money_out: "0",
      next: null,
    };
    open(account({ month, icon: null, new_transaction_url: null }));
    expect(await screen.findByRole("heading", { name: "No transactions yet" })).toBeInTheDocument();
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Record a transaction" })).not.toBeInTheDocument();
  });
});
