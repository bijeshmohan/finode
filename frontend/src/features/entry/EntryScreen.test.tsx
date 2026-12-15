import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { pickKind } from "../../test/kinds";
import { type Answers, calledPaths, renderInApp, SIGNED_IN } from "../../test/render";
import { EntryScreen } from "./EntryScreen";
import { ids, view } from "./fixtures";
import type { EntryFormView } from "./queries";

const SAVED: Answers = { "/api/entries": [201, { transaction_id: "t1", recorded: "transaction" }] };

async function screenWith(form: EntryFormView = view(), answers: Answers = SAVED, transactionId?: string) {
  const rendered = renderInApp(<EntryScreen form={form} categories {...(transactionId ? { transactionId } : {})} />, {
    ...SIGNED_IN,
    ...answers,
  });
  await screen.findByLabelText("Amount");
  return rendered;
}

async function choose(side: string, label: string) {
  await userEvent.click(screen.getByRole("button", { name: new RegExp(`^${side}`) }));
  await userEvent.click(await screen.findByRole("button", { name: new RegExp(label) }));
}

async function bodySent(fetch: ReturnType<typeof renderInApp>["fetch"]) {
  const call = fetch.mock.calls.find(([request]) => new URL(request.url).pathname.startsWith("/api/entries"));
  if (!call) throw new Error("nothing was sent");
  return (await call[0].clone().json()) as Record<string, unknown>;
}

