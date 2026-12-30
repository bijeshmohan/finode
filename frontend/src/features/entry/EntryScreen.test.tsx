import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { fromMenu, pickKind } from "../../test/kinds";
import { type Answers, calledPaths, renderInApp, SIGNED_IN } from "../../test/render";
import { EntryScreen } from "./EntryScreen";
import { envelopeIds, ids, view } from "./fixtures";
import type { EntryFormView } from "./queries";

const SAVED: Answers = { "/api/entries": [201, { transaction_id: "t1", recorded: "transaction" }] };

async function screenWith(form: EntryFormView = view(), answers: Answers = SAVED, transactionId?: string) {
  const rendered = renderInApp(<EntryScreen form={form} {...(transactionId ? { transactionId } : {})} />, {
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
  it("saves an expense as the rows the contact chose", async () => {
    const { fetch } = await screenWith();
    await userEvent.type(screen.getByLabelText("Amount"), "30");
    await choose("From", "Bank");
    await choose("Category", "Food");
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
    expect(await screen.findByRole("heading", { name: "Contacts" })).toBeInTheDocument();
  });

  it("a choice survives a kind that still offers it and goes with one that does not", async () => {
    await screenWith();
    await choose("From", "Bank");
    await pickKind("Transfer");
    expect(screen.getByRole("button", { name: /^From/ })).toHaveTextContent("Bank");
    await pickKind("Income");
    expect(screen.getByRole("button", { name: /^Category/ })).not.toHaveTextContent("Bank");
  });

  it("a transfer can swap its sides, an expense cannot", async () => {
    await screenWith();
    await userEvent.click(screen.getByRole("button", { name: "More" }));
    expect(screen.queryByRole("button", { name: "Swap From and To" })).not.toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("button", { name: "Swap From and To" })).not.toBeInTheDocument();
    await pickKind("Transfer");
    await choose("From", "Bank");
    await fromMenu("Swap From and To");
    expect(screen.getByRole("button", { name: /^To/ })).toHaveTextContent("Bank");
  });

  it("a transfer between two accounts asks for no category", async () => {
    await screenWith();
    await pickKind("Transfer");
    await choose("From", "Bank");
    await choose("To", "Amex");
    expect(screen.queryByRole("button", { name: /^Category/ })).not.toBeInTheDocument();
  });

  it("money into a Reserve is a plain transfer: no row asks what it was for (2026-12-19)", async () => {
    const { fetch } = await screenWith();
    await pickKind("Transfer");
    await userEvent.type(screen.getByLabelText("Amount"), "500");
    await choose("From", "Bank");
    await choose("To", "Index fund");
    expect(screen.queryByRole("button", { name: /^What for/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries");
    });
    expect(await bodySent(fetch)).toMatchObject({
      rows: [
        { choice: ids.bank, side: "credit", category_id: null },
        { choice: ids.fund, side: "debit", category_id: null },
      ],
    });
  });

  it("lending to a contact can stay outside the budget, a transfer with no category", async () => {
    const { fetch } = await screenWith();
    await pickKind("Transfer");
    await userEvent.type(screen.getByLabelText("Amount"), "50000");
    await choose("From", "Bank");
    await choose("To", "Ada");
    expect(screen.queryByRole("button", { name: /^What for/ })).not.toBeInTheDocument();
    const inside = screen.getByRole("switch", { name: "Inside budget" });
    expect(inside).toBeChecked();
    expect(screen.queryByRole("button", { name: /^Envelope/ })).not.toBeInTheDocument();
    await userEvent.click(inside);
    expect(inside).not.toBeChecked();
    // The switch and the envelopes have a card of their own.
    expect(within(screen.getByTestId("entry-card")).queryByText("Envelope")).not.toBeInTheDocument();
    await choose("Envelope", "Eating");
    expect(screen.queryByRole("button", { name: /^What for/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries");
    });
    expect(await bodySent(fetch)).toMatchObject({
      outside: true,
      envelopes: [{ envelope_id: envelopeIds.eating, amount: "50000.00" }],
      rows: [
        { choice: ids.bank, side: "credit", category_id: null },
        { choice: ids.ada, side: "debit", category_id: null },
      ],
    });
  });

  it("without a contact nothing asks whether it is inside the budget", async () => {
    await screenWith();
    await pickKind("Transfer");
    await choose("From", "Bank");
    await choose("To", "Index fund");
    expect(screen.queryByRole("switch")).not.toBeInTheDocument();
  });

  it("two quick taps on Save send one entry", async () => {
    const { fetch } = await screenWith(view(), { "/api/entries": "never" });
    await userEvent.type(screen.getByLabelText("Amount"), "30");
    await choose("From", "Bank");
    await choose("Category", "Food");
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
    await choose("From", "Bank");
    await choose("Category", "Food");
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("every posting needs an account!");
    expect(screen.getByLabelText("Amount")).toHaveValue("30"); // kept, the short way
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
    expect(screen.getByLabelText("Amount")).toHaveValue("30");
    expect(screen.getByRole("button", { name: /^From/ })).toHaveTextContent("Bank");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries/t9");
    });
  });

  it("an edit of an entry on plain Expenses starts with no category chosen", async () => {
    // Uncategorised is the root itself, which no picker offers.
    const row = (choice: string) => ({ choice, amount: "30", category_id: null, posted_on: null });
    const { fetch } = await screenWith(
      view({
        editing: true,
        total: "30",
        from_rows: [row(ids.bank)],
        to_rows: [row("00000000-0000-4000-8000-0000000000ff")],
      }),
      { "/api/entries/t1": [200, { transaction_id: "t1", recorded: "transaction" }] },
      "t1",
    );
    expect(screen.getByRole("button", { name: /^Category/ })).toHaveTextContent("Optional");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    const { rows } = (await bodySent(fetch)) as { rows: { choice: string | null }[] };
    expect(rows.map((r) => r.choice)).toEqual([ids.bank, null]);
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

const INR: Answers = { "/api/profile/": [200, { default_currency: "INR" }] };

/** Choose several for a part: Select, tick, Done. */
async function chooseSeveral(part: string, ...labels: string[]) {
  await userEvent.click(screen.getByRole("button", { name: new RegExp(`^${part}`) }));
  await userEvent.click(await screen.findByRole("button", { name: "Select" }));
  for (const label of labels) await userEvent.click(screen.getByRole("button", { name: new RegExp(label) }));
  await userEvent.click(screen.getByRole("button", { name: "Done" }));
}

async function type(name: string, amount: string) {
  const field = screen.getByLabelText(`Amount for ${name}`);
  await userEvent.clear(field);
  await userEvent.type(field, amount);
}

describe("several in one part", () => {
  it("each has its amount, the last takes the rest and follows the total", async () => {
    const { fetch } = await screenWith(view(), { ...SAVED, ...INR });
    await userEvent.type(screen.getByLabelText("Amount"), "1740");
    await choose("From", "Bank");
    await chooseSeveral("Category", "Food", "EMI");
    expect(screen.getByLabelText("Amount for Food")).toHaveFocus();
    await type("Food", "1200");
    expect(screen.getByLabelText("Amount for EMI")).toHaveValue("540");
    await userEvent.clear(screen.getByLabelText("Amount"));
    await userEvent.type(screen.getByLabelText("Amount"), "2000");
    expect(screen.getByLabelText("Amount for EMI")).toHaveValue("800");
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect((await bodySent(fetch)).rows).toEqual([
      { choice: ids.bank, side: "credit", amount: "2000.00", category_id: null, posted_on: null },
      { choice: ids.food, side: "debit", amount: "1200.00", category_id: null, posted_on: null },
      { choice: ids.emi, side: "debit", amount: "800.00", category_id: null, posted_on: null },
    ]);
  });

  it("the rows draw closer together once there are more than five", async () => {
    await screenWith();
    await userEvent.type(screen.getByLabelText("Amount"), "900");
    const roomy = screen.getByTestId("entry-card").className;
    await chooseSeveral("From", "Bank", "Visa", "Amex");
    await chooseSeveral("Category", "Food", "EMI");
    expect(screen.getByTestId("entry-card").className).not.toBe(roomy);
    expect(screen.getByTestId("entry-card").className).toContain("dense");
  });

  it("typing less leaves some for later, on purpose", async () => {
    const { fetch } = await screenWith(view(), { ...SAVED, ...INR });
    await userEvent.type(screen.getByLabelText("Amount"), "1000");
    await choose("From", "Bank");
    await chooseSeveral("Category", "Food", "EMI");
    await type("Food", "600");
    await type("EMI", "300");
    const rows = screen.getAllByRole("button", { name: /^Category/ });
    expect(rows).toHaveLength(3);
    expect(rows[2]).toHaveTextContent("No category");
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect((await bodySent(fetch)).rows).toContainEqual(
      expect.objectContaining({ choice: null, side: "debit", amount: "100.00" }),
    );
  });

  it("opening a part that has several shows them ticked: unticking takes one off", async () => {
    await screenWith(view(), { ...SAVED, ...INR });
    await userEvent.type(screen.getByLabelText("Amount"), "1000");
    await chooseSeveral("Category", "Food", "EMI");
    await userEvent.click(screen.getByRole("button", { name: /^Category Food/ }));
    expect(await screen.findByText("2 selected")).toBeInTheDocument();
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: /EMI/ }));
    await userEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(screen.getAllByRole("button", { name: /^Category/ })).toHaveLength(1);
    expect(screen.queryByLabelText("Amount for Food")).not.toBeInTheDocument();
  });

  it("a part that goes over says so; Save still sends it and shows the server's refusal", async () => {
    const { fetch } = await screenWith(view(), {
      ...INR,
      "/api/entries": [400, { detail: "debits (1,200.00) must equal credits (1,000.00)!" }],
    });
    await userEvent.type(screen.getByLabelText("Amount"), "1000");
    await choose("From", "Bank");
    await chooseSeveral("Category", "Food", "EMI");
    await type("EMI", "200");
    await type("Food", "1000");
    expect(await screen.findByText("200 INR over")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("debits (1,200.00) must equal credits (1,000.00)!");
    expect(calledPaths(fetch)).toContain("/api/entries");
  });

  it("several accounts, each with its own amount and its own day", async () => {
    const { fetch } = await screenWith(view({ kind: "income" }), { ...SAVED, ...INR });
    await userEvent.type(screen.getByLabelText("Amount"), "1000");
    await chooseSeveral("Into", "Bank", "Index fund");
    await type("Bank", "880");
    await fromMenu("Posting day");
    fireEvent.change(await screen.findByLabelText("Bank posts it on"), { target: { value: "2026-11-14" } });
    await userEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(screen.getByRole("button", { name: /^Into Bank/ })).toHaveTextContent("Posts 14 Nov");
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect(await bodySent(fetch)).toMatchObject({
      rows: [
        { choice: null, side: "credit", amount: "1000.00", posted_on: null },
        { choice: ids.bank, side: "debit", amount: "880.00", posted_on: "2026-11-14" },
        { choice: ids.fund, side: "debit", amount: "120.00", posted_on: null },
      ],
      envelopes: [],
    });
  });
});

describe("the envelope (2026-12-24)", () => {
  it("is optional, says what it would hold, and is sent with the entry", async () => {
    const { fetch } = await screenWith(view(), { ...SAVED, ...INR });
    expect(screen.getByRole("button", { name: /^Envelope/ })).toHaveTextContent("Optional");
    await userEvent.type(screen.getByLabelText("Amount"), "300");
    await choose("From", "Bank");
    await userEvent.click(screen.getByRole("button", { name: /^Envelope/ }));
    const sheet = await screen.findByRole("dialog");
    expect(within(sheet).getByRole("button", { name: /^Eating/ })).toHaveTextContent("₹1,000 left");
    expect(within(sheet).getByRole("button", { name: /^Rent/ })).toHaveTextContent("₹120 short");
    await userEvent.click(within(sheet).getByRole("button", { name: /^Eating/ }));
    expect(screen.getByRole("button", { name: /^Envelope/ })).toHaveTextContent("Eating ₹700 left");
    await userEvent.clear(screen.getByLabelText("Amount"));
    await userEvent.type(screen.getByLabelText("Amount"), "1240");
    expect(screen.getByRole("button", { name: /^Envelope/ })).toHaveTextContent("Eating ₹240 short");
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect((await bodySent(fetch)).envelopes).toEqual([{ envelope_id: envelopeIds.eating, amount: "1240.00" }]);
  });

  it("covers only what left the budget, and says how much", async () => {
    const { fetch } = await screenWith(view(), { ...SAVED, ...INR });
    await userEvent.type(screen.getByLabelText("Amount"), "1000");
    await chooseSeveral("From", "Bank", "Index fund");
    await type("Bank", "200");
    await choose("Envelope", "Eating");
    const card = screen.getByTestId("entry-card");
    expect(within(card).getByRole("heading", { name: "Envelope" }).parentElement).toHaveTextContent("₹200");
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect((await bodySent(fetch)).envelopes).toEqual([{ envelope_id: envelopeIds.eating, amount: "200.00" }]);
  });

  it("money coming in goes to Unallocated by itself; a transfer inside the budget has no envelope", async () => {
    await screenWith(view({ kind: "income" }), { ...SAVED, ...INR });
    expect(screen.getByRole("button", { name: /^Envelope/ })).toHaveTextContent("Unallocated");
    await pickKind("Transfer");
    expect(screen.queryByRole("button", { name: /^Envelope/ })).not.toBeInTheDocument();
    await choose("From", "Bank");
    await choose("To", "Visa");
    expect(screen.queryByRole("button", { name: /^Envelope/ })).not.toBeInTheDocument();
    await choose("To", "Index fund");
    expect(screen.getByRole("button", { name: /^Envelope/ })).toHaveTextContent("Optional");
  });

  it("an edit starts with the entry's envelopes and what they do not cover", async () => {
    const line = (choice: string) => ({ choice, amount: "300.00", category_id: null, posted_on: null });
    const { fetch } = await screenWith(
      view({
        editing: true,
        total: "300.00",
        from_rows: [line(ids.bank)],
        to_rows: [line(ids.food)],
        envelope_rows: [{ envelope_id: envelopeIds.rent, amount: "200.00" }],
      }),
      { ...INR, "/api/entries/t9": [200, { transaction_id: "t9", recorded: "transaction" }] },
      "t9",
    );
    const rows = screen.getAllByRole("button", { name: /^Envelope/ });
    expect(rows.map((r) => r.textContent)).toEqual([
      expect.stringContaining("Rent"),
      expect.stringContaining("No envelope"),
    ]);
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect((await bodySent(fetch)).envelopes).toEqual([{ envelope_id: envelopeIds.rent, amount: "200.00" }]);
  });

  it("a new one can be made from the name typed in the search", async () => {
    const { fetch } = await screenWith(view(), {
      ...SAVED,
      ...INR,
      "/api/envelopes/": [201, { id: envelopeIds.eating, name: "Trips" }],
    });
    await userEvent.click(screen.getByRole("button", { name: /^Envelope/ }));
    await userEvent.type(await screen.findByLabelText("Search or add new"), "Trips");
    await userEvent.click(screen.getByRole("button", { name: "＋ New envelope “Trips”" }));
    expect(within(await screen.findByRole("dialog")).getByLabelText("Name")).toHaveValue("Trips");
    await userEvent.click(screen.getByRole("button", { name: "Add envelope" }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/envelopes/");
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^Envelope/ })).toHaveTextContent("Eating");
    });
  });
});

