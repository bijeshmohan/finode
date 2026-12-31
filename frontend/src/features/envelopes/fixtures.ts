// The Envelopes views as the server answers them, for the tests.
import type { EnvelopesView } from "../../api/envelopes";

export const ids = {
  food: "11111111-1111-4111-8111-111111111111",
  toys: "22222222-2222-4222-8222-222222222222",
};

type Row = EnvelopesView["rows"][number];

export function row(over: Partial<Row> = {}): Row {
  return {
    envelope_id: ids.food,
    name: "Food",
    balance: "2758.40",
    short: false,
    to_cover: "0.00",
    last_kind: "spend",
    last_amount: "412.00",
    last_date: "2026-11-02",
    ...over,
  };
}

export const toys = row({ envelope_id: ids.toys, name: "Toys", balance: "500.00", last_kind: null, last_amount: null });

export function envelopes(over: Partial<EnvelopesView> = {}): EnvelopesView {
  return {
    unallocated: "1000.00",
    cash: "4258.40",
    in_envelopes: "3258.40",
    short_total: "0.00",
    show_intro: false,
    has_budget_accounts: true,
    short: [],
    rows: [row(), toys],
    to_categorise: { count: 0, spent: "0.00", earned: "0.00" },
    to_file: 0,
    to_file_total: "0.00",
    to_sort: 0,
    ...over,
  };
}
