import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { renderApp, SIGNED_IN } from "../../test/render";
import { account, entry, ids } from "../../test/accounts";
import type { AccountView } from "./queries";

// Today is 13 Nov 2026 (SIGNED_IN). The card's statement is on the 1st, due on the 20th: this cycle runs 2 Nov to
// 1 Dec, the last statement closed on 1 Nov.
const PAGE = `/api/views/accounts/${ids.visa}`;

const BILL: NonNullable<AccountView["bill"]> = {
  account_id: ids.visa,
  statement_day: 1,
  due_day: 20,
  statement_date: "2026-11-01",
  due_date: "2026-11-20",
  next_statement_date: "2026-12-01",
  days_to_due: 7,
  statement_balance: "700.00",
  statement_due: "700.00",
  rounded_by: "0.00",
  paid_since: "200.00",
  spent_since: "1250.00",
  bill: "500.00",
  owed_total: "1750.00",
};

type Cycle = NonNullable<AccountView["cycle"]>;

const THIS: Cycle = {
  start: "2026-11-02",
  end: "2026-12-01",
  current: true,
  latest_statement: false,
  spent: "1250.00",
  paid: "200.00",
  statement_balance: null,
  due_date: null,
  previous: "2026-11-01",
  next: null,
  cycles: [
    { start: "2026-11-02", end: "2026-12-01", current: true, spent: "1250.00", statement_balance: null },
    { start: "2026-10-02", end: "2026-11-01", current: false, spent: "900.00", statement_balance: "700.00" },
    { start: "2026-09-02", end: "2026-10-01", current: false, spent: "300.00", statement_balance: "200.00" },
  ],
};

const LAST: Cycle = {
  start: "2026-10-02",
  end: "2026-11-01",
  current: false,
  latest_statement: true,
  spent: "900.00",
  paid: "400.00",
  statement_balance: "700.00",
  due_date: "2026-11-20",
  previous: "2026-10-01",
  next: "2026-12-01",
  cycles: THIS.cycles,
};

const OLDER: Cycle = {
  ...LAST,
  start: "2026-09-02",
  end: "2026-10-01",
  latest_statement: false,
  spent: "300.00",
  paid: "0.00",
  statement_balance: "200.00",
  due_date: "2026-10-20",
  previous: null,
  next: "2026-11-01",
};

function card(cycle: Cycle, title: string): AccountView {
  return account({
    id: ids.visa,
    name: "Visa",
    icon: "credit-card",
    sub: "Credit Card",
    balance: "1750.00",
    bill: BILL,
    cycle,
    entries: [entry(`t-${cycle.end}`, { title })],
  });
}

const BY_CYCLE: Record<string, AccountView> = {
  "": card(THIS, "Swiggy"),
  "2026-11-01": card(LAST, "Croma"),
  "2026-10-01": card(OLDER, "Shell"),
};

function open(path = `/accounts/${ids.visa}`) {
  return renderApp(path, {
    ...SIGNED_IN,
    [PAGE]: (url: URL) => [200, BY_CYCLE[url.searchParams.get("cycle") ?? ""]],
  });
}

const hero = () => screen.getByRole("region", { name: "Balance and bill" });

