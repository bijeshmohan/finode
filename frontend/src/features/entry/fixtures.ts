// The Add screen's view as the server answers it, for the tests.
import { groups, ids } from "../../components/lines/fixtures";
import type { EntryFormView } from "./queries";

export { ids };

export const envelopeIds = {
  eating: "00000000-0000-4000-8000-0000000000v1",
  rent: "00000000-0000-4000-8000-0000000000v2",
};

export function view(overrides: Partial<EntryFormView> = {}): EntryFormView {
  return {
    editing: false,
    kind: "expense",
    date: "2026-11-13",
    total: null,
    payee: "",
    payee_contact: null,
    comment: "",
    tags: [],
    related: null,
    from_rows: [{ choice: null, amount: null, category_id: null, posted_on: null }],
    to_rows: [{ choice: null, amount: null, category_id: null, posted_on: null }],
    outside: false,
    mode: "simple",
    contacts: [],
    expense_share: {
      kind: "expense",
      method: "equal",
      self_value: null,
      contacts: [],
    },
    income_share: { kind: "income", category_id: null, account_id: null, contacts: [] },
    contact_page: null,
    groups,
    account_types: [],
    envelopes: [
      { id: envelopeIds.eating, label: "Eating", balance: "1000.00" },
      { id: envelopeIds.rent, label: "Rent", balance: "-120.00" },
    ],
    envelope_rows: [],
    usual_accounts: { expense: [], income: [], transfer_from: [], transfer_to: [] },
    ...overrides,
  };
}
