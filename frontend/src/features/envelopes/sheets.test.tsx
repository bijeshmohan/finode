import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { type Answers, renderApp, SIGNED_IN } from "../../test/render";
import { pressEscape } from "../../test/escape";
import { requests, sentTo } from "../../test/sent";
import { envelopes, ids, row, toys } from "./fixtures";
import type { EnvelopesView } from "../../api/envelopes";

const INR: Answers = { "/api/profile/": [200, { default_currency: "INR" }] };
const FILL = "/api/envelopes/fill";
const MOVES = "/api/envelopes/moves";
const PAGE = `/api/views/envelope/${ids.food}`;

const open = (view: EnvelopesView, more: Answers = {}) =>
  renderApp("/envelopes", { ...SIGNED_IN, ...INR, "/api/views/envelopes": [200, view], ...more });

async function dialog() {
  return within(await screen.findByRole("dialog"));
}

describe("filling envelopes", () => {
  const filled = row({ last_kind: "fill", last_amount: "3000.00" });
  const minus = row({ envelope_id: ids.toys, name: "Toys", balance: "-20.00" });

  async function openFill(more: Answers = {}) {
    const app = open(envelopes({ rows: [filled, minus] }), more);
    await userEvent.click(await screen.findByRole("button", { name: "Fill envelopes" }));
    return { ...app, sheet: await dialog() };
  }

  it("sends an amount for each envelope typed in, and none for the rest", async () => {
    const { fetch, sheet } = await openFill({ [FILL]: [201, []] });
    expect(sheet.getByText("In it: −₹20")).toBeInTheDocument();
    await userEvent.type(sheet.getByLabelText("Fill Food"), "1500");
    await userEvent.type(sheet.getByLabelText("Fill Toys"), "0");
    await userEvent.click(sheet.getByRole("button", { name: "Fill envelopes" }));
    expect(await sentTo(fetch, "POST", FILL)).toEqual({ fills: { [ids.food]: "1500.00" } });
    expect(await screen.findByText("Envelopes filled")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("types in the last fill, for one or for all", async () => {
    const { sheet } = await openFill();
    await userEvent.click(await sheet.findByRole("button", { name: "Same as last fill · ₹3,000" }));
    expect(sheet.getByLabelText("Fill Food")).toHaveValue("3000.00");
    await userEvent.clear(sheet.getByLabelText("Fill Food"));
    await userEvent.click(sheet.getByRole("button", { name: "Same as last fill for all" }));
    expect(sheet.getByLabelText("Fill Food")).toHaveValue("3000.00");
    expect(sheet.getByLabelText("Fill Toys")).toHaveValue("");
  });

  it("a refusal is said, and the sheet closes when told to", async () => {
    const { sheet } = await openFill({ [FILL]: [422, { detail: "fill at least one envelope!" }] });
    await userEvent.click(sheet.getByRole("button", { name: "Fill envelopes" }));
    expect(await sheet.findByRole("alert")).toHaveTextContent("fill at least one envelope!");
    await pressEscape();
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });
});

describe("moving money", () => {
  const short = row({ short: true, balance: "-200.00", to_cover: "200.00" });
  const view = envelopes({ short: [short], rows: [toys], short_total: "200.00" });

  async function openMove(more: Answers = {}) {
    const app = open(view, more);
    await userEvent.click(await screen.findByRole("button", { name: "Cover Food" }));
    return { ...app, sheet: await dialog() };
  }

  async function choose(field: RegExp, name: RegExp) {
    await userEvent.click(screen.getByRole("button", { name: field }));
    const pickers = await screen.findAllByRole("dialog");
    const top = pickers.at(-1);
    if (!top) throw new Error("no picker");
    await userEvent.click(within(top).getByRole("button", { name }));
  }

  it("changes where it comes from and where it goes, back to Unallocated too", async () => {
    const { fetch } = await openMove({ [MOVES]: [201, {}] });
    await choose(/^From: Unallocated/, /^Toys/);
    await choose(/^To: Food/, /^Unallocated/);
    await userEvent.click(screen.getByRole("button", { name: "Move money" }));
    expect(await sentTo(fetch, "POST", MOVES)).toEqual({
      from_envelope_id: ids.toys,
      to_envelope_id: null,
      amount: "200.00",
      allow_short: false,
    });
    expect(await screen.findByText("Money moved")).toBeInTheDocument();
  });

  it("wants two different envelopes", async () => {
    const { fetch } = await openMove();
    await choose(/^To: Food/, /^Unallocated/);
    await userEvent.click(screen.getByRole("button", { name: "Move money" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose two different envelopes.");
    expect(requests(fetch, "POST", MOVES)).toHaveLength(0);
  });

  it("asks before one is left short, then moves it anyway", async () => {
    const { fetch } = await openMove({
      [MOVES]: async (_, request) =>
        ((await request.clone().json()) as { allow_short: boolean }).allow_short
          ? [201, {}]
          : [422, { detail: "that would leave it short!" }],
    });
    await choose(/^From: Unallocated/, /^Toys/);
    await userEvent.click(screen.getByRole("button", { name: "Move money" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "That is more than Toys holds: it will be short. Move it anyway?",
    );
    await userEvent.click(screen.getByRole("button", { name: "Move anyway" }));
    expect(await screen.findByText("Money moved")).toBeInTheDocument();
    expect(await sentTo(fetch, "POST", MOVES)).toMatchObject({ allow_short: true });
  });

  it("says any other refusal, with an empty amount sent as none", async () => {
    const { fetch, sheet } = await openMove({ [MOVES]: [422, { detail: "enter the amount!" }] });
    await userEvent.clear(sheet.getByLabelText("Amount"));
    await userEvent.click(sheet.getByRole("button", { name: "Move money" }));
    expect(await sentTo(fetch, "POST", MOVES)).toMatchObject({ amount: "0" });
    expect(await screen.findByRole("alert")).toHaveTextContent("enter the amount!");
  });

  it("closing the picker keeps the choice, and closing the sheet moves nothing", async () => {
    const { fetch } = await openMove();
    await userEvent.click(screen.getByRole("button", { name: /^From: Unallocated/ }));
    expect(await screen.findAllByRole("dialog")).toHaveLength(2);
    await pressEscape();
    await waitFor(() => {
      expect(screen.getAllByRole("dialog")).toHaveLength(1);
    });
    expect(screen.getByRole("button", { name: /^From: Unallocated/ })).toBeInTheDocument();
    await pressEscape();
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(requests(fetch, "POST", MOVES)).toHaveLength(0);
  });
});

describe("what needs you", () => {
  it("counts one entry as one, and an empty Unallocated covers from nowhere when nothing holds money", async () => {
    const short = row({ short: true, balance: "-200.00", to_cover: "200.00" });
    open(envelopes({ unallocated: "0.00", short: [short], rows: [], to_sort: 1 }));
    expect(await screen.findByText("1 entry to sort")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Cover Food" }));
    expect(await screen.findByRole("button", { name: "From: Unallocated" })).toBeInTheDocument();
  });

  it("the first envelopes come with a word on what they are for", async () => {
    open(envelopes({ show_intro: true }));
    expect(await screen.findByText(/Put money in an envelope for each thing you spend on/)).toBeInTheDocument();
  });
});

describe("an envelope's register", () => {
  const month = {
    month: "2026-11",
    current: true,
    opening: "0.00",
    closing: "100.00",
    filled: "0.00",
    spent: "0.00",
    moved_out: "0.00",
  };
  const page = (over: object = {}) => ({ envelope: row(), month, closed: false, others: [toys], lines: [], ...over });
  const line = (kind: string, over: object = {}) => ({
    date: "2026-11-02",
    kind,
    amount: "10.00",
    balance: "100.00",
    ...over,
  });
  const openPage = (view: object, more: Answers = {}, search = "") =>
    renderApp(`/envelopes/${ids.food}${search}`, { ...SIGNED_IN, ...INR, [PAGE]: [200, view], ...more });

  it("names each line by what moved it, one heading a day", async () => {
    openPage(
      page({
        lines: [
          line("take_back"),
          line("move_in", { other_name: "Rent" }),
          line("move_out", { other_name: "Toys" }),
          line("move_out"),
          line("refund"),
          line("refund", { note: "Broken jar" }),
          line("reserved"),
          line("reserved", { note: "On Visa" }),
          line("repaid"),
          line("repaid", { note: "Visa bill" }),
          line("spend"),
          line("spend", { note: "Bread" }),
        ],
      }),
    );
    for (const words of [
      "Back to Unallocated",
      "Moved from Rent",
      "Moved to Toys",
      "Moved to Unallocated",
      "Refund",
      "Broken jar",
      "Spent on credit",
      "On Visa",
      "Repaid",
      "Visa bill",
      "Spent",
      "Bread",
    ])
      expect(await screen.findByText(words, { selector: "span" }), words).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 2 })).toHaveLength(1);
  });

  it("a line of an entry opens the entry over the page", async () => {
    const entry = "00000000-0000-4000-8000-0000000000aa";
    const { router } = openPage(page({ lines: [line("spend", { payee: "Swiggy", transaction_id: entry })] }), {
      [`/api/views/transactions/${entry}`]: "never",
    });
    await userEvent.click(await screen.findByRole("button", { name: /Swiggy/ }));
    expect(router.state.location.search).toContain(entry);
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });

  it("fills this envelope, and moves out of it to the first of the others", async () => {
    openPage(page({ lines: [line("spend")] }));
    await userEvent.click(await screen.findByRole("button", { name: "Fill" }));
    const fill = await screen.findByRole("dialog", { name: "Fill Food" });
    expect(within(fill).getByRole("button", { name: "To: Food" })).toBeInTheDocument();
    await pressEscape();
    await userEvent.click(screen.getByRole("button", { name: "Move" }));
    const move = await screen.findByRole("dialog", { name: "Move from Food" });
    expect(within(move).getByRole("button", { name: "From: Food" })).toBeInTheDocument();
    expect(within(move).getByRole("button", { name: "To: Toys" })).toBeInTheDocument();
  });

  it("covers a short Credit Dues with what it lacks", async () => {
    const dues = row({ name: "Credit Dues", short: true, balance: "200.00", owed: "300.00", to_cover: "100.00" });
    openPage(page({ envelope: dues, system: true, others: [], credit: toys, lines: [line("reserved")] }));
    expect(await screen.findByText(/Holds ₹200 of ₹300 owed/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Cover" }));
    const sheet = await screen.findByRole("dialog", { name: "Cover Credit Dues" });
    expect(within(sheet).getByLabelText("Amount")).toHaveValue("100");
    await pressEscape();
    await userEvent.click(screen.getByRole("button", { name: "Move" }));
    expect(await screen.findByRole("button", { name: "To: Unallocated" })).toBeInTheDocument();
  });

  it("an unused Credit Dues, or one closed before it was used, says so and offers nothing", async () => {
    const none = row({ balance: "0.00" });
    openPage(page({ envelope: { ...none, name: "Credit Dues" }, system: true }));
    expect(await screen.findByRole("heading", { name: "Nothing owed on credit" })).toBeInTheDocument();
    openPage(page({ envelope: none, closed: true }));
    expect(await screen.findByText("It was closed before anything went in or out.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Fill envelope" })).not.toBeInTheDocument();
  });

  it("another month leads back to this one, whose address has no month", async () => {
    const months = [
      { month: "2026-10", amount: "0.00" },
      { month: "2026-11", amount: "0.00" },
    ];
    const october = { ...month, month: "2026-10", current: false };
    const { router } = openPage(page({ month: october, months, nearest: "2026-11-02" }), {}, "?month=2026-10");
    expect(await screen.findByRole("link", { name: "Go to November" })).toHaveAttribute(
      "href",
      `/envelopes/${ids.food}`,
    );
    await userEvent.click(screen.getByRole("button", { name: /^November 2026, / }));
    expect(router.state.location.search).toBe("");
  });
});

describe("merging", () => {
  const month = {
    month: "2026-11",
    current: true,
    opening: "0",
    closing: "0",
    filled: "0",
    spent: "0",
    moved_out: "0",
  };
  const MERGE = `/api/envelopes/${ids.food}/merge`;

  it("says why it can't, and closes", async () => {
    const { fetch } = renderApp(`/envelopes/${ids.food}`, {
      ...SIGNED_IN,
      ...INR,
      [PAGE]: [200, { envelope: row(), month, closed: false, others: [toys], lines: [] }],
      [MERGE]: [409, { detail: "both are in the same entry!" }],
    });
    await userEvent.click(await screen.findByLabelText("More actions"));
    await userEvent.click(screen.getByRole("button", { name: "Merge into…" }));
    const into = await screen.findByRole("button", { name: "Into: Choose an envelope" });
    await userEvent.click(into);
    expect(await screen.findAllByRole("dialog")).toHaveLength(2);
    await pressEscape();
    await waitFor(() => {
      expect(screen.getAllByRole("dialog")).toHaveLength(1);
    });
    const form = into.closest("form");
    if (!form) throw new Error("no form");
    fireEvent.submit(form);
    expect(requests(fetch, "POST", MERGE)).toHaveLength(0);
    await userEvent.click(into);
    await userEvent.click(await screen.findByRole("button", { name: /^Toys/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("both are in the same entry!");
    await pressEscape();
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });
});
