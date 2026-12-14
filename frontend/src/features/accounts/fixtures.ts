// The Accounts views as the server answers them, for the tests.
import type { components } from "../../api/schema";
import type { AccountCardData, AccountsView, AccountView } from "./queries";

export const ids = {
  banks: "00000000-0000-4000-8000-00000000ba01",
  hdfc: "00000000-0000-4000-8000-00000000ba02",
  old: "00000000-0000-4000-8000-00000000ba03",
  cards: "00000000-0000-4000-8000-00000000ca01",
  visa: "00000000-0000-4000-8000-00000000ca02",
};

export function card(over: Partial<AccountCardData> = {}): AccountCardData {
  return {
    id: ids.hdfc,
    name: "HDFC",
    balance: "5000.00",
    owed: false,
    closed: false,
    pinned: false,
    note: null,
    icon: "banknote",
    in_budget: true,
    ...over,
  };
}

export function accounts(over: Partial<AccountsView> = {}): AccountsView {
  return {
    net_worth: "54700.00",
    net_worth_lines: [
      { key: "assets.cash", name: "Cash", amount: "5000.00", owed: false },
      { key: "assets.investment", name: "Reserve", amount: "50000.00", owed: false },
      { key: "assets.contacts", name: "People owe you", amount: "0.00", owed: false },
      { key: "liabilities.cards", name: "Credit", amount: "300.00", owed: true },
      { key: "liabilities.loan", name: "Loan", amount: "0.00", owed: true },
      { key: "liabilities.contacts", name: "You owe people", amount: "0.00", owed: true },
    ],
    in_accounts: "5000.00",
    owed_on_cards: "300.00",
    in_budget: "4700.00",
    outside_budget: "50000.00",
    pinned: [],
    kinds: [
      {
        name: "Cash",
        type: "assets.cash",
        icon: "banknote",
        in_budget: true,
        total: "5000.00",
        owed: false,
        all_closed: false,
        cards: [card(), card({ id: ids.old, name: "Old Savings", balance: "0.00", closed: true })],
      },
      {
        name: "Credit",
        type: "liabilities.cards",
        icon: "credit-card",
        in_budget: true,
        total: "300.00",
        owed: true,
        all_closed: false,
        cards: [
          card({
            id: ids.visa,
            name: "Visa",
            icon: "credit-card",
            balance: "300.00",
            owed: true,
            note: { kind: "due", on: "2026-11-20", soon: true },
          }),
        ],
      },
    ],
    has_closed: true,
    ...over,
  };
}

export function account(over: Partial<AccountView> = {}): AccountView {
  return {
    id: ids.hdfc,
    name: "HDFC",
    icon: "banknote",
    details: null,
    badge: null,
    sub: "Cash",
    closed_on: null,
    balance: "5000.00",
    balance_after: null,
    direct: null,
    bill: null,
    cycle: null,
    month: null,
    bill_soon: false,
    can_set_days: false,
    is_group: false,
    has_children: false,
    cards: [],
    can_pin: true,
    pinned: false,
    can_edit: true,
    postable: true,
    new_transaction_url: `/transactions/new?account=${ids.hdfc}&back=/accounts/${ids.hdfc}`,
    upcoming: [],
    upcoming_total: null,
    entries: [],
    has_more: false,
    next_offset: 0,
    ...over,
  };
}

export function entry(id: string, over: Partial<AccountView["entries"][number]> = {}): AccountView["entries"][number] {
  return {
    id,
    date: "2026-11-12",
    title: "Swiggy",
    sub: "Food",
    related: null,
    amount: "30.00",
    inflow: false,
    outflow: true,
    balance: "4970.00",
    ...over,
  };
}

export const types: components["schemas"]["AccountTypeChoice"][] = [
  { key: "assets.cash", name: "Cash", icon: "banknote" },
  { key: "liabilities.cards", name: "Credit", icon: "credit-card" },
  { key: "assets.investment", name: "Reserve", icon: "trending-up" },
  { key: "liabilities.loan", name: "Loan", icon: "landmark" },
];

export function accountForm(
  over: Partial<components["schemas"]["AccountFormView"]> = {},
): components["schemas"]["AccountFormView"] {
  return {
    editing: false,
    name: "",
    details: null,
    balance: null,
    type: null,
    types,
    statement_day: null,
    due_day: null,
    bill_rounding: "none",
    ...over,
  };
}
