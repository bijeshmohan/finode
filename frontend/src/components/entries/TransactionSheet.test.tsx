import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { calledPaths, renderInApp, SIGNED_IN } from "../../test/render";
import { details, line, row } from "../../test/transactions";
import { TransactionSheet } from "./TransactionSheet";

const ID = "00000000-0000-4000-8000-000000000001";
const PATH = `/api/views/transactions/${ID}`;

function sheet(answer: Parameters<typeof renderInApp>[1] = {}, onClose = vi.fn(), path = "/transactions") {
  const onOpen = vi.fn();
  const rendered = renderInApp(
    <TransactionSheet id={ID} onClose={onClose} onOpen={onOpen} />,
    { ...SIGNED_IN, ...answer },
    `${path}${path.includes("?") ? "&" : "?"}open=${ID}`,
  );
  return { ...rendered, onClose, onOpen };
}

describe("TransactionSheet", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("says who a bill was shared with and splits only your share", async () => {
    sheet({
      [PATH]: [
        200,
        details({
          shared_with: {
            your_share: "1000.00",
            still_owed: "1000.00",
            contacts: [
              {
                contact_id: "a",
                name: "Asha",
                share: "1000.00",
                direction: "receivable",
                outstanding: "1000.00",
                settled_on: null,
              },
              {
                contact_id: "r",
                name: "Ravi",
                share: "1000.00",
                direction: "receivable",
                outstanding: "0.00",
                settled_on: "2026-11-10",
              },
            ],
          },
        }),
      ],
    });
    expect(await screen.findByText(/^Your share .*1,000$/)).toBeInTheDocument();
    const contacts = screen.getByRole("region", { name: "Split" });
    expect(within(contacts).getByRole("link", { name: /^Asha\s*owes you/ })).toHaveAttribute("href", "/contacts/a");
    expect(within(contacts).getByRole("link", { name: /Ravi/ })).toHaveTextContent(/paid 10 Nov/);
  });

  it("gives each part of a split its amount, and an amount to nothing else", async () => {
    sheet({
      [PATH]: [
        200,
        details({
          row: row({ title: "DMart", amount: "100" }),
          from_lines: [line({ name: "HDFC", amount: "100", icon: "banknote", posted_on: "2026-11-20" })],
          to_lines: [line({ name: "Food", amount: "70", account_id: null }), line({ name: "Rent", account_id: null })],
          categories: {
            transaction_id: ID,
            kind: "expense",
            total: "100.00",
            split: "70.00",
            left: "30.00",
            parts: [{ category_id: "f", name: "Food", icon: "utensils", amount: "70.00" }],
            editable: true,
          },
          envelopes: {
            transaction_id: ID,
            direction: "out",
            flow: "100.00",
            split: "100.00",
            left: "0.00",
            parts: [{ envelope_id: "e", name: "Eating out", amount: "100.00", balance: "-250.00" }],
            dues: "0.00",
          },
        }),
      ],
    });
    expect(await screen.findByRole("heading", { name: "DMart" })).toBeInTheDocument();
    expect(screen.getByText("Today, 13 Nov")).toBeInTheDocument();
    expect(screen.getByText("Expense,")).toBeInTheDocument();
    const from = screen.getByRole("region", { name: "Account" });
    expect(within(from).getByRole("link")).toHaveTextContent(/^HDFCon 20 Nov$/);
    const category = screen.getByRole("region", { name: "Category" });
    expect(within(category).getByRole("button", { name: /^Food/ })).toHaveTextContent(/^Food\D*70$/);
    expect(within(category).getByRole("button", { name: /^Choose a category/ })).toHaveTextContent(/30$/);
    const envelope = screen.getByRole("region", { name: "Envelope" });
    expect(within(envelope).getByRole("button")).toHaveTextContent(/^Eating out.*250 short$/);
    expect(screen.queryByRole("region", { name: "Into" })).not.toBeInTheDocument();
  });

  it("puts money in where it went first, with what is in no envelope in Unallocated", async () => {
    sheet({
      [PATH]: [
        200,
        details({
          row: row({ title: "Refund", kind: "income" }),
          from_lines: [line({ name: "Food", account_id: null })],
          to_lines: [line({ name: "HDFC", icon: "banknote" })],
          envelopes: { ...details().envelopes, direction: "in" },
        }),
      ],
    });
    expect(await screen.findByRole("region", { name: "Account" })).toHaveTextContent("HDFC");
    expect(screen.getByRole("region", { name: "Envelope" })).toHaveTextContent(/Unallocated$/);
    expect(screen.queryByText("Choose")).not.toBeInTheDocument();
  });

  it("says a card's payment came out of Credit Dues, and opens a related entry", async () => {
    const { onOpen } = sheet({
      [PATH]: [
        200,
        details({
          row: row({ title: "Card bill", kind: "transfer", amount: "597.00" }),
          to_lines: [line({ name: "Card", icon: "credit-card", account_id: "c" })],
          categories: { ...details().categories, kind: "none", parts: [], editable: false },
          envelopes: { ...details().envelopes, direction: "none", flow: "0.00", left: "0.00", dues: "597.00" },
          related: [row({ id: "r1", title: "Late fee", amount: "50" })],
        }),
      ],
    });
    expect(await screen.findByRole("region", { name: "Envelope" })).toHaveTextContent(/Credit Dues$/);
    expect(screen.queryByRole("region", { name: "Category" })).not.toBeInTheDocument();
    await userEvent.click(within(screen.getByRole("region", { name: "Related" })).getByRole("button"));
    expect(onOpen).toHaveBeenCalledWith("r1");
  });

  it("opens the split editor from a category or an envelope", async () => {
    sheet({ [PATH]: [200, details()], "/api/categories/": [200, []] });
    const category = await screen.findByRole("region", { name: "Category" });
    await userEvent.click(within(category).getByRole("button", { name: /^Food/ }));
    expect(screen.queryByRole("region", { name: "Category" })).not.toBeInTheDocument();
  });

  it("ends with the note: where an entry came from and who added it are not shown", async () => {
    sheet({
      [PATH]: [200, details({ comment: "For Mum", source: "gmail", added_by: "Claude", changed_by: "Claude" })],
    });
    expect(await screen.findByRole("region", { name: "Note" })).toHaveTextContent("For Mum");
    for (const name of ["Source", "Added", "Changed"]) {
      expect(screen.queryByRole("region", { name })).not.toBeInTheDocument();
    }
  });

  it("asks before deleting, and does nothing when the answer is no", async () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValue(false);
    const { fetch } = sheet({ [PATH]: [200, details()] });
    await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
    expect(ask).toHaveBeenCalledWith("Delete this transaction? Account balances will change. This cannot be undone.");
    expect(calledPaths(fetch)).not.toContain(`/api/transactions/${ID}`);
  });

  it("deletes for good when asked, closes and says so", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const { onClose } = sheet({ [PATH]: [200, details()], [`/api/transactions/${ID}`]: [204, null] });
    await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
    await vi.waitFor(() => {
      expect(onClose).toHaveBeenCalled();
    });
    expect(await screen.findByText("Transaction deleted")).toBeInTheDocument();
  });

  it("a refused delete is explained in the sheet", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    sheet({
      [PATH]: [200, details()],
      [`/api/transactions/${ID}`]: [400, { detail: "this entry belongs to a contact: change it from their page!" }],
    });
    await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("this entry belongs to a contact");
  });

  it("an entry made through a contact only leads to their page", async () => {
    sheet({ [PATH]: [200, details({ contact: { id: "p1", name: "Ada" }, loan_like: false })] });
    expect(await screen.findByRole("link", { name: "Open Ada" })).toHaveAttribute("href", "/contacts/p1");
    expect(screen.queryByRole("link", { name: "Edit" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
  });

  it("offers Edit, Repeat and Related for an ordinary entry", async () => {
    sheet({ [PATH]: [200, details()] });
    expect(await screen.findByRole("link", { name: "Edit" })).toHaveAttribute(
      "href",
      `/transactions/${ID}/edit?back=${encodeURIComponent("/transactions")}`,
    );
    expect(screen.getByRole("link", { name: "Repeat" })).toHaveAttribute("href", `/transactions/new?repeat=${ID}`);
    expect(screen.getByRole("link", { name: "Related" })).toHaveAttribute("href", `/transactions/new?related=${ID}`);
  });

  it("Edit comes back to the page the sheet was opened over, without the sheet", async () => {
    sheet({ [PATH]: [200, details()] }, vi.fn(), "/accounts/abc?month=2026-10");
    expect(await screen.findByRole("link", { name: "Edit" })).toHaveAttribute(
      "href",
      `/transactions/${ID}/edit?back=${encodeURIComponent("/accounts/abc?month=2026-10")}`,
    );
  });

  it("closes when the entry cannot be loaded", async () => {
    const { onClose } = sheet({ [PATH]: [404, { detail: "transaction not found" }] });
    await vi.waitFor(() => {
      expect(onClose).toHaveBeenCalled();
    });
  });
});

describe("splitting from the sheet", () => {
  it("takes the slip's place, and going back brings the slip again", async () => {
    sheet({ [PATH]: [200, details()], "/api/categories/": [200, []] });
    await userEvent.click(
      within(await screen.findByRole("region", { name: "Category" })).getByRole("button", { name: /Food/ }),
    );
    await userEvent.click(await screen.findByRole("button", { name: "Back to the entry" }));
    expect(await screen.findByRole("region", { name: "Category" })).toBeInTheDocument();
  });
});