describe("the Add screen", () => {
  it("saves an expense as the rows the person chose", async () => {
    const { fetch } = await screenWith();
    await userEvent.type(screen.getByLabelText("Amount"), "30");
    await choose("Paid from", "Bank");
    await choose("Spent on", "Food");
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries");
    });
    expect(await bodySent(fetch)).toMatchObject({
      kind: "expense",
      rows: [
        { choice: ids.bank, side: "credit", amount: "30.00" },
        { choice: ids.food, side: "debit", amount: "30.00" },
      ],
    });
  });

  it("tapping the chosen kind again offers every account", async () => {
    await screenWith();
    await pickKind("Expense");
    expect(screen.getByRole("button", { name: "Kind: Other" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^From/ }));
    expect(await screen.findByRole("heading", { name: "People" })).toBeInTheDocument();
  });

  it("a choice survives a kind that still offers it and goes with one that does not", async () => {
    await screenWith();
    await choose("Paid from", "Bank");
    await pickKind("Transfer");
    expect(screen.getByRole("button", { name: /^From/ })).toHaveTextContent("Bank");
    await pickKind("Income");
    expect(screen.getByRole("button", { name: /^Earned from/ })).not.toHaveTextContent("Bank");
  });

  it("a transfer can swap its sides, an expense cannot", async () => {
    await screenWith();
    expect(screen.queryByRole("button", { name: "Swap From and To" })).not.toBeInTheDocument();
    await pickKind("Transfer");
    await choose("From", "Bank");
    await userEvent.click(screen.getByRole("button", { name: "Swap From and To" }));
    expect(screen.getByRole("button", { name: /^To/ })).toHaveTextContent("Bank");
  });

  it("a transfer between two accounts asks for no category", async () => {
    await screenWith();
    await pickKind("Transfer");
    await choose("From", "Bank");
    await choose("To", "Amex");
    expect(screen.queryByRole("button", { name: /^Category/ })).not.toBeInTheDocument();
  });

  it("money into a Reserve says what it was for, and the category goes on that row", async () => {
    const { fetch } = await screenWith();
    await pickKind("Transfer");
    await userEvent.type(screen.getByLabelText("Amount"), "500");
    await choose("From", "Bank");
    await choose("To", "Index fund");
    await userEvent.click(screen.getByRole("button", { name: /^What for/ }));
    expect(screen.queryByRole("heading", { name: "Income" })).not.toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: /EMI/ }));
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries");
    });
    expect(await bodySent(fetch)).toMatchObject({
      rows: [
        { choice: ids.bank, side: "credit", category_id: null },
        { choice: ids.fund, side: "debit", category_id: ids.emi },
      ],
    });
  });

  it("money out of a Loan into the bank asks where it came from, from the earning categories", async () => {
    await screenWith();
    await pickKind("Transfer");
    await choose("From", "Home loan");
    await choose("To", "Bank");
    await userEvent.click(screen.getByRole("button", { name: /^Where from/ }));
    expect(await screen.findByRole("heading", { name: "Income" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Expenses" })).not.toBeInTheDocument();
  });

  it("lending to a person can stay outside the budget, saying what it was for", async () => {
    const { fetch } = await screenWith();
    await pickKind("Transfer");
    await userEvent.type(screen.getByLabelText("Amount"), "50000");
    await choose("From", "Bank");
    await choose("To", "Ada");
    expect(screen.queryByRole("button", { name: /^What for/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "Outside the budget" }));
    expect(screen.getByTestId("outside-note")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^What for/ }));
    await userEvent.click(await screen.findByRole("button", { name: /EMI/ }));
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries");
    });
    expect(await bodySent(fetch)).toMatchObject({
      outside: true,
      rows: [
        { choice: ids.bank, side: "credit", category_id: null },
        { choice: ids.ada, side: "debit", category_id: ids.emi },
      ],
    });
  });

  it("without a person there is no Inside or Outside choice", async () => {
    await screenWith();
    await pickKind("Transfer");
    await choose("From", "Bank");
    await choose("To", "Index fund");
    expect(screen.queryByRole("radio", { name: "Outside the budget" })).not.toBeInTheDocument();
  });

  it("two quick taps on Save send one entry", async () => {
    const { fetch } = await screenWith(view(), { "/api/entries": "never" });
    await userEvent.type(screen.getByLabelText("Amount"), "30");
    await choose("Paid from", "Bank");
    await choose("Spent on", "Food");
    const form = screen.getByRole("button", { name: /^Save/ }).closest("form");
    if (!form) throw new Error("no form");
    fireEvent.submit(form);
    fireEvent.submit(form);
    await waitFor(() => {
      expect(calledPaths(fetch).filter((p) => p === "/api/entries")).toHaveLength(1);
    });
  });

  it("a refusal shows the server's words and keeps what was typed", async () => {
    await screenWith(view(), { "/api/entries": [400, { detail: "every posting needs an account!" }] });
    await userEvent.type(screen.getByLabelText("Amount"), "30");
    await choose("Paid from", "Bank");
    await choose("Spent on", "Food");
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("every posting needs an account!");
    expect(screen.getByLabelText("Amount")).toHaveValue("30.00"); // kept, and written out whole on leaving it
  });

  it("an edit starts from what was recorded and saves changes in place", async () => {
    const { fetch } = await screenWith(
      view({
        editing: true,
        total: "30.00",
        from_rows: [{ choice: ids.bank, amount: "30.00", category_id: null, posted_on: null }],
        to_rows: [{ choice: ids.food, amount: "30.00", category_id: null, posted_on: null }],
      }),
      { "/api/entries/t9": [200, { transaction_id: "t9", recorded: "transaction" }] },
      "t9",
    );
    expect(screen.getByLabelText("Amount")).toHaveValue("30.00");
    expect(screen.getByRole("button", { name: /^Paid from/ })).toHaveTextContent("Bank");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries/t9");
    });
  });

  it("an edit keeps each line's own posting date", async () => {
    const { fetch } = await screenWith(
      view({
        editing: true,
        total: "30.00",
        from_rows: [{ choice: ids.bank, amount: "30.00", category_id: null, posted_on: "2026-11-02" }],
        to_rows: [{ choice: ids.food, amount: "30.00", category_id: null, posted_on: null }],
      }),
      { "/api/entries/t9": [200, { transaction_id: "t9", recorded: "transaction" }] },
      "t9",
    );
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    const rows = (await bodySent(fetch)).rows as { side: string; posted_on?: string | null }[];
    expect(rows.find((row) => row.side === "credit")?.posted_on).toBe("2026-11-02");
    expect(rows.find((row) => row.side === "debit")?.posted_on ?? null).toBeNull();
  });
});

function nth(found: HTMLElement[], index: number): HTMLElement {
  const element = found[index];
  if (!element) throw new Error(`no element ${String(index)}`);
  return element;
}

const INR: Answers = { "/api/profile/": [200, { default_currency: "INR" }] };