describe("a card's page, one billing cycle at a time", () => {
  it("opens on this cycle: what was spent in it, what is on it in all, and the last bill to pay", async () => {
    open();
    expect(await screen.findByText(/Spent so far/)).toBeInTheDocument();
    expect(hero()).toHaveTextContent("1,250");
    expect(hero()).toHaveTextContent(/Spent so far · 1,750\sin all/);
    // This cycle ends today on the picker: its statement day is still to come (the owner's choice, 2026-11-29).
    expect(screen.getByText("2 Nov – Today")).toBeInTheDocument();
    expect(screen.queryByText(/– 1 Dec/)).not.toBeInTheDocument();
    expect(hero()).toHaveTextContent(/500\sbill due 20 Nov/);
    expect(within(hero()).getByRole("link", { name: "Pay bill" })).toHaveAttribute(
      "href",
      `/transactions/new?pay=${ids.visa}&amount=500.00&back=/accounts/${ids.visa}`,
    );
    expect(screen.getByRole("button", { name: /Swiggy/ })).toBeInTheDocument();
  });

  it("goes back to the last statement: what it billed, what is left to pay and its entries", async () => {
    const { router } = open();
    expect(await screen.findByRole("button", { name: /^This cycle, .*1,250/ })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: /^November 2026, .*700/ }));
    expect(await screen.findByText(/^Statement · /)).toBeInTheDocument();
    expect(router.state.location.search).toBe("?cycle=2026-11-01");
    expect(screen.getByText("2 Oct – 1 Nov")).toBeInTheDocument();
    expect(hero()).toHaveTextContent("700");
    expect(hero()).toHaveTextContent(/Statement · 900\sspent · 400\spaid/);
    expect(hero()).toHaveTextContent(/200\spaid since/);
    expect(hero()).toHaveTextContent(/500\sleft to pay, due 20 Nov/);
    expect(within(hero()).getByRole("link", { name: "Pay bill" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Croma/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^This cycle, / }));
    // This cycle: the address drops the cycle.
    expect(await screen.findByText(/Spent so far/)).toBeInTheDocument();
    expect(router.state.location.search).toBe("");
  });

  it("an older statement says when it was due, with nothing to pay", async () => {
    open(`/accounts/${ids.visa}?cycle=2026-10-01`);
    expect(await screen.findByText(/^Statement · /)).toBeInTheDocument();
    expect(hero()).toHaveTextContent("Was due 20 Oct");
    expect(within(hero()).queryByRole("link", { name: "Pay bill" })).not.toBeInTheDocument();
  });

  const show = (view: AccountView) =>
    renderApp(`/accounts/${ids.visa}?cycle=${view.cycle?.end ?? ""}`, { ...SIGNED_IN, [PAGE]: [200, view] });

  it("a bill that is late says since when, and one due soon still says when", async () => {
    show({ ...card(THIS, "Swiggy"), bill: { ...BILL, days_to_due: -2, due_date: "2026-11-11" } });
    expect(await screen.findByText(/bill overdue since 11 Nov/)).toBeInTheDocument();
    show({ ...card(THIS, "Swiggy"), bill_soon: true });
    expect(await screen.findByText(/bill due 20 Nov/)).toBeInTheDocument();
  });

  it("a bill paid in full says so, with what its rounding came to", async () => {
    show({ ...card({ ...LAST, statement_balance: null }, "Croma"), bill: { ...BILL, bill: "0", rounded_by: "0.40" } });
    expect(await screen.findByText(/nothing left to pay/)).toBeInTheDocument();
    expect(hero()).toHaveTextContent(/0\.40\srounded/);
    expect(within(hero()).queryByRole("link", { name: "Pay bill" })).not.toBeInTheDocument();
  });

  it("this cycle of a card with no bill says only what was spent", async () => {
    show({ ...card(THIS, "Swiggy"), bill: null });
    expect(await screen.findByText("Spent so far")).toBeInTheDocument();
    expect(hero()).not.toHaveTextContent("in all");
  });

  it.each([
    [THIS, "Nothing in this cycle yet"],
    [LAST, "Nothing in this cycle"],
  ])("a cycle with nothing in it leads to the nearest one that has", async (cycle, title) => {
    show({ ...card(cycle, ""), entries: [], nearest: "2026-09-12" });
    expect(await screen.findByRole("heading", { name: title })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Go to / })).toHaveAttribute(
      "href",
      `/accounts/${ids.visa}?cycle=2026-10-01`,
    );
  });

  it("and to none when that one is before the first bill", async () => {
    show({ ...card(THIS, ""), entries: [], nearest: "2020-01-01" });
    expect(await screen.findByRole("heading", { name: "Nothing in this cycle yet" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Go to / })).not.toBeInTheDocument();
  });
});
