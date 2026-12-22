import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { calledPaths, renderInApp, SIGNED_IN } from "../../test/render";
import { details, row } from "./fixtures";
import { TransactionSheet } from "./TransactionSheet";

const ID = "00000000-0000-4000-8000-000000000001";
const PATH = `/api/views/transactions/${ID}`;

function sheet(answer: Parameters<typeof renderInApp>[1] = {}, onClose = vi.fn(), path = "/transactions") {
  const rendered = renderInApp(
    <TransactionSheet id={ID} onClose={onClose} onOpen={vi.fn()} />,
    { ...SIGNED_IN, ...answer },
    `${path}${path.includes("?") ? "&" : "?"}open=${ID}`,
  );
  return { ...rendered, onClose };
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
            people: [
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
    expect(await screen.findByText(/^Your share is .*1,000\. Asha still owes you .*1,000\.$/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Asha\s*Owes you/ })).toHaveAttribute("href", "/people/a");
    expect(screen.getByRole("link", { name: /Ravi/ })).toHaveTextContent(/Paid you back · /);
    expect(screen.getByRole("heading", { name: /^Categories · your .*1,000$/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /^Envelopes · your .*1,000$/ })).toBeInTheDocument();
  });

  it("shows a split's lines with their amounts", async () => {
    sheet({
      [PATH]: [
        200,
        details({
          row: row({ title: "DMart", amount: "100" }),
          to_lines: [
            { name: "Food", amount: "70", posted_on: null },
            { name: "Rent", amount: "30", posted_on: "2026-11-20" },
          ],
          from_lines: [{ name: "Bank", amount: "100", posted_on: null }],
        }),
      ],
    });
    expect(await screen.findByRole("heading", { name: "DMart" })).toBeInTheDocument();
    expect(screen.getByText("Spent on")).toBeInTheDocument();
    expect(screen.getByText("70")).toBeInTheDocument();
    expect(screen.getByText("posts 20 Nov")).toBeInTheDocument();
    expect(screen.getByText("Today · 13 Nov 2026")).toBeInTheDocument();
  });

  it("says who added an entry, as list rows no longer do", async () => {
    sheet({ [PATH]: [200, details({ added_by: "Claude" })] });
    await userEvent.click(await screen.findByText("More"));
    expect(screen.getByText("Added by Claude")).toBeInTheDocument();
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
      [`/api/transactions/${ID}`]: [400, { detail: "this entry belongs to a person: change it from their page!" }],
    });
    await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("this entry belongs to a person");
  });

  it("an entry made through a person only leads to their page", async () => {
    sheet({ [PATH]: [200, details({ person: { id: "p1", name: "Ada" }, loan_like: false })] });
    expect(await screen.findByRole("link", { name: "Open Ada" })).toHaveAttribute("href", "/people/p1");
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