async function settings(index: number, amount: string | null, date?: string) {
  await userEvent.click(nth(screen.getAllByRole("button", { name: "Amount and date" }), index));
  const sheet = await screen.findByRole("dialog");
  if (amount !== null) {
    const field = within(sheet).getByLabelText("Amount");
    await userEvent.clear(field);
    await userEvent.type(field, amount);
  }
  if (date !== undefined) fireEvent.change(within(sheet).getByLabelText("Date"), { target: { value: date } });
  await userEvent.click(within(sheet).getByRole("button", { name: "Done" }));
}

describe("several lines on a side", () => {
  it("typing less in a row adds a row with what is left", async () => {
    await screenWith(view(), { ...SAVED, ...INR });
    await userEvent.type(screen.getByLabelText("Amount"), "1000");
    await choose("Paid from", "Bank");
    await choose("Spent on", "Food");
    await settings(1, "600");
    const spent = screen.getAllByRole("button", { name: /^Spent on/ });
    expect(spent).toHaveLength(2);
    expect(spent[0]).toHaveTextContent("600");
    expect(spent[1]).toHaveTextContent("400 left");
  });

  it("removing a row brings the remainder back to one row", async () => {
    await screenWith(view(), { ...SAVED, ...INR });
    await userEvent.type(screen.getByLabelText("Amount"), "1000");
    await choose("Paid from", "Bank");
    await choose("Spent on", "Food");
    await settings(1, "600");
    await userEvent.click(nth(screen.getAllByRole("button", { name: "Amount and date" }), 1));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Remove" }));
    const spent = screen.getAllByRole("button", { name: /^Spent on/ });
    expect(spent).toHaveLength(1);
    expect(spent[0]).not.toHaveTextContent("1,000");
  });

  it("several rows are sent, each with its amount and posting date", async () => {
    const { fetch } = await screenWith(view(), { ...SAVED, ...INR });
    await userEvent.type(screen.getByLabelText("Amount"), "1000");
    await choose("Paid from", "Bank");
    await choose("Spent on", "Food");
    await settings(1, "600");
    await userEvent.click(nth(screen.getAllByRole("button", { name: /^Spent on/ }), 1));
    await userEvent.click(await screen.findByRole("button", { name: /EMI/ }));
    await settings(0, null, "2026-11-20");
    expect(screen.getByRole("button", { name: /^Paid from/ })).toHaveTextContent("Posts 20 Nov");
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect((await bodySent(fetch)).rows).toEqual([
      { choice: ids.bank, side: "credit", amount: "1000.00", category_id: null, posted_on: "2026-11-20" },
      { choice: ids.food, side: "debit", amount: "600.00", category_id: null, posted_on: null },
      { choice: ids.emi, side: "debit", amount: "400.00", category_id: null, posted_on: null },
    ]);
  });

  it("a side that does not add up says so; Save still sends it and shows the server's refusal", async () => {
    const { fetch } = await screenWith(view(), {
      ...INR,
      "/api/entries": [400, { detail: "debits (1,000.00) must equal credits (1,200.00)!" }],
    });
    await userEvent.type(screen.getByLabelText("Amount"), "1000");
    await choose("Paid from", "Bank");
    await choose("Spent on", "Food");
    await settings(0, "1200");
    expect(await screen.findByText("200 INR over")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("debits (1,000.00) must equal credits (1,200.00)!");
    expect(calledPaths(fetch)).toContain("/api/entries");
  });

  it("the date is asked only on an account, and Remove only when the side has several rows", async () => {
    await screenWith(view(), { ...SAVED, ...INR });
    await userEvent.type(screen.getByLabelText("Amount"), "1000");
    await choose("Paid from", "Bank");
    await choose("Spent on", "Food");
    await userEvent.click(nth(screen.getAllByRole("button", { name: "Amount and date" }), 0));
    let sheet = await screen.findByRole("dialog");
    expect(within(sheet).getByLabelText("Date")).toHaveValue("2026-11-13");
    expect(within(sheet).queryByRole("button", { name: "Remove" })).not.toBeInTheDocument();
    await userEvent.click(within(sheet).getByRole("button", { name: "Done" }));
    await userEvent.click(nth(screen.getAllByRole("button", { name: "Amount and date" }), 1));
    sheet = await screen.findByRole("dialog");
    expect(within(sheet).queryByLabelText("Date")).not.toBeInTheDocument();
  });
});

describe("the bold Add page (2026-12-13)", () => {
  it("saves an expense with no category, to be filed later", async () => {
    const { fetch } = await screenWith();
    await userEvent.type(screen.getByLabelText("Amount"), "30");
    await choose("Paid from", "Bank");
    expect(screen.getByText("Later is fine")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries");
    });
    expect(await bodySent(fetch)).toMatchObject({
      kind: "expense",
      rows: [
        { choice: ids.bank, side: "credit", amount: "30.00" },
        { choice: null, side: "debit", amount: "30.00" },
      ],
    });
  });

  it("opens in the kind chosen on the + sheet, in that kind's colour", async () => {
    renderInApp(<EntryScreen form={view()} startKind="income" />, { ...SIGNED_IN, ...SAVED });
    expect(await screen.findByRole("button", { name: "Kind: Income" })).toBeInTheDocument();
    expect(document.querySelector("[data-entry-kind]")).toHaveAttribute("data-entry-kind", "income");
  });

  it("brings its own keypad on a touch screen", async () => {
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: query === "(pointer: coarse)",
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }));
    try {
      await screenWith();
      for (const key of ["1", "2", "0", "0", "Decimal point", "5"]) {
        await userEvent.click(screen.getByRole("button", { name: key }));
      }
      expect(screen.getByLabelText("Amount")).toHaveValue("1,200.5");
      await userEvent.click(screen.getByRole("button", { name: "Delete a digit" }));
      expect(screen.getByLabelText("Amount")).toHaveValue("1,200.");
      expect(screen.getByLabelText("Amount")).toHaveAttribute("inputmode", "none");
    } finally {
      vi.unstubAllGlobals();
    }
  });
});

