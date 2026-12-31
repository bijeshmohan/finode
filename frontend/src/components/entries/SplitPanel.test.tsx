import { useQuery } from "@tanstack/react-query";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { VIEWS } from "../../api/views";
import { type Answers, renderInApp, SIGNED_IN } from "../../test/render";
import { SplitPanel } from "./SplitPanel";

const ID = "7a1f6b1e-0000-4000-8000-000000000001";
const MADE = "7a1f6b1e-0000-4000-8000-000000000002";

/** Another page of the books under the sheet, which takes longer to read again than the envelopes do. */
let reads = 0;
async function read() {
  reads += 1;
  if (reads > 1) await new Promise((done) => setTimeout(done, 150));
  return "read";
}
function SlowPage() {
  useQuery({ queryKey: [...VIEWS, "slow"], queryFn: read });
  return null;
}

describe("SplitPanel", () => {
  it("the first envelope is chosen for the whole entry, though the envelopes are read before the other pages", async () => {
    let made = false;
    renderInApp(
      <>
        <SlowPage />
        <SplitPanel
          what="envelopes"
          transactionId={ID}
          categories={{
            transaction_id: ID,
            kind: "expense",
            total: "3000.00",
            split: "0.00",
            left: "3000.00",
            parts: [],
            editable: true,
          }}
          envelopes={{
            transaction_id: ID,
            direction: "out",
            flow: "3000.00",
            split: "0.00",
            left: "3000.00",
            parts: [],
            dues: "0.00",
          }}
          onDone={vi.fn()}
        />
      </>,
      {
        ...SIGNED_IN,
        "/api/views/envelopes": () => [
          200,
          { short: [], rows: made ? [{ envelope_id: MADE, name: "Groceries", balance: "0.00" }] : [] },
        ],
        "/api/envelopes/": () => {
          made = true;
          return [201, { id: MADE, name: "Groceries" }];
        },
      },
    );
    expect(await screen.findByRole("heading", { name: "No envelopes yet" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "New envelope" }));
    await userEvent.type(screen.getByLabelText("Name"), "Groceries");
    await userEvent.click(screen.getByRole("button", { name: "Add envelope" }));
    expect(await screen.findByLabelText("Amount for Groceries")).toBeInTheDocument();
    expect(screen.getByText(/^All .*3,000 is in envelopes$/)).toBeInTheDocument();
  });
});

describe("saving a split", () => {
  const categories = {
    transaction_id: ID,
    kind: "expense" as const,
    total: "3000.00",
    split: "0.00",
    left: "3000.00",
    parts: [],
    editable: true,
  };
  const envelopes = {
    transaction_id: ID,
    direction: "out" as const,
    flow: "3000.00",
    split: "0.00",
    left: "3000.00",
    parts: [],
    dues: "0.00",
  };
  const category = { kind: "expense", icon: "utensils", tint: null, system_key: null, closed_on: null };
  const answers: Answers = {
    ...SIGNED_IN,
    "/api/categories/": [
      200,
      [
        { ...category, id: "food", name: "Food" },
        { ...category, id: "old", name: "Old", closed_on: "2026-01-01" },
        { ...category, id: "none", name: "Uncategorised", system_key: "uncategorised" },
      ],
    ],
    "/api/views/envelopes": [
      200,
      {
        short: [{ envelope_id: "fun", name: "Fun", balance: "-50.00" }],
        rows: [{ envelope_id: "home", name: "Home", balance: "100.00" }],
      },
    ],
    [`/api/transactions/${ID}/categories`]: [200, categories],
    [`/api/envelopes/entries/${ID}`]: [200, envelopes],
  };
  const sent = (fetch: ReturnType<typeof renderInApp>["fetch"]) =>
    fetch.mock.calls.map(([request]) => request).find((request) => request.method === "PUT");

  it("sends an income's categories, offering only the open ones", async () => {
    const onDone = vi.fn();
    const { fetch } = renderInApp(
      <SplitPanel
        what="categories"
        transactionId={ID}
        categories={{
          ...categories,
          kind: "income",
          parts: [
            { category_id: "food", name: "Food", icon: "utensils", amount: "5.00" },
            { category_id: "old", name: "Old", icon: "utensils", amount: "2.00" },
          ],
        }}
        envelopes={envelopes}
        onDone={onDone}
      />,
      answers,
    );
    expect(await screen.findByText(/3,000 came in$/)).toBeInTheDocument();
    // One closed since stays in the split, and is offered to no other entry.
    expect(screen.getByLabelText("Amount for Old")).toHaveValue("2.00");
    expect(screen.queryByRole("button", { name: "Add a category" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(onDone).toHaveBeenCalledOnce();
    });
    expect(await sent(fetch)?.clone().json()).toEqual({
      parts: [
        { category_id: "food", amount: "5.00" },
        { category_id: "old", amount: "2.00" },
      ],
    });
  });

  it("sends the envelopes, each with what is in it", async () => {
    const onDone = vi.fn();
    const { fetch } = renderInApp(
      <SplitPanel
        what="envelopes"
        transactionId={ID}
        categories={categories}
        envelopes={{
          ...envelopes,
          direction: "in",
          parts: [
            { envelope_id: "fun", name: "Fun", amount: "20.00", balance: "0" },
            { envelope_id: "shut", name: "Shut", amount: "1.00", balance: "0.00" },
          ],
        }}
        onDone={onDone}
      />,
      answers,
    );
    expect(await screen.findByText(/3,000 came into the budget$/)).toBeInTheDocument();
    expect(screen.getByText(/^−.*50 in it$/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(onDone).toHaveBeenCalledOnce();
    });
    expect(await sent(fetch)?.clone().json()).toEqual({
      parts: [
        { envelope_id: "fun", amount: "20.00" },
        { envelope_id: "shut", amount: "1.00" },
      ],
    });
  });

  it.each([
    ["in", "income", /^Make one, and the .*3,000 goes into it\.$/],
    ["out", "none", /^Make one, and the .*3,000 comes out of it\.$/],
    ["out", "expense", /^Make one for what this was spent on, and the .*3,000 comes out of it\.$/],
  ] as const)("says what a first envelope is for, money going %s", async (direction, kind, words) => {
    renderInApp(
      <SplitPanel
        what="envelopes"
        transactionId={ID}
        categories={{ ...categories, kind }}
        envelopes={{ ...envelopes, direction }}
        onDone={vi.fn()}
      />,
      { ...answers, "/api/views/envelopes": [200, { short: [], rows: [] }] },
    );
    expect(await screen.findByText(words)).toBeInTheDocument();
  });
});
