import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { pickKind } from "../../test/kinds";
import { type Answers, calledPaths, renderInApp, SIGNED_IN } from "../../test/render";
import { EntryScreen } from "./EntryScreen";
import { envelopeIds, ids, view } from "./fixtures";
import type { EntryFormView } from "./queries";

const CONTACTS = [
  { id: ids.ada, name: "Ada" },
  { id: ids.bob, name: "Bob" },
];
const SAVED: Answers = { "/api/entries": [201, { transaction_id: "t1", recorded: "expense-shared" }] };

async function screenWith(form: EntryFormView = view({ contacts: CONTACTS }), answers: Answers = SAVED) {
  const rendered = renderInApp(<EntryScreen form={form} />, { ...SIGNED_IN, ...answers });
  await screen.findByLabelText("Amount");
  return rendered;
}

async function choose(side: string, label: string) {
  await userEvent.click(screen.getByRole("button", { name: new RegExp(`^${side}`) }));
  await userEvent.click(await screen.findByRole("button", { name: new RegExp(label) }));
}

async function chooseSeveral(part: string, ...labels: string[]) {
  await userEvent.click(screen.getByRole("button", { name: new RegExp(`^${part}`) }));
  await userEvent.click(await screen.findByRole("button", { name: "Select" }));
  for (const label of labels) await userEvent.click(screen.getByRole("button", { name: new RegExp(label) }));
  await userEvent.click(screen.getByRole("button", { name: "Done" }));
}

async function addContacts(...names: string[]) {
  await userEvent.click(screen.getByRole("button", { name: "+ Add contacts" }));
  const sheet = await screen.findByRole("dialog", { name: "Split with" });
  for (const name of names) await userEvent.click(within(sheet).getByRole("button", { name }));
  await userEvent.click(within(sheet).getByRole("button", { name: /^Done/ }));
}

async function bodySent(fetch: ReturnType<typeof renderInApp>["fetch"]) {
  const call = fetch.mock.calls.find(([request]) => new URL(request.url).pathname === "/api/entries");
  if (!call) throw new Error("nothing was sent");
  return (await call[0].clone().json()) as Record<string, unknown>;
}

const PREVIEW: Answers = {
  "/api/views/entry-share-preview": [
    200,
    {
      kind: "expense",
      income: null,
      expense: {
        shares: [
          { is_self: true, contact_id: null, name: "You", share_amount: "450.00" },
          { is_self: false, contact_id: ids.ada, name: "Ada", share_amount: "450.00" },
        ],
        user_share: "450.00",
        others_owe: "450.00",
        owed: [{ contact_id: ids.ada, name: "Ada", direction: "receivable", amount: "450.00" }],
      },
    },
  ],
};

async function openSplit() {
  await userEvent.click(screen.getByRole("button", { name: /^Split/ }));
  return within(await screen.findByRole("dialog", { name: /^Split/ }));
}

