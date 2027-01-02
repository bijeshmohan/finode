import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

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

const chosenKind = () =>
  screen.getAllByRole("radio").find((kind) => kind.getAttribute("aria-checked") === "true")?.textContent;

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

  it("offers every account from the menu, and the switch then has none of the three chosen", async () => {
    await screenWith();
    await pickKind("Expense"); // the one it has: nothing changes
    expect(chosenKind()).toBe("Expense");
    await fromMenu("Offer every account");
    expect(chosenKind()).toBeUndefined();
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

  it("has a switch in the owner's order, in words alone, on the kind the form starts with", async () => {
    await screenWith(view({ kind: "income" }));
    const kinds = within(screen.getByRole("radiogroup", { name: "Kind" })).getAllByRole("radio");
    expect(kinds.map((kind) => kind.textContent)).toEqual(["Income", "Expense", "Transfer"]);
    expect(chosenKind()).toBe("Income");
    expect(document.querySelector("[data-kind]")).toBeNull();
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

describe("what is missing is asked for, and what is done is said", () => {
  it("nothing is sent without an account", async () => {
    const { fetch } = await screenWith();
    await userEvent.type(screen.getByLabelText("Amount"), "30");
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("every posting needs an account!");
    expect(calledPaths(fetch)).not.toContain("/api/entries");
  });

  it("deleting asks first, and says what the server refused", async () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValue(false);
    const { fetch } = await screenWith(
      view({ editing: true, total: "30.00" }),
      { ...SAVED, "/api/transactions/t1": [409, { detail: "This entry is on a settled bill." }] },
      "t1",
    );
    const remove = screen.getByRole("button", { name: "Delete transaction" });
    await userEvent.click(remove);
    expect(calledPaths(fetch)).not.toContain("/api/transactions/t1");
    ask.mockReturnValue(true);
    await userEvent.click(remove);
    expect(await screen.findByRole("alert")).toHaveTextContent("This entry is on a settled bill.");
    ask.mockRestore();
  });

  it("the more menu closes when the screen changes its size, and stays for any key but Escape", async () => {
    await screenWith();
    await userEvent.click(screen.getByRole("button", { name: "More" }));
    await userEvent.keyboard("x");
    expect(screen.getByRole("group", { name: "More to add" })).toBeInTheDocument();
    act(() => {
      window.dispatchEvent(new Event("resize"));
    });
    expect(screen.queryByRole("group", { name: "More to add" })).not.toBeInTheDocument();
  });

  it("many rows are drawn closer together", async () => {
    const line = (choice: string, amount: string) => ({ choice, amount, category_id: null, posted_on: null });
    await screenWith(
      view({
        kind: "other",
        editing: true,
        total: "60.00",
        from_rows: [line(ids.bank, "10.00"), line(ids.card, "20.00"), line(ids.loan, "30.00")],
        to_rows: [line(ids.fund, "10.00"), line(ids.home, "20.00"), line(ids.food, "30.00")],
      }),
      SAVED,
      "t1",
    );
    expect(screen.getByTestId("entry-card").className).toMatch(/dense/);
  });
});

describe("where an entry goes back to, and what it says", () => {
  const shared = { contacts: [{ id: ids.ada, name: "Ada" }] };

  it("a new one goes back where it was opened from; a transfer is just recorded", async () => {
    const { router } = renderInApp(<EntryScreen form={view()} back="/tags" />, {
      ...SIGNED_IN,
      "/api/entries": [201, { transaction_id: "t1", recorded: "transfer" }],
    });
    await screen.findByLabelText("Amount");
    await pickKind("Transfer");
    await userEvent.type(screen.getByLabelText("Amount"), "50");
    await choose("From", "Bank");
    await choose("To", "Amex");
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect(await screen.findByText("Recorded")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/tags");
  });

  it("a shared bill keeps being shared when it turns out to be income, and an edit of it says so", async () => {
    const form = view({
      ...shared,
      mode: "split",
      editing: true,
      total: "900.00",
      from_rows: [{ choice: ids.bank, amount: "900.00", category_id: null, posted_on: null }],
      expense_share: {
        kind: "expense",
        method: "equal",
        self_value: null,
        contacts: [{ contact_id: ids.ada, value: null }],
      },
    });
    const { fetch } = await screenWith(
      form,
      { "/api/entries/t1": [200, { transaction_id: "t1", recorded: "expense" }] },
      "t1",
    );
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect(await screen.findByText("Transaction updated")).toBeInTheDocument();
    expect(await bodySent(fetch)).toMatchObject({ total: "900.00", share: { kind: "expense" } });
    await pickKind("Income");
    expect(chosenKind()).toBe("Income");
  });

  it("a split across categories waits for the share, and says why it can't be worked out", async () => {
    const { fetch } = await screenWith(
      view({
        ...shared,
        mode: "split",
        total: "900.00",
        from_rows: [{ choice: ids.bank, amount: "900.00", category_id: null, posted_on: null }],
        to_rows: [
          { choice: ids.food, amount: "600.00", category_id: null, posted_on: null },
          { choice: ids.emi, amount: "300.00", category_id: null, posted_on: null },
        ],
        expense_share: {
          kind: "expense",
          method: "equal",
          self_value: null,
          contacts: [{ contact_id: ids.ada, value: null }],
        },
      }),
      { ...SAVED, "/api/views/entry-share-preview": [400, { detail: "the shares come to more than the bill!" }] },
    );
    await waitFor(async () => {
      await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
      expect(screen.getAllByRole("alert").at(-1)).toHaveTextContent("the shares come to more than the bill!");
    });
    expect(calledPaths(fetch)).not.toContain("/api/entries");
  });

  it("a shared income with no amount asks the server nothing yet", async () => {
    const { fetch } = await screenWith(view({ ...shared, kind: "income", mode: "split" }));
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(calledPaths(fetch).some((path) => path.includes("preview"))).toBe(false);
  });
});

describe("a currency with no sign of its own", () => {
  it("is named after what is over, and a row's amount is tidied as it is left", async () => {
    await screenWith(view(), { ...SAVED, "/api/profile/": [200, { default_currency: "CHF" }] });
    await userEvent.type(screen.getByLabelText("Amount"), "1000");
    await chooseSeveral("Category", "Food", "EMI");
    await type("Food", "0600.5");
    await userEvent.tab();
    expect(screen.getByLabelText("Amount for Food")).toHaveValue("600.50");
    await type("EMI", "500");
    expect(await screen.findByText("100.50 CHF over")).toBeInTheDocument();
  });

  it("before the currency is known, only the figure is said", async () => {
    await screenWith(view());
    await userEvent.type(screen.getByLabelText("Amount"), "1000");
    await chooseSeveral("Category", "Food", "EMI");
    await type("Food", "1200");
    expect(await screen.findByText("200 over")).toBeInTheDocument();
  });
});

describe("any account on either side", () => {
  it("a new one made from the To side starts as spending, and from the From side as an account", async () => {
    await screenWith();
    await fromMenu("Offer every account");
    for (const [side, title] of [
      ["To", "New category"],
      ["From", "New account"],
    ] as const) {
      await userEvent.click(screen.getByRole("button", { name: new RegExp(`^${side}`) }));
      await userEvent.type(await screen.findByLabelText("Search or add new"), "Brand new");
      await userEvent.click(await screen.findByRole("button", { name: /Brand new/ }));
      expect(await screen.findByRole("dialog", { name: title })).toBeInTheDocument();
      fireEvent(screen.getByRole("dialog", { name: title }), new Event("cancel", { cancelable: true }));
    }
  });
});

describe("the usual accounts", () => {
  const usual_accounts = {
    expense: [ids.card, ids.bank, ids.fund, ids.loan],
    income: [ids.bank],
    transfer_from: [ids.bank, ids.card],
    transfer_to: [ids.bank, ids.fund, ids.home, ids.card],
  };
  const usual = (side: string) => within(screen.getByRole("group", { name: `Usual accounts, ${side}` }));
  const offered = (side: string) =>
    usual(side)
      .getAllByRole("button")
      .map((account) => account.textContent);

  it("an expense is an amount, an account and Save", async () => {
    const { fetch } = await screenWith(view({ usual_accounts }));
    await userEvent.type(screen.getByLabelText("Amount"), "30");
    expect(offered("From"), "three, and nothing is chosen for the person").toEqual(["Visa", "Bank", "Index fund"]);
    await userEvent.click(usual("From").getByRole("button", { name: "Visa" }));
    expect(screen.queryByRole("group", { name: "Usual accounts, From" })).toBeNull();
    expect(screen.getByRole("button", { name: /^From/ })).toHaveTextContent("Visa");
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries");
    });
    expect(await bodySent(fetch)).toMatchObject({ rows: [{ choice: ids.card, side: "credit" }, { side: "debit" }] });
  });

  it("All opens the whole list", async () => {
    await screenWith(view({ usual_accounts }));
    await userEvent.click(screen.getByRole("button", { name: "From: All accounts" }));
    const list = await screen.findByRole("dialog", { name: "From" });
    await userEvent.click(within(list).getByRole("button", { name: /Home loan/ }));
    expect(screen.getByRole("button", { name: /^From/ })).toHaveTextContent("Home loan");
  });

  it("a transfer offers them on both sides, never the one the other side has", async () => {
    await screenWith(view({ usual_accounts, kind: "transfer" }));
    expect([offered("From"), offered("To")]).toEqual([
      ["Bank", "Visa"],
      ["Bank", "Index fund", "Home loan"],
    ]);
    await userEvent.click(usual("From").getByRole("button", { name: "Bank" }));
    expect(offered("To")).toEqual(["Index fund", "Home loan", "Visa"]);
  });

  it("the account goes along between an expense and an income", async () => {
    await screenWith(view({ usual_accounts }));
    await userEvent.click(usual("From").getByRole("button", { name: "Visa" }));
    await pickKind("Income");
    expect(screen.getByRole("button", { name: /^Into/ })).toHaveTextContent("Visa");
    await pickKind("Expense");
    expect(screen.getByRole("button", { name: /^From/ })).toHaveTextContent("Visa");
  });

  it("one that no picker knows of is left out", async () => {
    await screenWith(view({ usual_accounts: { ...usual_accounts, income: ["gone"] }, kind: "income" }));
    expect(screen.queryByRole("group", { name: "Usual accounts, Into" })).toBeNull();
  });
});