describe("the form (2026-12-25)", () => {
  it("saves an expense with no category, to be filed later", async () => {
    const { fetch } = await screenWith();
    await userEvent.type(screen.getByLabelText("Amount"), "30");
    await choose("From", "Bank");
    expect(screen.getByRole("button", { name: /^Category/ })).toHaveTextContent("Optional");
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

  it("opens in the kind chosen on the + sheet, in the app's own colours with the kind's mark", async () => {
    renderInApp(<EntryScreen form={view()} startKind="income" />, { ...SIGNED_IN, ...SAVED });
    expect(await screen.findByRole("button", { name: "Kind: Income" })).toBeInTheDocument();
    expect(document.querySelector("[data-kind]")).toHaveAttribute("data-kind", "income");
  });

  it("types the amount on the phone's own number pad, which the rows' amounts ask for too", async () => {
    await screenWith(view(), { ...SAVED, ...INR });
    expect(screen.getByLabelText("Amount")).toHaveFocus();
    expect(screen.getByLabelText("Amount")).toHaveAttribute("inputmode", "decimal");
    await userEvent.type(screen.getByLabelText("Amount"), "900");
    await chooseSeveral("Category", "Food", "EMI");
    expect(screen.getByLabelText("Amount for Food")).toHaveAttribute("inputmode", "decimal");
    expect(screen.queryByRole("group", { name: "Amount keypad" })).not.toBeInTheDocument();
  });

  it("shows a tag, a note or a related entry as a row only once it is said", async () => {
    await screenWith();
    expect(screen.queryByRole("region", { name: "The note" })).not.toBeInTheDocument();
    await fromMenu("Note");
    expect(screen.queryByRole("button", { name: "Note" })).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Note"), "lunch{Enter}");
    expect(screen.getByRole("region", { name: "The note" })).toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Note"));
    await userEvent.tab();
    expect(screen.queryByRole("region", { name: "The note" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Note" })).toBeInTheDocument();
  });
});
