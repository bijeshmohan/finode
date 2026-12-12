import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { renderApp, SIGNED_IN } from "../../test/render";
import { account, entry, ids } from "./fixtures";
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
  it("opens on this cycle: what was spent in it, what is owed in all, and the last bill to pay", async () => {
    open();
    expect(await screen.findByText("Spent")).toBeInTheDocument();
    expect(hero()).toHaveTextContent("1,250.00");
    expect(hero()).toHaveTextContent("Statement on 1 Dec · 1,750.00 owed in all");
    // This cycle ends today on the picker: its statement day is still to come (the owner's choice, 2026-11-29).
    expect(within(hero()).getByText("2 Nov – Today")).toBeInTheDocument();
    expect(within(hero()).queryByText(/– 1 Dec/)).not.toBeInTheDocument();
    expect(within(hero()).getByText("Last bill")).toBeInTheDocument();
    expect(within(hero()).getByRole("link", { name: "Pay bill" })).toHaveAttribute(
      "href",
      `/transactions/new?pay=${ids.visa}&amount=500.00&back=/accounts/${ids.visa}`,
    );
    expect(screen.getByRole("button", { name: /Swiggy/ })).toBeInTheDocument();
  });

  it("goes back to the last statement: what it billed, what is left to pay and its entries", async () => {
    const { router } = open();
    await userEvent.click(await screen.findByRole("button", { name: /choose a cycle/ }));
    const sheet = screen.getByRole("dialog", { name: "Choose a cycle" });
    expect(within(sheet).getByRole("button", { name: /2 Nov – Today/ })).toHaveAttribute("aria-pressed", "true");
    expect(within(sheet).getByRole("button", { name: /2 Nov – Today/ })).toHaveTextContent("1,250.00 spent so far");
    await userEvent.click(within(sheet).getByRole("button", { name: /2 Oct – 1 Nov.*Statement.*700\.00/ }));
    expect(await screen.findByText("Statement")).toBeInTheDocument();
    expect(router.state.location.search).toBe("?cycle=2026-11-01");
    expect(within(hero()).getByText("2 Oct – 1 Nov")).toBeInTheDocument();
    expect(hero()).toHaveTextContent("700.00");
    expect(hero()).toHaveTextContent("Statement of 1 Nov · 900.00 spent, 400.00 paid");
    expect(hero()).toHaveTextContent(/Left to pay\s*500\.00/);
    expect(within(hero()).getByText("Due 20 Nov")).toBeInTheDocument();
    expect(within(hero()).getByRole("link", { name: "Pay bill" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Croma/ })).toBeInTheDocument();
    await userEvent.click(within(hero()).getByRole("button", { name: /choose a cycle/ }));
    await userEvent.click(screen.getByRole("button", { name: /2 Nov – Today/ }));
    // This cycle: the address drops the cycle.
    expect(await screen.findByText("Spent")).toBeInTheDocument();
    expect(router.state.location.search).toBe("");
  });

  it("an older statement says when it was due, with nothing to pay", async () => {
    open(`/accounts/${ids.visa}?cycle=2026-10-01`);
    expect(await screen.findByText(/Statement of 1 Oct/)).toBeInTheDocument();
    expect(hero()).toHaveTextContent("Was due 20 Oct");
    expect(within(hero()).queryByRole("link", { name: "Pay bill" })).not.toBeInTheDocument();
  });
});
