import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { type Answers, renderApp, SIGNED_IN, figureText } from "../../test/render";

const INR: Answers = { "/api/profile/": [200, { default_currency: "INR" }] };
const FOOD = "11111111-1111-4111-8111-111111111111";
const TOYS = "22222222-2222-4222-8222-222222222222";

const row = (over: Record<string, unknown>) => ({
  envelope_id: FOOD,
  name: "Food",
  balance: "2758.40",
  short: false,
  to_cover: "0.00",
  last_kind: "spend",
  last_amount: "412.00",
  last_date: "2026-11-02",
  percent: 55,
  ...over,
});

const VIEW = {
  unallocated: "106007.81",
  cash: "134912.33",
  in_envelopes: "28904.52",
  short_total: "2403.00",
  show_intro: false,
  has_budget_accounts: true,
  short: [
    row({ envelope_id: TOYS, name: "Toys", balance: "-2403.00", short: true, to_cover: "2403.00", percent: null }),
  ],
  rows: [row({})],
  to_categorise: { count: 0, spent: "0.00", earned: "0.00" },
  to_file: 0,
  to_file_total: "0.00",
  to_sort: 0,
};

async function sent(fetch: ReturnType<typeof renderApp>["fetch"], path: string) {
  await waitFor(() => {
    expect(fetch.mock.calls.some(([r]) => new URL(r.url).pathname === path && r.method === "POST")).toBe(true);
  });
  const call = fetch.mock.calls.find(([r]) => new URL(r.url).pathname === path && r.method === "POST");
  if (!call) throw new Error("nothing sent");
  return (await call[0].clone().json()) as Record<string, unknown>;
}

describe("the Envelopes page", () => {
  it("shows Unallocated, the short envelopes and the rest", async () => {
    renderApp("/envelopes", { ...SIGNED_IN, ...INR, "/api/views/envelopes": [200, VIEW] });
    expect(await screen.findByText(figureText("₹1,06,007.81"))).toBeInTheDocument();
    expect(screen.getByText("Short · ₹2,403 to cover")).toBeInTheDocument();
    expect(screen.getByText("−₹2,403")).toBeInTheDocument();
    expect(screen.getByText("Spent ₹412 · 2 Nov")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Food/ })).toHaveAttribute("href", `/envelopes/${FOOD}`);
  });

  it("covers a short envelope from Unallocated", async () => {
    const { fetch } = renderApp("/envelopes", {
      ...SIGNED_IN,
      ...INR,
      "/api/views/envelopes": [200, VIEW],
      "/api/envelopes/moves": [
        201,
        { id: "m", date: "2026-11-02", from_envelope_id: null, to_envelope_id: TOYS, amount: "2403.00" },
      ],
    });
    await userEvent.click(await screen.findByRole("button", { name: "Cover Toys" }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Move money" }));
    expect(await sent(fetch, "/api/envelopes/moves")).toEqual({
      from_envelope_id: null,
      to_envelope_id: TOYS,
      amount: "2403.00",
      allow_short: false,
    });
  });
});

describe("Credit Dues", () => {
  const CREDIT = "33333333-3333-4333-8333-333333333333";
  const credit = row({
    envelope_id: CREDIT,
    name: "Credit Dues",
    balance: "1200.00",
    owed: "1200.00",
    last_kind: null,
    last_amount: null,
    last_date: null,
    percent: null,
  });

  it("is on the Envelopes page, apart from the envelopes that can be filled", async () => {
    renderApp("/envelopes", { ...SIGNED_IN, ...INR, "/api/views/envelopes": [200, { ...VIEW, credit }] });
    const link = await screen.findByRole("link", { name: /Credit Dues/ });
    expect(link).toHaveAttribute("href", `/envelopes/${CREDIT}`);
    expect(within(link).getByText("Kept for what you owe on credit")).toBeInTheDocument();
    expect(within(link).getByText("₹1,200")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Fill envelopes" }));
    const sheet = await screen.findByRole("dialog");
    expect(within(sheet).getByLabelText("Fill Food")).toBeInTheDocument();
    expect(within(sheet).queryByLabelText("Fill Credit Dues")).not.toBeInTheDocument();
  });

  it("is short and covered like any envelope once money was moved out of it", async () => {
    const short = { ...credit, balance: "200.00", owed: "300.00", short: true, to_cover: "100.00" };
    const { fetch } = renderApp("/envelopes", {
      ...SIGNED_IN,
      ...INR,
      "/api/views/envelopes": [200, { ...VIEW, short_total: "2503.00", credit: short }],
      "/api/envelopes/moves": [
        201,
        { id: "m", date: "2026-11-02", from_envelope_id: null, to_envelope_id: CREDIT, amount: "100.00" },
      ],
    });
    expect(await screen.findByText("Short · ₹2,503 to cover")).toBeInTheDocument();
    const link = screen.getByRole("link", { name: /Credit Dues/ });
    expect(within(link).getByText("Holds ₹200 of ₹300 owed")).toBeInTheDocument();
    expect(within(link).getByText("−₹100")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Credit Dues/ })).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "Cover Credit Dues" }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Move money" }));
    expect(await sent(fetch, "/api/envelopes/moves")).toEqual({
      from_envelope_id: null,
      to_envelope_id: CREDIT,
      amount: "100.00",
      allow_short: false,
    });
  });

  it("opens to its register, with Fill and Move but nothing to change", async () => {
    renderApp(`/envelopes/${CREDIT}`, {
      ...SIGNED_IN,
      ...INR,
      [`/api/views/envelope/${CREDIT}`]: [
        200,
        {
          envelope: credit,
          filled_this_month: "2000.00",
          spent_this_month: "800.00",
          moved_out_this_month: "0.00",
          closed: false,
          system: true,
          others: [],
          lines: [
            { date: "2026-11-02", kind: "repaid", amount: "-800.00", balance: "1200.00", transaction_id: "t2" },
            {
              date: "2026-11-01",
              kind: "reserved",
              amount: "2000.00",
              balance: "2000.00",
              payee: "Swiggy",
              transaction_id: "t1",
            },
          ],
        },
      ],
    });
    expect(await screen.findByText("Kept ₹2,000 this month · repaid ₹800")).toBeInTheDocument();
    expect(screen.getByText("Repaid")).toBeInTheDocument();
    expect(screen.getByText("Swiggy")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Fill" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Move" })).toBeInTheDocument();
    expect(screen.queryByLabelText("More actions")).not.toBeInTheDocument();
  });
});