describe("Split: a bill you paid, shared with contacts", () => {
  it("the page keeps what it was paid from, and a part of its own says who shares it", async () => {
    const { fetch } = await screenWith(view({ contacts: CONTACTS }), { ...SAVED, ...PREVIEW });
    await userEvent.type(screen.getByLabelText("Amount"), "900");
    await choose("Account", "Bank");
    await choose("Category", "Food");
    const sheet = await openSplit();
    await userEvent.click(sheet.getByRole("button", { name: "Ada" }));
    expect(await sheet.findByText("Ada owes you", {}, { timeout: 2000 })).toBeInTheDocument();
    await userEvent.click(sheet.getByRole("button", { name: "Done" }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^Split with Ada owes ₹?450/ })).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /^Account/ })).toHaveTextContent("Bank");
    // Its category covers your own share, and says so.
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Category" }).parentElement).toHaveTextContent("450");
    });
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries");
    });
    expect(await bodySent(fetch)).toMatchObject({
      kind: "expense",
      total: "900.00",
      rows: [
        { choice: ids.bank, side: "credit", amount: "900.00" },
        { choice: ids.food, side: "debit", amount: "450.00" },
      ],
      share: { kind: "expense", method: "equal", self_value: null, contacts: [{ contact_id: ids.ada, value: null }] },
    });
  });

  it("one category stands for the whole of it until the server has worked out your share", async () => {
    const { fetch } = await screenWith(view({ contacts: CONTACTS }), {
      ...SAVED,
      "/api/views/entry-share-preview": "never",
    });
    await userEvent.type(screen.getByLabelText("Amount"), "900");
    await choose("Account", "Bank");
    await choose("Category", "Food");
    const sheet = await openSplit();
    await userEvent.click(sheet.getByRole("button", { name: "Ada" }));
    await userEvent.click(sheet.getByRole("button", { name: "Done" }));
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries");
    });
    expect((await bodySent(fetch)).rows).toContainEqual(
      expect.objectContaining({ choice: ids.food, side: "debit", amount: "900.00" }),
    );
  });

  it("an envelope pays for your own share, once the server has worked it out", async () => {
    const { fetch } = await screenWith(view({ contacts: CONTACTS }), { ...SAVED, ...PREVIEW });
    await userEvent.type(screen.getByLabelText("Amount"), "900");
    await choose("Account", "Bank");
    await choose("Envelope", "Eating");
    const sheet = await openSplit();
    await userEvent.click(sheet.getByRole("button", { name: "Ada" }));
    await userEvent.click(sheet.getByRole("button", { name: "Done" }));
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Working out your share");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^Envelope/ })).toHaveTextContent(/₹?550/);
    });
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries");
    });
    expect((await bodySent(fetch)).envelopes).toEqual([{ envelope_id: envelopeIds.eating, amount: "450.00" }]);
  });

  it("splitting last scales what was typed for the whole bill, and taking the contacts off brings it back", async () => {
    const { fetch } = await screenWith(view({ contacts: CONTACTS }), { ...SAVED, ...PREVIEW });
    await userEvent.type(screen.getByLabelText("Amount"), "900");
    await choose("Account", "Bank");
    await chooseSeveral("Category", "Food", "EMI");
    await userEvent.type(screen.getByLabelText("Amount for Food"), "600");
    const sheet = await openSplit();
    await userEvent.click(sheet.getByRole("button", { name: "Ada" }));
    await userEvent.click(sheet.getByRole("button", { name: "Done" }));
    expect(await screen.findByText(/^Scaled to your ₹?450 share/, {}, { timeout: 2000 })).toBeInTheDocument();
    expect(screen.getByLabelText("Amount for Food")).toHaveValue("300");
    expect(screen.getByLabelText("Amount for EMI")).toHaveValue("150");
    await userEvent.click((await openSplit()).getByRole("button", { name: "Ada" }));
    await userEvent.click(screen.getByRole("button", { name: "Don't split" }));
    expect(screen.getByLabelText("Amount for Food")).toHaveValue("600");
    expect(screen.queryByText(/^Scaled/)).not.toBeInTheDocument();
    // Shared again and one of them changed: from then on they are of the share.
    await userEvent.click((await openSplit()).getByRole("button", { name: "Ada" }));
    await userEvent.click(screen.getByRole("button", { name: "Done" }));
    await screen.findByText(/^Scaled/, {}, { timeout: 2000 });
    await userEvent.clear(screen.getByLabelText("Amount for Food"));
    await userEvent.type(screen.getByLabelText("Amount for Food"), "400");
    expect(screen.queryByText(/^Scaled/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries");
    });
    expect((await bodySent(fetch)).rows).toMatchObject([
      { choice: ids.bank, amount: "900.00" },
      { choice: ids.food, amount: "400.00" },
      { amount: "50.00" },
    ]);
  });

  it("an amount each: an unticked contact's is not sent", async () => {
    const { fetch } = await screenWith();
    await userEvent.type(screen.getByLabelText("Amount"), "900");
    await choose("Account", "Bank");
    const sheet = await openSplit();
    await userEvent.click(sheet.getByRole("button", { name: "Ada" }));
    await userEvent.click(sheet.getByRole("button", { name: "Bob" }));
    await userEvent.click(sheet.getByRole("radio", { name: "Amounts" }));
    await userEvent.type(sheet.getByLabelText("Your share value"), "600");
    await userEvent.type(sheet.getByLabelText("Ada's share value"), "300");
    await userEvent.type(sheet.getByLabelText("Bob's share value"), "100");
    await userEvent.click(sheet.getByRole("button", { name: "Bob" }));
    expect(sheet.queryByLabelText("Bob's share value")).not.toBeInTheDocument();
    await userEvent.click(sheet.getByRole("button", { name: "Done" }));
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries");
    });
    expect(await bodySent(fetch)).toMatchObject({
      share: { method: "exact", self_value: "600", contacts: [{ contact_id: ids.ada, value: "300" }] },
    });
  });

  it("closing the sheet changes nothing, and unticking everyone stops the split", async () => {
    await screenWith();
    let sheet = await openSplit();
    await userEvent.click(sheet.getByRole("button", { name: "Ada" }));
    fireEvent(screen.getByRole("dialog"), new Event("cancel", { cancelable: true }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "Split: just me" })).toBeInTheDocument();
    sheet = await openSplit();
    await userEvent.click(sheet.getByRole("button", { name: "Ada" }));
    await userEvent.click(sheet.getByRole("button", { name: "Done" }));
    sheet = await openSplit();
    await userEvent.click(sheet.getByRole("button", { name: "Ada" }));
    await userEvent.click(sheet.getByRole("button", { name: "Don't split" }));
    expect(screen.getByRole("button", { name: "Split: just me" })).toBeInTheDocument();
  });

  it("a split that does not add up says why, in the sheet", async () => {
    await screenWith(view({ contacts: CONTACTS }), {
      ...SAVED,
      "/api/views/entry-share-preview": [400, { detail: "the percentages add up to 90, not 100!" }],
    });
    await userEvent.type(screen.getByLabelText("Amount"), "900");
    const sheet = await openSplit();
    await userEvent.click(sheet.getByRole("button", { name: "Ada" }));
    expect(await sheet.findByText("the percentages add up to 90, not 100!", {}, { timeout: 2000 })).toBeInTheDocument();
  });

  it("the account it was paid from is still asked for", async () => {
    await screenWith();
    await userEvent.type(screen.getByLabelText("Amount"), "900");
    const sheet = await openSplit();
    await userEvent.click(sheet.getByRole("button", { name: "Ada" }));
    await userEvent.click(sheet.getByRole("button", { name: "Done" }));
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("every posting needs an account!");
  });

  it("a transfer has no split and Expense comes back with the contacts", async () => {
    await screenWith();
    const sheet = await openSplit();
    await userEvent.click(sheet.getByRole("button", { name: "Ada" }));
    await userEvent.click(sheet.getByRole("button", { name: "Done" }));
    await pickKind("Transfer");
    expect(screen.queryByRole("button", { name: /^Split/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^From/ })).toBeInTheDocument();
    await pickKind("Expense");
    const again = await openSplit();
    expect(again.getByRole("button", { name: "Ada" })).toHaveAttribute("aria-pressed", "true");
  });

  it("with no contacts it asks to add one", async () => {
    await screenWith(view());
    await openSplit();
    expect(screen.getByText("Add the contacts you share costs with first.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add a contact" })).toHaveAttribute("href", "/contacts/new");
  });

  it("an income's part that is theirs is sent", async () => {
    const { fetch } = await screenWith(view({ contacts: CONTACTS, kind: "income" }), {
      "/api/entries": [201, { transaction_id: "t1", recorded: "income-shared" }],
    });
    await userEvent.type(screen.getByLabelText("Amount"), "10000");
    await choose("Category", "Salary");
    await choose("Account", "Bank");
    await userEvent.click(screen.getByRole("button", { name: "Split: just me" }));
    expect(screen.getByRole("button", { name: /^Account/ })).toHaveTextContent("Bank");
    await addContacts("Ada");
    await userEvent.type(screen.getByLabelText("Ada's part"), "4000");
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries");
    });
    expect(await bodySent(fetch)).toMatchObject({
      kind: "income",
      share: {
        kind: "income",
        category_id: ids.salary,
        account_id: ids.bank,
        contacts: [{ contact_id: ids.ada, theirs: "4000", received: null }],
      },
    });
  });
});