describe("recording without categories (2026-12-15)", () => {
  async function plainScreen(form: EntryFormView = view()) {
    const rendered = renderInApp(<EntryScreen form={form} />, { ...SIGNED_IN, ...SAVED, ...INR });
    await screen.findByLabelText("Amount");
    return rendered;
  }

  it("a new expense asks for no category and is saved to be filed later", async () => {
    const { fetch } = await plainScreen();
    expect(screen.queryByRole("button", { name: /^Spent on/ })).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Amount"), "30");
    await choose("Paid from", "Bank");
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect((await bodySent(fetch)).rows).toEqual([
      { choice: ids.bank, side: "credit", amount: "30.00", category_id: null, posted_on: null },
      { choice: null, side: "debit", amount: "30.00", category_id: null, posted_on: null },
    ]);
  });

  it("money into a Reserve asks nothing of it either", async () => {
    await plainScreen(view({ kind: "transfer" }));
    await userEvent.type(screen.getByLabelText("Amount"), "500");
    await choose("From", "Bank");
    await choose("To", "Index fund");
    expect(screen.queryByText("What for")).not.toBeInTheDocument();
  });

  it("Select in the picker puts several accounts on one side, each with its own amount and day", async () => {
    const { fetch } = await plainScreen(view({ kind: "income" }));
    await userEvent.type(screen.getByLabelText("Amount"), "1000");
    await userEvent.click(screen.getByRole("button", { name: /^Paid into/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Select" }));
    await userEvent.click(screen.getByRole("button", { name: /Bank/ }));
    await userEvent.click(screen.getByRole("button", { name: /Index fund/ }));
    expect(screen.getByText("2 selected")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Done" }));
    // The first account's amount is asked at once; the other takes the rest.
    const sheet = await screen.findByRole("dialog");
    const field = within(sheet).getByLabelText("Amount");
    await userEvent.clear(field);
    await userEvent.type(field, "880");
    fireEvent.change(within(sheet).getByLabelText("Date"), { target: { value: "2026-11-14" } });
    await userEvent.click(within(sheet).getByRole("button", { name: "Done" }));
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect((await bodySent(fetch)).rows).toEqual([
      { choice: null, side: "credit", amount: "1000.00", category_id: null, posted_on: null },
      { choice: ids.bank, side: "debit", amount: "880.00", category_id: null, posted_on: "2026-11-14" },
      { choice: ids.fund, side: "debit", amount: "120.00", category_id: null, posted_on: null },
    ]);
  });
});
