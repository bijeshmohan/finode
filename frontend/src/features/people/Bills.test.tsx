import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { type Answers, renderApp, SIGNED_IN } from "../../test/render";
import { entry, ids, people, person } from "./fixtures";
import type { ProposalFormView, ProposalRead } from "./queries";

const INR: Answers = { "/api/profile/": [200, { default_currency: "INR" }] };
const BILL = "00000000-0000-4000-8000-00000000b111";
const FOOD = "00000000-0000-4000-8000-00000000f00d";
const SBI = "00000000-0000-4000-8000-00000000a5b1";

afterEach(() => {
  vi.restoreAllMocks();
});

function sent(fetch: ReturnType<typeof renderApp>["fetch"], path: string) {
  return fetch.mock.calls.find(([r]) => r.method !== "GET" && new URL(r.url).pathname === path)?.[0];
}

function bill(over: Partial<ProposalRead> = {}): ProposalRead {
  return {
    id: BILL,
    from_name: "Ann",
    contact_id: ids.alice,
    contact_name: "Alice",
    description: "Dinner",
    date: "2026-11-12",
    total_amount: "1200.00",
    share: "600.00",
    paid: "0.00",
    owed: "600.00",
    ...over,
  };
}

function form(over: Partial<ProposalRead> = {}): ProposalFormView {
  return {
    proposal: bill(over),
    categories: [{ title: "Expenses", options: [{ id: FOOD, label: "Food", budget: false, balance: null }] }],
    accounts: [{ title: "Cash", options: [{ id: SBI, label: "SBI", budget: true, balance: "3000.00" }] }],
  };
}

function openForm(view: ProposalFormView, more: Answers = {}) {
  return renderApp(`/people/bills/${BILL}`, {
    ...SIGNED_IN,
    ...INR,
    "/api/views/proposal-form": [200, view],
    [`/api/views/people/${ids.alice}`]: "never",
    ...more,
  });
}

describe("a bill shared with you", () => {
  it("is accepted under your own category", async () => {
    const { fetch } = openForm(form(), { "/api/proposals/accept": [200, { transaction_id: BILL }] });
    expect(await screen.findByRole("heading", { level: 1, name: "Dinner" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 }).nextElementSibling).toHaveTextContent(
      "Ann shared a bill of 1,200.00 with you. Your share is 600.00. You'll owe Alice 600.00.",
    );
    expect(screen.queryByRole("button", { name: /Paid from/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Accept" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("choose a category!");
    await userEvent.click(screen.getByRole("button", { name: "Category: Choose…" }));
    await userEvent.click(await screen.findByRole("button", { name: /Food/ }));
    await userEvent.click(screen.getByRole("button", { name: "Accept" }));
    await waitFor(() => {
      expect(sent(fetch, "/api/proposals/accept")).toBeDefined();
    });
    expect(await sent(fetch, "/api/proposals/accept")?.clone().json()).toEqual({
      proposal_id: BILL,
      category_id: FOOD,
      account_id: null,
    });
  });

  it("asks which account you paid your part from", async () => {
    const { fetch } = openForm(form({ paid: "800.00", owed: "-200.00" }), {
      "/api/proposals/accept": [200, { transaction_id: BILL }],
    });
    await screen.findByRole("heading", { level: 1, name: "Dinner" });
    expect(screen.getByRole("heading", { level: 1 }).nextElementSibling).toHaveTextContent(
      "Your share is 600.00 and you paid 800.00 of it. Alice will owe you 200.00.",
    );
    await userEvent.click(screen.getByRole("button", { name: "Category: Choose…" }));
    await userEvent.click(await screen.findByRole("button", { name: /Food/ }));
    await userEvent.click(screen.getByRole("button", { name: "Accept" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("choose the account you paid from!");
    await userEvent.click(screen.getByRole("button", { name: "Paid from: Choose…" }));
    await userEvent.click(await screen.findByRole("button", { name: /SBI/ }));
    await userEvent.click(screen.getByRole("button", { name: "Accept" }));
    await waitFor(() => {
      expect(sent(fetch, "/api/proposals/accept")).toBeDefined();
    });
    expect(await sent(fetch, "/api/proposals/accept")?.clone().json()).toMatchObject({ account_id: SBI });
  });

  it("is declined quietly", async () => {
    const { fetch } = openForm(form(), { "/api/proposals/decline": [204, null] });
    await userEvent.click(await screen.findByRole("button", { name: "No, thanks" }));
    await waitFor(() => {
      expect(sent(fetch, "/api/proposals/decline")).toBeDefined();
    });
    expect(await sent(fetch, "/api/proposals/decline")?.clone().json()).toEqual({ proposal_id: BILL });
  });

  it("one no longer waiting says so", async () => {
    renderApp(`/people/bills/${BILL}`, {
      ...SIGNED_IN,
      ...INR,
      "/api/views/proposal-form": [404, { detail: "this shared bill is not waiting for you any more!" }],
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("not waiting for you any more");
  });
});

describe("where waiting bills show", () => {
  it("People says how many, and the list opens each", async () => {
    renderApp("/people", { ...SIGNED_IN, ...INR, "/api/views/people": [200, people({ waiting: 2 })] });
    expect(await screen.findByRole("link", { name: /2 shared bills are waiting for you/ })).toHaveAttribute(
      "href",
      "/people/bills",
    );
  });

  it("the sender's page lists theirs", async () => {
    renderApp(`/people/${ids.alice}`, {
      ...SIGNED_IN,
      ...INR,
      [`/api/views/people/${ids.alice}`]: [200, person({ waiting: [bill()] })],
    });
    expect(await screen.findByRole("heading", { name: "Shared with you" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Dinner/ })).toHaveAttribute("href", `/people/bills/${BILL}`);
  });

  it("the list page shows each waiting bill", async () => {
    renderApp("/people/bills", { ...SIGNED_IN, ...INR, "/api/proposals": [200, [bill()]] });
    expect(await screen.findByRole("link", { name: /Dinner/ })).toHaveTextContent("From Ann");
  });
});

describe("sending a bill", () => {
  it("the bill's sheet sends it to a linked person", async () => {
    const tx = "00000000-0000-4000-8000-00000000e111";
    const { fetch } = renderApp(`/people/${ids.alice}`, {
      ...SIGNED_IN,
      ...INR,
      [`/api/views/people/${ids.alice}`]: [
        200,
        person({
          activity: [
            {
              transaction_id: tx,
              title: "Dinner",
              date: "2026-11-12",
              sub: null,
              amount: "600.00",
              income: false,
              outside: false,
            },
          ],
        }),
      ],
      [`/api/views/people/${ids.alice}/entries/${tx}`]: [
        200,
        entry({ transaction_id: tx, title: "Dinner", send: "can_send" }),
      ],
      [`/api/contacts/${ids.alice}/proposals`]: [201, { id: BILL, state: "sent" }],
    });
    await userEvent.click(await screen.findByRole("button", { name: /Dinner/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Send to Alice" }));
    await waitFor(() => {
      expect(sent(fetch, `/api/contacts/${ids.alice}/proposals`)).toBeDefined();
    });
    expect(await sent(fetch, `/api/contacts/${ids.alice}/proposals`)?.clone().json()).toEqual({ transaction_id: tx });
  });
});
