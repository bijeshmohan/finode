// Rows and details as the view endpoints answer them, for the tests.
import type { Details, Row } from "../components/entries/queries";

export function row(overrides: Partial<Row> = {}): Row {
  return {
    id: "00000000-0000-4000-8000-000000000001",
    date: "2026-11-13",
    title: "Swiggy",
    line: [
      { text: "Card", joint: "", icon: "credit-card" },
      { text: "Food", joint: " · ", icon: null },
    ],
    amount: "597.00",
    kind: "expense",
    is_system: false,
    is_opening: false,
    related: null,
    icon: "utensils",
    ...overrides,
  };
}

/** One side of an entry: an account inside the budget unless told otherwise (a category's line has no account). */
export function line(overrides: Partial<Details["from_lines"][number]> = {}): Details["from_lines"][number] {
  return {
    name: "Bank",
    amount: "597.00",
    posted_on: null,
    account_id: "00000000-0000-4000-8000-0000000000a1",
    icon: null,
    contact_id: null,
    in_budget: true,
    ...overrides,
  };
}

export function details(overrides: Partial<Details> = {}): Details {
  return {
    row: row(),
    from_label: "Paid from",
    to_label: "Spent on",
    from_lines: [line({ name: "Card", icon: "credit-card" })],
    to_lines: [line({ name: "Food", account_id: null })],
    comment: null,
    tags: [],
    related_to: null,
    related: [],
    contact: null,
    loan_like: false,
    with_names: [],
    shared_with: null,
    source: null,
    source_url: null,
    external_id: null,
    added_by: null,
    changed_by: null,
    categories: {
      transaction_id: "00000000-0000-4000-8000-000000000001",
      kind: "expense",
      total: "597.00",
      split: "597.00",
      left: "0.00",
      parts: [
        { category_id: "00000000-0000-4000-8000-0000000000f0", name: "Food", icon: "utensils", amount: "597.00" },
      ],
      editable: true,
    },
    envelopes: {
      transaction_id: "00000000-0000-4000-8000-000000000001",
      direction: "out",
      flow: "597.00",
      split: "0.00",
      left: "597.00",
      parts: [],
      dues: "0.00",
    },
    ...overrides,
  };
}
