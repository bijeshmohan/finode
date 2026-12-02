import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { renderApp, SIGNED_IN } from "../../test/render";
import type { AccountsView } from "./queries";
import { accounts, card, ids } from "./fixtures";

/** The section a heading heads. */
function sectionOf(heading: HTMLElement): HTMLElement {
  const found = heading.closest("section");
  if (!found) throw new Error("no section");
  return found;
}

const INR = { "/api/profile/": [200, { default_currency: "INR" }] as [number, unknown] };

describe("the Accounts page", () => {
  it("says no count of accounts, no net worth and no budget key", async () => {
    renderApp("/accounts", { ...SIGNED_IN, ...INR, "/api/views/accounts": [200, accounts()] });
    expect(await screen.findByRole("heading", { level: 1, name: "Accounts" })).toBeInTheDocument();
    await screen.findByRole("heading", { name: "Bank Account" });
    expect(screen.queryByText(/\d accounts?$|No accounts yet/)).not.toBeInTheDocument(); // the lists show it
    expect(screen.queryByText("Net worth")).not.toBeInTheDocument();
    expect(screen.queryByText("in the budget")).not.toBeInTheDocument();
  });

  it("each type is a list under its heading, in the order given, with its total", async () => {
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, accounts()] });
    const banks = sectionOf(await screen.findByRole("heading", { name: "Bank Account" }));
    expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual([
      "Bank Account",
      "Credit Card",
    ]);
    expect(within(banks).queryByText(/\d accounts?$/)).not.toBeInTheDocument(); // the list shows how many
    expect(within(banks).getAllByText("5,000.00")).toHaveLength(2); // the total, and HDFC's row
    expect(within(banks).queryByRole("link", { name: "Bank Account" })).not.toBeInTheDocument(); // no type pages
    expect(within(banks).getByRole("link", { name: /HDFC/ })).toHaveAttribute("href", `/accounts/${ids.hdfc}`);
    expect(within(banks).queryByRole("link", { name: /^Add/ })).not.toBeInTheDocument();
    const cards = sectionOf(screen.getByRole("heading", { name: "Credit Card" }));
    expect(within(cards).getByText("owed")).toBeInTheDocument();
    expect(within(cards).getByText("Bill due 20 Nov")).toBeInTheDocument();
  });

  it("lists every account as a row: its name, then its balance", async () => {
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, accounts()] });
    const banks = sectionOf(await screen.findByRole("heading", { name: "Bank Account" }));
    const hdfc = within(banks).getByRole("link", { name: /HDFC/ });
    expect(hdfc).toHaveTextContent("HDFC5,000.00");
  });

  it("closed accounts show only after Load more", async () => {
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, accounts()] });
    await screen.findByRole("heading", { name: "Bank Account" });
    expect(screen.queryByRole("link", { name: /Old Savings/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(screen.getByRole("link", { name: /Old Savings/ })).toHaveTextContent("closed");
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
  });

  it("a kind whose accounts are all closed hides until Load more", async () => {
    const view = accounts();
    const [first] = view.kinds as [AccountsView["kinds"][number]];
    const closedOnly = {
      ...first,
      name: "Prepaid Wallet",
      type: "assets.wallet" as const,
      all_closed: true,
      cards: [card({ name: "Paytm", closed: true })],
    };
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, { ...view, kinds: [closedOnly] }] });
    await screen.findByRole("button", { name: "Load more" });
    expect(screen.queryByRole("heading", { name: "Prepaid Wallet" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(screen.getByRole("heading", { name: "Prepaid Wallet" })).toBeInTheDocument();
  });

  it("pinned accounts come first, with no total and no add card", async () => {
    renderApp("/accounts", {
      ...SIGNED_IN,
      "/api/views/accounts": [200, accounts({ pinned: [card({ pinned: true })] })],
    });
    const pinned = sectionOf(await screen.findByRole("heading", { name: "Pinned" }));
    expect(within(pinned).queryByText(/\d accounts?$/)).not.toBeInTheDocument();
    expect(within(pinned).queryByRole("link", { name: /^Add/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "New group" })).not.toBeInTheDocument();
  });

  it("has one add line, after the lists and not by the title, that opens the form with no type chosen", async () => {
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, accounts()] });
    await screen.findByRole("heading", { name: "Bank Account" });
    const adds = screen.getAllByRole("link", { name: /^Add/ });
    expect(adds).toHaveLength(1);
    expect(adds[0]).toHaveAccessibleName("Add account");
    expect(adds[0]).toHaveAttribute("href", "/accounts/new");
    // The owner's choice, 2026-12-01: not on the title's line, one line after the last list.
    expect(screen.getByRole("heading", { level: 1, name: "Accounts" }).parentElement).not.toContainElement(
      adds[0] ?? null,
    );
    const lists = screen.getAllByRole("list");
    expect(lists.at(-1)?.compareDocumentPosition(adds[0] as Node)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  });

  it("leads with a hero card: what the accounts hold, and what is owed on the cards apart", async () => {
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, accounts()] });
    const hero = await screen.findByTestId("accounts-hero");
    expect(hero).toHaveTextContent("In your accounts");
    expect(hero).toHaveTextContent("5,000.00");
    expect(hero).toHaveTextContent("300.00 owed on cards");
  });

  it("says nothing of cards when nothing is owed on them", async () => {
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, accounts({ owed_on_cards: "0.00" })] });
    expect(await screen.findByTestId("accounts-hero")).not.toHaveTextContent("owed on cards");
  });
});
