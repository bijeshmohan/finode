import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { renderApp, SIGNED_IN } from "../../test/render";
import type { AccountsView } from "./queries";
import { accounts, card, ids } from "../../test/accounts";

/** The section a heading heads. */
function sectionOf(heading: HTMLElement): HTMLElement {
  const found = heading.closest("section");
  if (!found) throw new Error("no section");
  return found;
}

const INR = { "/api/profile/": [200, { default_currency: "INR" }] as [number, unknown] };

describe("the Accounts page", () => {
  it("before the first account says what each type is for, with no zeros", async () => {
    const view = accounts();
    const kinds = view.kinds.map((k) => ({ ...k, cards: [], total: "0", contacts: "0" }));
    renderApp("/accounts", {
      ...SIGNED_IN,
      "/api/views/accounts": [200, { ...view, kinds, net_worth: "0" }],
    });
    const cash = await screen.findByRole("link", { name: /Cash/ });
    expect(cash).toHaveTextContent("CashBank accounts, cash and wallets");
    expect(cash).toHaveAttribute("href", "/accounts/new?type=assets.cash");
    expect(screen.queryByText("Net worth")).not.toBeInTheDocument();
    expect(screen.queryByText(/0/)).not.toBeInTheDocument();
  });

  it("says no count of accounts and no budget key", async () => {
    renderApp("/accounts", { ...SIGNED_IN, ...INR, "/api/views/accounts": [200, accounts()] });
    expect(await screen.findByRole("heading", { level: 1, name: "Accounts" })).toBeInTheDocument();
    await screen.findByRole("heading", { name: "Cash" });
    expect(screen.queryByText(/\d accounts?$|No accounts yet/)).not.toBeInTheDocument(); // the lists show it
    expect(screen.queryByText("in the budget")).not.toBeInTheDocument();
  });

  it("each type is a list under its heading, in the order given, with its total", async () => {
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, accounts()] });
    const banks = sectionOf(await screen.findByRole("heading", { name: "Cash" }));
    expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual(["Cash", "Credit"]);
    expect(within(banks).queryByText(/\d accounts?$/)).not.toBeInTheDocument(); // the list shows how many
    expect(within(banks).getAllByText("5,000")).toHaveLength(2); // the total, and HDFC's row, with no sign
    expect(within(banks).queryByRole("link", { name: "Cash" })).not.toBeInTheDocument(); // no type pages
    expect(within(banks).getByRole("link", { name: /HDFC/ })).toHaveAttribute("href", `/accounts/${ids.hdfc}`);
    expect(within(banks).queryByRole("link", { name: /^Add/ })).not.toBeInTheDocument();
    const cards = sectionOf(screen.getByRole("heading", { name: "Credit" }));
    expect(within(cards).getAllByText("300")).toHaveLength(2); // what is owed has none either: the heading says it
    expect(within(cards).queryByText(/Bill/)).not.toBeInTheDocument(); // the bill is on the card's own page
  });

  it("lists every account as a row: its name, then its balance", async () => {
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, accounts()] });
    const banks = sectionOf(await screen.findByRole("heading", { name: "Cash" }));
    const hdfc = within(banks).getByRole("link", { name: /HDFC/ });
    expect(hdfc).toHaveTextContent("HDFC5,000");
  });

  it("counts what contacts owe in a type's total, as one last row that opens Contacts", async () => {
    const view = accounts();
    const [cash, ...rest] = view.kinds as [AccountsView["kinds"][number], ...AccountsView["kinds"]];
    const kinds = [{ ...cash, contacts: "1500.00" }, ...rest];
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, { ...view, kinds }] });
    const section = sectionOf(await screen.findByRole("heading", { name: "Cash" }));
    const row = within(section).getAllByRole("link").at(-1);
    expect(row).toHaveTextContent("Contacts1,500");
    expect(row).toHaveAttribute("href", "/contacts");
    expect(within(section).getAllByRole("link", { name: /^Contacts/ })).toHaveLength(1);
  });

  it("closed accounts show only after Load more", async () => {
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, accounts()] });
    await screen.findByRole("heading", { name: "Cash" });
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
      name: "Credit",
      type: "liabilities.cards" as const,
      contacts: "0.00",
      all_closed: true,
      cards: [card({ name: "Paytm", closed: true })],
    };
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, { ...view, kinds: [closedOnly] }] });
    await screen.findByRole("button", { name: "Load more" });
    expect(screen.queryByRole("heading", { name: "Credit" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(screen.getByRole("heading", { name: "Credit" })).toBeInTheDocument();
  });

  it("has one add line, after the lists and not by the title, that opens the form with no type chosen", async () => {
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, accounts()] });
    await screen.findByRole("heading", { name: "Cash" });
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

  it("leads with net worth and a key under it: the budget and savings and loans", async () => {
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, accounts()] });
    const hero = await screen.findByTestId("accounts-hero");
    expect(hero).toHaveTextContent("Net worth");
    expect(screen.getByTestId("net-worth")).toHaveTextContent(/^54,700$/);
    expect(screen.getByTestId("accounts-key")).toHaveTextContent("Budget 4,700Savings and loans 50,000");
  });

  it("draws each type's icon once, on its heading, blue for the budget's types; the rows under it have none", async () => {
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, accounts()] });
    const cash = await screen.findByRole("heading", { name: "Cash" });
    const head = cash.parentElement;
    if (!head) throw new Error("no heading row");
    expect(head.querySelector("[data-icon-glyph]")?.className).toMatch(/blueInk/);
    const list = head.nextElementSibling as HTMLElement;
    expect(list.querySelector("[data-icon-glyph], [data-icon-tile]")).toBeNull();
  });

  it("shows the sum behind net worth, leaving out what is empty", async () => {
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, accounts()] });
    await userEvent.click(await screen.findByRole("button", { name: "How net worth is worked out" }));
    const panel = screen.getByRole("region", { name: "How this is worked out" });
    expect(panel).toHaveTextContent("Cash");
    expect(panel).toHaveTextContent("Reserve");
    expect(panel).toHaveTextContent("Credit");
    expect(panel).not.toHaveTextContent("Loan");
  });
});

describe("a type outside the budget", () => {
  it("wears the grey of what is not in it", async () => {
    const view = accounts();
    const [cash] = view.kinds;
    if (!cash) throw new Error("no kinds");
    const reserve = { ...cash, name: "Reserve", type: "assets.investment" as const, in_budget: false };
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, { ...view, kinds: [cash, reserve] }] });
    const tint = (heading: HTMLElement) =>
      sectionOf(heading).querySelector("[data-icon]")?.parentElement?.outerHTML ?? "";
    const outside = tint(await screen.findByRole("heading", { name: "Reserve" }));
    expect(outside).not.toBe("");
    expect(outside).not.toBe(tint(screen.getByRole("heading", { name: "Cash" })));
  });
});