describe("merging an envelope into another", () => {
  it("shows what the one that stays will hold, then merges and opens it", async () => {
    const result = {
      dry_run: true,
      merged: false,
      source: "Food",
      into: "Toys",
      balance_moved: "2758.40",
      into_balance: "-2403.00",
      balance_after: "355.40",
      entries_moved: 1,
      fills_moved: 2,
      moves_dropped: 0,
    };
    const page = (envelope: object, others: object[]) => ({
      envelope,
      filled_this_month: "0.00",
      spent_this_month: "0.00",
      moved_out_this_month: "0.00",
      closed: false,
      others,
      lines: [],
    });
    const toys = row({ envelope_id: TOYS, name: "Toys", balance: "-2403.00", short: true });
    const { fetch } = renderApp(`/envelopes/${FOOD}`, {
      ...SIGNED_IN,
      ...INR,
      [`/api/views/envelope/${FOOD}`]: [200, page(row({}), [toys])],
      [`/api/views/envelope/${TOYS}`]: [200, page(toys, [])],
      [`/api/envelopes/${FOOD}/merge`]: [200, result],
    });
    const calls = () =>
      fetch.mock.calls.map(([r]) => new URL(r.url)).filter((url) => url.pathname === `/api/envelopes/${FOOD}/merge`);
    await userEvent.click(await screen.findByLabelText("More actions"));
    await userEvent.click(screen.getByRole("button", { name: "Merge into…" }));
    const dialog = await screen.findByRole("dialog", { name: "Merge Food" });
    expect(within(dialog).getByRole("button", { name: "Merge" })).toBeDisabled();
    await userEvent.click(within(dialog).getByRole("button", { name: "Into: Choose an envelope" }));
    const picker = await screen.findByRole("dialog", { name: "Merge into" });
    await userEvent.click(within(picker).getByRole("button", { name: /Toys/ }));
    expect(await screen.findByText("₹355.40")).toBeInTheDocument();
    expect(
      screen.getByText(/Toys takes over 1 entry and 2 fills and moves from Food, and Food is deleted/),
    ).toBeVisible();
    expect(calls().map((url) => url.search)).toEqual(["?dry_run=true"]);
    await userEvent.click(within(dialog).getByRole("button", { name: "Merge into Toys" }));
    expect(await screen.findByText("Food merged into Toys")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Toys" })).toBeInTheDocument();
    expect(calls().map((url) => url.search)).toEqual(["?dry_run=true", ""]);
  });
});

describe("one envelope's page", () => {
  it("shows its balance and register with what was left after each line", async () => {
    renderApp(`/envelopes/${FOOD}`, {
      ...SIGNED_IN,
      ...INR,
      [`/api/views/envelope/${FOOD}`]: [
        200,
        {
          envelope: row({}),
          filled_this_month: "5000.00",
          spent_this_month: "1741.60",
          moved_out_this_month: "500.00",
          closed: false,
          others: [],
          lines: [
            {
              date: "2026-11-02",
              kind: "spend",
              amount: "-412.00",
              balance: "2758.40",
              payee: "Swiggy",
              transaction_id: "t1",
            },
            { date: "2026-11-01", kind: "fill", amount: "5000.00", balance: "5000.00", move_id: "m1" },
          ],
        },
      ],
    });
    expect(await screen.findByText(figureText("₹2,758.40"))).toBeInTheDocument();
    expect(screen.getByText("Filled ₹5,000 this month · spent ₹1,741.60 · moved out ₹500")).toBeInTheDocument();
    expect(screen.getByText("Swiggy")).toBeInTheDocument();
    expect(screen.getByText("₹2,758.40 left")).toBeInTheDocument();
    expect(screen.getByText("Filled from Unallocated")).toBeInTheDocument();
  });
});
