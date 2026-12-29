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

/** An envelope's month, this one unless told otherwise. */
const month = (over: object = {}) => ({
  month: "2026-11",
  current: true,
  opening: "0.00",
  closing: "0.00",
  filled: "0.00",
  spent: "0.00",
  moved_out: "0.00",
  ...over,
});

describe("the Envelopes page", () => {
  const NONE = { ...VIEW, unallocated: "0.00", short: [], rows: [], short_total: "0.00", show_intro: true };

  it("asks for the first account, and opens the form itself", async () => {
    renderApp("/envelopes", { ...SIGNED_IN, "/api/views/envelopes": [200, { ...NONE, has_budget_accounts: false }] });
    expect(await screen.findByRole("heading", { name: "Add your first account" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add account" })).toHaveAttribute("href", "/accounts/new");
    expect(screen.queryByText("Make your first envelope")).not.toBeInTheDocument();
  });

  it("then for the first envelope: an idea fills in only the name", async () => {
    const { fetch } = renderApp("/envelopes", { ...SIGNED_IN, "/api/views/envelopes": [200, NONE] });
    expect(await screen.findByRole("heading", { name: "Make your first envelope" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "New envelope" })).toHaveAttribute("href", "/envelopes/new");
    await userEvent.click(screen.getByRole("link", { name: "Eating out" }));
    expect(await screen.findByLabelText("Name")).toHaveValue("Eating out");
    expect(fetch.mock.calls.some(([r]) => r.method === "POST")).toBe(false);
  });

  it("holds what needs you in one card, then the envelopes by name and balance", async () => {
    const view = { ...VIEW, to_sort: 4, to_file_total: "2340.00" };
    renderApp("/envelopes", { ...SIGNED_IN, ...INR, "/api/views/envelopes": [200, view] });
    const card = await screen.findByTestId("needs-you");
    expect(within(card).getByText("₹1,06,007.81")).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Fill envelopes" })).toBeInTheDocument();
    expect(within(card).getByText("−₹2,403")).toBeInTheDocument();
    const sort = within(card).getByRole("link", { name: /4 entries to sort/ });
    expect(sort).toHaveAttribute("href", "/envelopes/to-sort");
    expect(sort).toHaveTextContent("₹2,340");
    const food = screen.getByRole("link", { name: /Food/ });
    expect(food).toHaveAttribute("href", `/envelopes/${FOOD}`);
    expect(food).toHaveTextContent("Food₹2,758.40");
    expect(card).not.toContainElement(food);
  });

  it("starts with the envelopes when nothing needs you", async () => {
    const view = { ...VIEW, unallocated: "0.00", short: [], short_total: "0.00" };
    renderApp("/envelopes", { ...SIGNED_IN, ...INR, "/api/views/envelopes": [200, view] });
    expect(await screen.findByRole("link", { name: /Food/ })).toBeInTheDocument();
    expect(screen.queryByTestId("needs-you")).not.toBeInTheDocument();
    expect(screen.queryByText("Unallocated")).not.toBeInTheDocument();
  });

  it("takes money back from the fullest envelope when more is in envelopes than there is", async () => {
    const view = { ...VIEW, unallocated: "-2000.00", short: [], short_total: "0.00" };
    const { fetch } = renderApp("/envelopes", {
      ...SIGNED_IN,
      ...INR,
      "/api/views/envelopes": [200, view],
      "/api/envelopes/moves": [
        201,
        { id: "m", date: "2026-11-02", from_envelope_id: FOOD, to_envelope_id: null, amount: "2000.00" },
      ],
    });
    expect(await screen.findByText("−₹2,000")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Fill envelopes" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Take back" }));
    const dialog = await screen.findByRole("dialog", { name: "Take back" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Move money" }));
    expect(await sent(fetch, "/api/envelopes/moves")).toEqual({
      from_envelope_id: FOOD,
      to_envelope_id: null,
      amount: "2000.00",
      allow_short: false,
    });
  });

  it("covers from the fullest envelope when nothing is unallocated", async () => {
    const view = { ...VIEW, unallocated: "0.00" };
    renderApp("/envelopes", { ...SIGNED_IN, ...INR, "/api/views/envelopes": [200, view] });
    await userEvent.click(await screen.findByRole("button", { name: "Cover Toys" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("button", { name: "From: Food" })).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "To: Toys" })).toBeInTheDocument();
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
    expect(within(link).getByText("₹1,200")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Fill envelopes" }));
    const sheet = await screen.findByRole("dialog");
    expect(within(sheet).getByLabelText("Fill Food")).toBeInTheDocument();
    expect(within(sheet).queryByLabelText("Fill Credit Dues")).not.toBeInTheDocument();
  });

  it("is not there while nothing is owed or kept", async () => {
    const none = { ...credit, balance: "0.00", owed: "0.00" };
    renderApp("/envelopes", { ...SIGNED_IN, ...INR, "/api/views/envelopes": [200, { ...VIEW, credit: none }] });
    expect(await screen.findByRole("link", { name: /Food/ })).toBeInTheDocument();
    expect(screen.queryByText("Credit Dues")).not.toBeInTheDocument();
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
    const link = await screen.findByRole("link", { name: /Credit Dues/ });
    expect(screen.getByTestId("needs-you")).toContainElement(link);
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
          month: month({ closing: "1200.00", filled: "2000.00", spent: "800.00" }),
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
    const card = await screen.findByRole("region", { name: "Balance" });
    expect(card).toHaveTextContent("Kept₹2,000Repaid₹800");
    expect(card).not.toHaveTextContent("Moved out");
    expect(screen.getByTestId("summary")).toHaveTextContent("2 entries");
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
      month: month(),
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
          month: month({ closing: "2758.40", filled: "5000.00", spent: "1741.60", moved_out: "500.00" }),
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
    expect(screen.getByRole("region", { name: "Balance" })).toHaveTextContent(
      "Today · started at ₹0Filled₹5,000Spent₹1,741.60Moved out₹500",
    );
    expect(screen.getByText("Swiggy")).toBeInTheDocument();
    expect(screen.getByText("₹2,758.40 left")).toBeInTheDocument();
    expect(screen.getByText("Filled from Unallocated")).toBeInTheDocument();
  });

  it("goes back to a past month: where it ended and only its lines, with nothing to fill or move", async () => {
    const months = [
      { month: "2026-10", amount: "0.00" },
      { month: "2026-11", amount: "0.00" },
    ];
    const fill = { date: "2026-10-03", kind: "fill", amount: "500.00", balance: "-20.00", move_id: "m1" };
    const { router } = renderApp(`/envelopes/${FOOD}`, {
      ...SIGNED_IN,
      ...INR,
      [`/api/views/envelope/${FOOD}`]: (url: URL) => [
        200,
        url.searchParams.get("month") === "2026-10"
          ? {
              envelope: row({}),
              month: month({
                month: "2026-10",
                current: false,
                opening: "-520.00",
                closing: "-20.00",
                filled: "500.00",
              }),
              closed: false,
              others: [],
              lines: [fill],
              months,
            }
          : {
              envelope: row({}),
              month: month({ opening: "-20.00" }),
              nearest: "2026-10-03",
              months,
              closed: false,
              others: [],
              lines: [],
            },
      ],
    });
    expect(await screen.findByRole("heading", { name: "Nothing in November" })).toBeInTheDocument();
    expect(screen.getByText("The last entry was on 3 October.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to October" })).toHaveAttribute(
      "href",
      `/envelopes/${FOOD}?month=2026-10`,
    );
    expect(screen.getByRole("button", { name: "Fill" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^October 2026, / }));
    expect(await screen.findByText("Filled from Unallocated")).toBeInTheDocument();
    expect(router.state.location.search).toBe("?month=2026-10");
    expect(screen.getByTestId("envelope-figure")).toHaveTextContent("₹−20");
    expect(screen.getByRole("region", { name: "Balance" })).toHaveTextContent("At the month's end · started at −₹520");
    expect(screen.queryByRole("button", { name: "Fill" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Move" })).not.toBeInTheDocument();
  });

  it("an envelope never filled offers to fill it, with no card and no month", async () => {
    renderApp(`/envelopes/${FOOD}`, {
      ...SIGNED_IN,
      ...INR,
      [`/api/views/envelope/${FOOD}`]: [
        200,
        { envelope: row({ balance: "0.00" }), month: month({}), closed: false, others: [], lines: [] },
      ],
    });
    expect(await screen.findByRole("heading", { name: "This envelope is empty" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Balance" })).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Months" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Fill envelope" }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });
});