describe("a bill shared by several", () => {
  const three = {
    ...PREVIEW,
    "/api/views/entry-share-preview": [
      200,
      {
        kind: "expense",
        income: null,
        expense: {
          shares: [
            { is_self: true, contact_id: null, name: "You", share_amount: "300.00" },
            { is_self: false, contact_id: ids.ada, name: "Ada", share_amount: "300.00" },
            { is_self: false, contact_id: ids.bob, name: "Bob", share_amount: "300.00" },
          ],
          user_share: "300.00",
          others_owe: "600.00",
          owed: [],
        },
      },
    ],
  } as Answers;

  it("names them all, says what each owes, and what shares come to", async () => {
    await screenWith(view({ contacts: CONTACTS }), { ...SAVED, ...three });
    await userEvent.type(screen.getByLabelText("Amount"), "900");
    const sheet = await openSplit();
    await userEvent.click(sheet.getByRole("button", { name: "Ada" }));
    await userEvent.click(sheet.getByRole("button", { name: "Bob" }));
    await userEvent.click(sheet.getByRole("radio", { name: "Shares" }));
    expect(await sheet.findByText("Ada and Bob owe you", {}, { timeout: 2000 })).toBeInTheDocument();
    expect(sheet.getAllByText(/^₹?300$/).length).toBeGreaterThan(1);
    await userEvent.click(sheet.getByRole("button", { name: "Done" }));
    expect(
      await screen.findByRole("button", { name: /^Split with Ada and Bob owe ₹?600$/ }, { timeout: 2000 }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Bob" })).toBeInTheDocument();
  });

  it("an amount is asked for before anything is sent", async () => {
    const { fetch } = await screenWith();
    const sheet = await openSplit();
    await userEvent.click(sheet.getByRole("button", { name: "Ada" }));
    await userEvent.click(sheet.getByRole("button", { name: "Done" }));
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter the amount.");
    expect(calledPaths(fetch)).not.toContain("/api/entries");
  });

  it("a split the server refused is said on the page, and stops a save that needs its figures", async () => {
    const { fetch } = await screenWith(view({ contacts: CONTACTS }), {
      ...SAVED,
      "/api/views/entry-share-preview": [400, { detail: "the percentages add up to 90, not 100!" }],
    });
    await userEvent.type(screen.getByLabelText("Amount"), "900");
    await choose("Account", "Bank");
    await choose("Envelope", "Eating");
    const sheet = await openSplit();
    await userEvent.click(sheet.getByRole("button", { name: "Ada" }));
    expect(await sheet.findByText("the percentages add up to 90, not 100!", {}, { timeout: 2000 })).toBeInTheDocument();
    await userEvent.click(sheet.getByRole("button", { name: "Done" }));
    expect(
      await screen.findByText("the percentages add up to 90, not 100!", {}, { timeout: 2000 }),
    ).toBeInTheDocument();
    // Once by the sheet, once by the page: asked again, the words would leave the page for a moment.
    expect(calledPaths(fetch).filter((path) => path === "/api/views/entry-share-preview")).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("the percentages add up to 90, not 100!");
  });
});

describe("an income that is partly theirs", () => {
  const income = () => view({ contacts: CONTACTS, kind: "income", mode: "split", total: "10000.00" });
  const worked: Answers = {
    "/api/views/entry-share-preview": [
      200,
      {
        kind: "income",
        expense: null,
        income: {
          your_income: "6000.00",
          theirs: [{ contact_id: ids.ada, name: "Ada", amount: "4000.00" }],
          received_by: [{ contact_id: ids.bob, name: "Bob", amount: "1000.00" }],
        },
      },
    ],
  };

  it("chooses its category and account here, finds contacts, and says what comes of it", async () => {
    const { fetch } = await screenWith(income(), {
      "/api/entries": [201, { transaction_id: "t1", recorded: "income-shared" }],
      ...worked,
    });
    await choose("Category", "Salary");
    await choose("Account", "Bank");
    await userEvent.click(screen.getByRole("button", { name: "+ Add contacts" }));
    const contacts = within(await screen.findByRole("dialog", { name: "Split with" }));
    await userEvent.type(contacts.getByLabelText("Search contacts"), "bo");
    expect(contacts.queryByRole("button", { name: "Ada" })).not.toBeInTheDocument();
    await userEvent.clear(contacts.getByLabelText("Search contacts"));
    await userEvent.click(contacts.getByRole("button", { name: "Ada" }));
    expect(contacts.getByRole("button", { name: "Done · 1 contact" })).toBeInTheDocument();
    await userEvent.click(contacts.getByRole("button", { name: "Bob" }));
    await userEvent.click(contacts.getByRole("button", { name: "Done · 2 contacts" }));
    await userEvent.type(screen.getByLabelText("Ada's part"), "4000");
    await userEvent.click(screen.getByText(/came to them|received/i, { selector: "summary *" }));
    await userEvent.type(screen.getByLabelText(/^Bob.*(received|got)/i), "1000");
    expect(await screen.findByText("Bob owes you", {}, { timeout: 2000 })).toBeInTheDocument();
    expect(screen.getByText("(you hold it for them)")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove Ada" }));
    expect(screen.queryByLabelText("Ada's part")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/entries");
    });
    expect(await bodySent(fetch)).toMatchObject({
      share: {
        category_id: ids.salary,
        account_id: ids.bank,
        contacts: [{ contact_id: ids.bob, theirs: null, received: "1000" }],
      },
    });
  });

  it("goes back to being all yours", async () => {
    await screenWith(income(), worked);
    await userEvent.click(screen.getByRole("button", { name: "Don't split" }));
    expect(screen.getByRole("button", { name: "Split: just me" })).toBeInTheDocument();
  });

  it("with no contacts it asks to add one", async () => {
    await screenWith(view({ kind: "income", mode: "split" }));
    expect(screen.getByText("Add the contacts you share money with first.")).toBeInTheDocument();
  });
});
