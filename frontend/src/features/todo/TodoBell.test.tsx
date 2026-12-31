import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { pressEscape } from "../../test/escape";
import { type Answers, renderApp, SIGNED_IN } from "../../test/render";
import type { TodoView } from "./queries";

const INR: Answers = { "/api/profile/": [200, { default_currency: "INR" }] };
const IDS = {
  loan: "00000000-0000-4000-8000-000000000102",
  card: "00000000-0000-4000-8000-000000000103",
  cash: "00000000-0000-4000-8000-000000000104",
  emi: "00000000-0000-4000-8000-000000000105",
};

function todo(over: Partial<TodoView> = {}): TodoView {
  return {
    count: 1,
    card_bills: [{ account_id: IDS.card, name: "Visa", bill: "1250", due_date: "2026-11-15", days_to_due: 2 }],
    ...over,
  };
}

const NOTHING = todo({ count: 0, card_bills: [] });

function open(view: TodoView, more: Answers = {}) {
  return renderApp("/accounts", {
    ...SIGNED_IN,
    ...INR,
    "/api/views/accounts": "never",
    "/api/views/todo": [200, view],
    ...more,
  });
}

async function bell() {
  const bar = await screen.findByRole("banner");
  return within(bar).getByRole("button", { name: "To do" });
}

describe("the to-do bell", () => {
  it("shows the count in the top bar and the sidebar", async () => {
    open(todo());
    const button = await bell();
    await waitFor(() => {
      expect(button).toHaveTextContent("1");
    });
    const side = screen.getByRole("navigation", { name: "Sidebar" });
    expect(within(side).getByRole("button", { name: /To do/ })).toHaveTextContent("1");
  });

  it("has no count when nothing needs you, and its sheet says so", async () => {
    open(NOTHING);
    const button = await bell();
    await waitFor(() => {
      expect(button).not.toHaveTextContent(/\d/);
    });
    await userEvent.click(button);
    const sheet = await screen.findByRole("dialog", { name: "To do" });
    expect(within(sheet).getByRole("heading", { name: "Nothing needs you" })).toBeInTheDocument();
    expect(within(sheet).getByText("A card’s bill shows here when it is due.")).toBeInTheDocument();
    expect(within(sheet).getByRole("link", { name: /Coming up/ })).toHaveAttribute("href", "/budget/coming-up");
  });

  it("says which bill comes next when nothing needs you", async () => {
    const visa = { account_id: "a1", name: "Visa", bill: "710.00", due_date: "2027-01-04", days_to_due: 52 };
    open({ ...NOTHING, next_bill: visa });
    await userEvent.click(await bell());
    const sheet = await screen.findByRole("dialog", { name: "To do" });
    expect(await within(sheet).findByText(/^Next is the Visa bill, .*710 on 4 January 2027\.$/)).toBeInTheDocument();
  });

  it("lists a card's bill with its fix", async () => {
    open(todo());
    await userEvent.click(await bell());
    const sheet = await screen.findByRole("dialog", { name: "To do" });
    expect(within(sheet).queryByText(/has no category|not in the budget/)).not.toBeInTheDocument();
    expect(within(sheet).getByText("Visa bill is due in 2 days")).toBeInTheDocument();
    expect(within(sheet).getByText("₹1,250 · due 15 Nov")).toBeInTheDocument();
    expect(within(sheet).getByRole("link", { name: "Pay bill" })).toHaveAttribute(
      "href",
      `/transactions/new?pay=${IDS.card}&amount=1250&back=/accounts/${IDS.card}`,
    );
  });

  it("words bills that are due today or overdue", async () => {
    open(
      todo({
        card_bills: [
          { account_id: IDS.card, name: "Visa", bill: "1", due_date: "2026-11-13", days_to_due: 0 },
          { account_id: IDS.loan, name: "Amex", bill: "2", due_date: "2026-11-12", days_to_due: -1 },
          { account_id: IDS.cash, name: "Rupay", bill: "3", due_date: "2026-11-10", days_to_due: -3 },
          { account_id: IDS.emi, name: "Diners", bill: "4", due_date: "2026-11-14", days_to_due: 1 },
        ],
      }),
    );
    await userEvent.click(await bell());
    const sheet = await screen.findByRole("dialog", { name: "To do" });
    expect(within(sheet).getByText("Visa bill is due today")).toBeInTheDocument();
    expect(within(sheet).getByText("Amex bill is overdue by 1 day")).toBeInTheDocument();
    expect(within(sheet).getByText("Rupay bill is overdue by 3 days")).toBeInTheDocument();
    expect(within(sheet).getByText("Diners bill is due in 1 day")).toBeInTheDocument();
  });

  it("closes when a link inside is followed", async () => {
    const { router } = open(todo(), { "/api/views/entry-form": "never" });
    await userEvent.click(await bell());
    const sheet = await screen.findByRole("dialog", { name: "To do" });
    await userEvent.click(within(sheet).getByRole("link", { name: "Pay bill" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/transactions/new");
    });
    expect(screen.queryByRole("dialog", { name: "To do" })).not.toBeInTheDocument();
  });
});

describe("the bell's sheet", () => {
  it("opens from the sidebar too, says when it can't be read, and closes", async () => {
    open(NOTHING, { "/api/views/todo": [500, { detail: "Not now." }] });
    await bell();
    const side = screen.getByRole("navigation", { name: "Sidebar" });
    await userEvent.click(within(side).getByRole("button", { name: /To do/ }));
    const sheet = within(await screen.findByRole("dialog", { name: "To do" }));
    expect(await sheet.findByRole("alert")).toHaveTextContent("Not now.");
    await pressEscape();
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });
});
